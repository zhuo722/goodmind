from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

from app.agents.harness import MindBridgeAgentHarness
from app.core.config import Settings
from app.models.entities import UserAccount
from app.schemas.dtos import ChatRequest, ChatStreamEvent
from app.services.ai import AiClient


logger = logging.getLogger(__name__)


class ChatService:
    """聊天应用服务：串联 Agent 编排、模型流式生成、消息持久化和工具派发。

    要点：这里是 HTTP/SSE 路由与底层 Agent 系统之间的应用层边界，
    不负责意图识别、风险判定或 RAG 检索等具体决策。
    """

    def __init__(self, db: Session, settings: Settings):
        # 共用同一个数据库会话和配置，保证 Agent 运行与回复落库处于同一请求上下文。
        self.db = db
        self.settings = settings
        self.ai = AiClient(settings)
        self.agent_harness = MindBridgeAgentHarness(db, settings)

    async def stream_chat(self, user: UserAccount, request: ChatRequest):
        """处理一轮对话，并以 SSE 事件流的形式逐段返回结果。"""

        # 要点 1：先运行 Agent 编排。Harness 会完成意图/风险分析、按需构建
        # Memory + RAG + Skills 上下文，并返回经安全审查后的 response_messages。
        outcome = self.agent_harness.run(user, request)

        # 要点 2：先发送 meta，让前端尽早获取会话 ID，便于绑定后续 token。
        yield sse("meta", ChatStreamEvent(type="meta", sessionId=outcome.session.public_id).model_dump(by_alias=True))

        # response_messages 是 Agent 构造的模型输入，最终给用户的自然语言在此处才生成。
        assistant = []
        async for token in self.ai.stream(outcome.response_messages):
            assistant.append(token)
            # 要点 3：每收到一个模型片段就立即推送，降低用户感知的首字等待时间。
            yield sse("token", ChatStreamEvent(type="token", sessionId=outcome.session.public_id, content=token).model_dump())

        # 要点 4：流式生成结束后再合并片段落库，避免将不完整 token 当成多条消息。
        if assistant:
            self.agent_harness.save_assistant_message(user, outcome.session, "".join(assistant))

        # 要点 5：日程、通知等工具在回复后派发。工具属于附加能力，
        # 因此失败时只记录警告，不中断已经成功生成的主回复。
        try:
            await self.agent_harness.dispatch_tools(outcome.tool_plan)
        except Exception as exc:
            logger.warning(
                "Post-response tool dispatch failed for session=%s report_id=%s: %s",
                outcome.session.public_id,
                outcome.report_id,
                exc,
                exc_info=True,
            )

        # done 表示本轮 SSE 业务事件已全部发送完成。
        yield sse("done", ChatStreamEvent(type="done", sessionId=outcome.session.public_id).model_dump())


def sse(event: str, data: dict) -> str:
    """将结构化数据序列化为 Server-Sent Events 协议文本。

    `ensure_ascii=False`保留中文可读性；末尾的两个换行符用于结束一个 SSE 事件。
    """
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
