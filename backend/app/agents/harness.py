from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.agents.events import AgentEventType
from app.agents.factory import create_agent_runtime
from app.agents.result import AgentStep
from app.core.config import Settings
from app.core.enums import IntentType, MessageRole
from app.models.entities import ChatMessage, ChatSession, PsychologicalReport, UserAccount
from app.schemas.dtos import AiMessage, ChatRequest
from app.services.assessment import PsychologyAssessment
from app.services.knowledge import SearchResult
from app.services.mcp_client import GoodMindMcpToolClient
from app.services.memory import RedisShortTermMemoryStore
from app.services.language import resolve_reply_language
from app.services.privacy import PrivacySanitizer
from app.services.tool_queue import ToolQueueService
from app.services.trace import AgentTraceService


@dataclass
class AgentToolPlan:
    """一轮对话结束后需要执行的工具计划。"""

    report_id: int | None
    risk_level: str | None

    @property
    def requires_tools(self) -> bool:
        # 只有产生了心理报告，才需要调度后续通知等工具。
        return self.report_id is not None


@dataclass
class AgentHarnessOutcome:
    """汇总一轮 Agent 运行产生的业务结果，供回复生成和追踪使用。"""

    session: ChatSession
    # original_input 用于保存用户原话；model_input 是隐私脱敏后交给模型的文本。
    original_input: str
    model_input: str
    intent: IntentType
    risk_level: str | None
    assessment: PsychologyAssessment | None
    response_messages: list[AiMessage]
    agent_steps: list[AgentStep]
    retrieved_knowledge: list[SearchResult]
    report_id: int | None
    tool_plan: AgentToolPlan
    trace_id: int | None
    reply_language: str = "en"
    # 每个 Agent 本轮累计耗时（毫秒），来自 AGENT_FINISHED 事件。
    agent_timings_ms: dict[str, float] = field(default_factory=dict)
    # 高风险轮次已在 Agent 循环内审核通过的完整回复，ChatService 直接发送。
    approved_reply: str | None = None


class GoodMindAgentHarness:
    """编排 GoodMind Agent 的一轮完整对话。

    该类负责输入准备、Agent 调用、数据持久化、风险报告、工具计划和追踪数据，
    使 HTTP/SSE 接口层只需负责接收请求和返回响应。
    """

    def __init__(self, db: Session, settings: Settings):
        # 同一轮编排共用一个数据库会话和一份应用配置。
        self.db = db
        self.settings = settings
        self.privacy = PrivacySanitizer()
        self.memory = RedisShortTermMemoryStore(settings)

    def run(self, user: UserAccount, request: ChatRequest, on_progress=None) -> AgentHarnessOutcome:
        """执行一轮 Agent 编排，并返回上层生成回复所需的全部结果。"""
        # 1. 保留原始文本用于存档，另外生成脱敏文本供模型使用。
        original_input = request.message.strip()
        model_input = self.privacy.sanitize(original_input)
        # 回复语言：学生用什么语言写就用什么语言回；判断不出时参考界面语言。
        reply_language = resolve_reply_language(original_input, getattr(request, "locale", None))

        # 2. 恢复旧会话或新建会话，然后让 Agent Runtime 执行意图、风险与上下文编排。
        session = self._resolve_session(user, request.sessionId, original_input)
        agent_run = create_agent_runtime(self.db, self.settings).run(
            user, session, original_input, model_input, on_progress, reply_language=reply_language,
        )

        # 3. Agent 运行成功后再保存用户消息，同步到数据库和短期记忆。
        self.save_message(user, session, MessageRole.USER, original_input)

        # 4. 仅在 Agent 判定需要时生成心理报告，普通聊天不会创建。
        report = self._create_report(user, session, original_input, agent_run)
        risk_level = report.risk_level if report is not None else None

        # 5. 保存本轮 Agent 步骤、记忆摘要和报告关联，便于后台追踪。
        trace = AgentTraceService(self.db).save_run(
            user=user,
            session=session,
            original_input=original_input,
            sanitized_input=model_input,
            memory_brief=agent_run.memory_brief,
            agent_run=agent_run,
            report_id=report.id if report is not None else None,
        )

        # 工具调度与主流程分离；此处只制定计划，dispatch_tools 稍后执行。
        tool_plan = AgentToolPlan(report_id=report.id if report is not None else None, risk_level=risk_level)
        return AgentHarnessOutcome(
            session=session,
            original_input=original_input,
            model_input=model_input,
            intent=agent_run.intent,
            risk_level=risk_level,
            assessment=agent_run.assessment,
            response_messages=agent_run.response_messages,
            agent_steps=agent_run.steps,
            retrieved_knowledge=agent_run.retrieved_knowledge,
            report_id=report.id if report is not None else None,
            tool_plan=tool_plan,
            trace_id=trace.id,
            reply_language=reply_language,
            agent_timings_ms=agent_timings(agent_run.collaboration_events),
            approved_reply=agent_run.approved_reply,
        )

    def save_assistant_message(self, user: UserAccount, session: ChatSession, content: str) -> None:
        """在流式回复全部生成后，将完整的助手消息保存。"""
        self.save_message(user, session, MessageRole.ASSISTANT, content)

    async def dispatch_tools(self, tool_plan: AgentToolPlan) -> list[str]:
        """根据报告计划异步派发后续工具，无报告时直接跳过。"""
        if tool_plan.report_id is None:
            return []
        if self.settings.tool_queue_enabled:
            # 启用队列时只入队，由后台 worker 实际执行，避免阻塞当前请求。
            # 入队是同步数据库写入，放到线程里执行，不阻塞事件循环。
            await asyncio.to_thread(ToolQueueService(self.db, self.settings).enqueue_report, tool_plan.report_id, tool_plan.risk_level)
            return ["queued"]
        # 未启用队列时，在当前流程中直接调用 MCP 工具。
        return await GoodMindMcpToolClient(self.settings).handle_report(tool_plan.report_id, tool_plan.risk_level)

    def save_message(self, user: UserAccount, session: ChatSession, role: MessageRole, content: str) -> None:
        """将消息写入持久化数据库，并更新 Redis 短期记忆。"""
        self.db.add(ChatMessage(user_id=user.id, session_id=session.id, role=role.value, content=content))
        # touch 更新会话时间，使会话列表可按最近活跃时间排序。
        session.touch()
        self.db.add(session)
        self.db.commit()
        self.memory.append(session.public_id, role.value, content)

    def _resolve_session(self, user: UserAccount, public_id: str | None, text: str) -> ChatSession:
        """验证并返回已有会话，或为首条消息创建新会话。"""
        if public_id:
            # 同时校验 user_id，防止用户通过猜测 public_id 访问他人会话。
            session = self.db.query(ChatSession).filter(ChatSession.public_id == public_id, ChatSession.user_id == user.id).first()
            if session is None:
                raise ValueError("Session not found")
            return session
        # 新会话使用随机公开 ID，并截取首条消息的前 36 个字符作为标题。
        session = ChatSession(public_id=uuid.uuid4().hex, user_id=user.id, title=text[:36])
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def _create_report(self, user: UserAccount, session: ChatSession, text: str, agent_run) -> PsychologicalReport | None:
        """根据 Agent 的评估结果按需创建心理报告。"""
        if not agent_run.requires_report or agent_run.assessment is None:
            return None
        # 报告保存内部评估数据，这些字段不应直接暴露在学生回复中。
        report = PsychologicalReport(
            user_id=user.id,
            session_id=session.id,
            content=text,
            intent=agent_run.intent.value,
            emotion=agent_run.assessment.emotion.value,
            emotion_score=agent_run.assessment.emotion_score,
            risk_level=agent_run.assessment.risk.value,
            confidence=agent_run.assessment.confidence,
            summary=agent_run.assessment.summary,
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report


def agent_timings(events) -> dict[str, float]:
    """按 Agent 汇总 AGENT_FINISHED 事件里的耗时。"""
    timings: dict[str, float] = {}
    for event in events:
        if getattr(event.type, "value", event.type) == AgentEventType.AGENT_FINISHED.value:
            timings[event.actor] = round(timings.get(event.actor, 0.0) + float(event.metadata.get("durationMs", 0.0)), 1)
    return timings
