from __future__ import annotations

import asyncio
import json
import logging

from sqlalchemy.orm import Session

from app.agents.harness import GoodMindAgentHarness
from app.core.config import Settings
from app.core.enums import RiskLevel
from app.models.entities import UserAccount
from app.schemas.dtos import ChatRequest, ChatStreamEvent
from app.services.agent_models import AgentModelRegistry
from app.services.memory_brief import refresh_memory_brief
from app.services.output_guard import OutputGuard, detect_language


logger = logging.getLogger(__name__)

# Agent → 前端可见的进度阶段。阶段名刻意保持中性，不向学生透露任何风险评估信息。
AGENT_STAGES = {
    "UnderstandingAgent": "reading",
    "SafetyAgent": "reflecting",
    "ContextAgent": "gathering",
    "ResponseAgent": "composing",
}

# 流式绊线检查只看最近这段文本，避免每个 token 都扫描整条回复。
TRIPWIRE_WINDOW = 400

# 后台任务的强引用；只被事件循环弱引用的任务可能在完成前被回收。
_BACKGROUND_TASKS: set[asyncio.Task] = set()


class ChatService:
    """聊天应用服务：串联 Agent 编排、模型流式生成、输出护栏、消息持久化和工具派发。

    要点：这里是 HTTP/SSE 路由与底层 Agent 系统之间的应用层边界，
    不负责意图识别、风险判定或 RAG 检索等具体决策。
    """

    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings
        # 最终回复和高风险草稿都用 ResponseAgent 的模型配置，可以单独指向自部署的微调模型。
        self.ai = AgentModelRegistry(settings).client_for("ResponseAgent")
        self.agent_harness = GoodMindAgentHarness(db, settings)
        self.guard = OutputGuard()

    async def stream_chat(self, user: UserAccount, request: ChatRequest):
        """处理一轮对话，并以 SSE 事件流的形式逐段返回结果。"""
        loop = asyncio.get_running_loop()
        stages: asyncio.Queue[str] = asyncio.Queue()

        def on_progress(agent_name: str) -> None:
            # 在工作线程里被调用，必须通过 call_soon_threadsafe 回到事件循环。
            stage = AGENT_STAGES.get(agent_name)
            if stage:
                loop.call_soon_threadsafe(stages.put_nowait, stage)

        # 要点 1：Agent 编排包含多次同步的模型调用和数据库读写，放进工作线程执行，
        # 事件循环在此期间仍能服务其他请求，同时把编排进度实时推给前端。
        run = asyncio.create_task(asyncio.to_thread(self.agent_harness.run, user, request, on_progress))
        sent_stage: str | None = None
        while True:
            getter = asyncio.create_task(stages.get())
            done, _ = await asyncio.wait({run, getter}, return_when=asyncio.FIRST_COMPLETED)
            if getter in done:
                stage = getter.result()
                if stage != sent_stage:
                    sent_stage = stage
                    yield progress(stage)
            else:
                getter.cancel()
            if run in done:
                break
        outcome = run.result()

        # 要点 2：编排结束后立即发送 meta，前端据此绑定会话 ID。
        session_id = outcome.session.public_id
        yield sse("meta", ChatStreamEvent(type="meta", sessionId=session_id).model_dump(by_alias=True))
        if sent_stage != "composing":
            yield progress("composing")

        risk = outcome.risk_level
        is_high = getattr(risk, "value", risk) == RiskLevel.HIGH.value
        fallback_language = getattr(outcome, "reply_language", None) or detect_language(outcome.original_input)

        # 要点 3：输出护栏。高风险轮次的完整回复已在 Agent 循环内生成并由 SafetyAgent 审核
        # （不通过会退回修订），这里再过一遍护栏作为最后一道防线；没有已审核草稿时
        # （例如预算耗尽走了兜底提示词）才在这里生成。其他轮次流式输出并做绊线检查。
        if is_high:
            draft = getattr(outcome, "approved_reply", None)
            if draft is None:
                draft = "".join([token async for token in self.ai.stream(outcome.response_messages)])
            result = self.guard.review(draft, risk, fallback_language)
            final = result.text
            if result.changed:
                logger.warning("Output guard adjusted high-risk reply session=%s reasons=%s", session_id, result.reasons)
            yield sse("token", ChatStreamEvent(type="token", sessionId=session_id, content=final).model_dump())
        else:
            text = ""
            tripped: str | None = None
            stream = self.ai.stream(outcome.response_messages)
            try:
                async for token in stream:
                    text += token
                    tripped = self.guard.tripwire(text[-TRIPWIRE_WINDOW:])
                    if tripped:
                        break
                    yield sse("token", ChatStreamEvent(type="token", sessionId=session_id, content=token).model_dump())
            finally:
                await stream.aclose()
            if tripped:
                final = self.guard.safe_reply(detect_language(text) if text.strip() else fallback_language)
                logger.warning("Output guard tripped mid-stream session=%s reason=%s", session_id, tripped)
                yield sse("replace", ChatStreamEvent(type="replace", sessionId=session_id, content=final).model_dump())
            else:
                final = text

        # 要点 4：完整回复落库同样是同步数据库写入，放进线程执行。
        if final:
            await asyncio.to_thread(self.agent_harness.save_assistant_message, user, outcome.session, final)

        # 要点 5：工具在回复之后派发。工具属于附加能力，失败只记录警告，不影响已发出的回复。
        try:
            await self.agent_harness.dispatch_tools(outcome.tool_plan)
        except Exception as exc:
            logger.warning(
                "Post-response tool dispatch failed for session=%s report_id=%s: %s",
                session_id,
                outcome.report_id,
                exc,
                exc_info=True,
            )

        # 要点 6：记忆摘要放到回复之后在后台刷新，下一轮直接读缓存，不占首字之前的时间。
        # 前端以连接关闭为结束信号，所以不能在 done 之后同步等待。
        self._refresh_brief_later(session_id, getattr(outcome, "reply_language", None) or fallback_language)

        yield sse("done", ChatStreamEvent(type="done", sessionId=session_id).model_dump())

    def _refresh_brief_later(self, session_id: str, language: str) -> None:
        if getattr(getattr(self.agent_harness, "memory", None), "client", None) is None:
            return  # Redis 不可用时没有地方缓存摘要，ContextAgent 会用确定性压缩结果
        task = asyncio.create_task(asyncio.to_thread(refresh_memory_brief, self.settings, session_id, language))
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)


def progress(stage: str) -> str:
    return sse("progress", ChatStreamEvent(type="progress", stage=stage).model_dump())


def sse(event: str, data: dict) -> str:
    """将结构化数据序列化为 Server-Sent Events 协议文本。

    `ensure_ascii=False`保留中文可读性；末尾的两个换行符用于结束一个 SSE 事件。
    """
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
