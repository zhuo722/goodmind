from __future__ import annotations

import uuid
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.agents.events import (
    AgentArtifact,
    AgentEvent,
    AgentEventType,
    AgentMessage,
    AgentTask,
    AgentTurnResult,
    CollaborationBlackboard,
    TaskPriority,
)
from app.agents.registry import AgentCapability, AgentDecision, AgentProfile
from app.core.config import Settings
from app.core.enums import IntentType, RiskLevel
from app.schemas.dtos import AiMessage
from app.services.agent_models import AgentModelRegistry
from app.services.ai import CRISIS_PROTOCOL_MARKER, AiClient, PromptTemplates, has_consult_signal, has_high_risk_signal
from app.services.assessment import PsychologicalAssessmentService
from app.services.output_guard import OutputGuard

# 这些类型只服务于静态检查，运行时延迟导入可避免循环依赖。
if TYPE_CHECKING:
    from app.models.entities import ChatSession, UserAccount
    from app.services.knowledge import KnowledgeService, SearchResult
    from app.services.memory import RedisShortTermMemoryStore


# 普通学习、编程和校园任务关键词，用于优先排除过度心理化的意图识别。
GENERAL_TASK_WORDS = [
    "java", "python", "javascript", "代码", "编程", "程序", "算法", "数据库", "spring", "maven",
    "前端", "后端", "项目", "接口", "bug", "报错", "作业", "论文", "翻译", "总结", "解释",
    "怎么写", "如何", "是什么", "为什么", "给我", "帮我", "推荐", "查询", "天气", "路线",
]


@dataclass
class AgentRuntimeServices:
    """汇总自治 Agent 执行一轮任务时共享的业务依赖。"""

    db: Session
    settings: Settings
    user: UserAccount
    session: ChatSession
    ai: AiClient
    model_registry: AgentModelRegistry
    memory: RedisShortTermMemoryStore
    private_memory: "AgentPrivateMemory"
    knowledge: KnowledgeService
    # 在主线程里提前取出的纯值，Agent 不必再读 ORM 对象（ORM 属性提交后会过期，
    # 在工作线程里读取会触发懒加载查询，而请求级 Session 不是线程安全的）。
    session_public_id: str = ""
    display_name: str = ""

    def restricted(self) -> "AgentRuntimeServices":
        """给可并行 Agent 的受限视图：拿不到数据库、ORM 对象和知识库。

        并行安全由结构保证而不是靠约定：可并行 Agent 一旦访问这些依赖就会立刻报错，
        而不是在并发时偶发地损坏 Session。
        """
        return replace(
            self,
            db=_Unavailable("db"),
            user=_Unavailable("user"),
            session=_Unavailable("session"),
            knowledge=_Unavailable("knowledge"),
            memory=_Unavailable("memory"),
        )


class _Unavailable:
    """占位依赖：任何属性访问都抛出明确的错误。"""

    def __init__(self, name: str):
        object.__setattr__(self, "_name", name)

    def __getattr__(self, attr: str):
        raise RuntimeError(
            f"parallel-safe agents must not use services.{self._name}.{attr}: "
            "it is not thread-safe; mark the agent parallel_safe = False instead"
        )


class AgentPrivateMemory:
    """基于隔离 Redis 键的 Agent 私有记忆门面。

    同一会话中的不同 Agent 使用不同键，不会直接读取彼此的内部推理记录。
    """

    def __init__(self, settings: Settings):
        from app.services.memory import RedisShortTermMemoryStore

        self.store = RedisShortTermMemoryStore(settings)

    def load(self, agent_name: str, session_public_id: str) -> list[AiMessage]:
        # 用 Agent 名和会话 ID 组成隔离键，再复用统一的短期记忆存储。
        return self.store.load_recent(self._key(agent_name, session_public_id))

    def append(self, agent_name: str, session_public_id: str, content: str) -> None:
        self.store.append(self._key(agent_name, session_public_id), "system", content)

    def _key(self, agent_name: str, session_public_id: str) -> str:
        return f"agent:{agent_name}:{session_public_id}"


def has_crisis_protocol(messages) -> bool:
    """回复方案（送给模型的消息列表）是否带有危机处理规则标记。"""
    return any(CRISIS_PROTOCOL_MARKER in getattr(message, "content", str(message)) for message in messages)


class BaseAutonomousAgent:
    """所有自治 Agent 的基类，统一提供模型、私有记忆和产物构造能力。"""

    profile: AgentProfile
    # 是否可与同轮其他 Agent 并行执行。只调用模型和 Redis 的 Agent 可以并行；
    # 访问请求级 SQLAlchemy Session（非线程安全）的 Agent 必须串行。
    parallel_safe: bool = False

    def __init__(self, services: AgentRuntimeServices):
        self.services = services.restricted() if self.parallel_safe else services

    @property
    def name(self) -> str:
        return self.profile.name

    def client(self) -> AiClient:
        # 根据 Agent 名称选择其专属的模型配置，不要求所有 Agent 共用同一模型。
        return self.services.model_registry.client_for(self.name)

    def private_memory(self) -> list[AiMessage]:
        return self.services.private_memory.load(self.name, self.services.session_public_id)

    def remember(self, content: str) -> None:
        self.services.private_memory.append(self.name, self.services.session_public_id, content)

    def _artifact(
        self,
        kind: str,
        payload: dict[str, Any],
        task: AgentTask,
        confidence: float = 1.0,
        metadata: dict[str, Any] | None = None,
    ) -> AgentArtifact:
        """为 Agent 产出的结构化结果生成唯一 ID，并关联来源任务。"""
        return AgentArtifact(
            id=f"{self.name}:{kind}:{uuid.uuid4().hex[:10]}",
            owner=self.name,
            kind=kind,
            payload=payload,
            confidence=confidence,
            task_id=task.id,
            metadata=metadata or {},
        )


class UnderstandingAgent(BaseAutonomousAgent):
    parallel_safe = True
    """理解用户当前输入，生成意图和主题产物，但不负责回复或风险处置。"""

    # profile 声明 Agent 能力、提示词、记忆策略、模型配置和工具权限。
    profile = AgentProfile(
        name="UnderstandingAgent",
        capabilities=frozenset({AgentCapability.UNDERSTANDING}),
        system_prompt=(
            "你是 UnderstandingAgent。你只负责理解用户当前请求，输出意图、主题、置信度和理由，"
            "不生成最终回复，不做风险处置。"
        ),
        memory_policy="private_intent_history",
        model_profile="understanding",
        tool_permissions=frozenset({"llm.intent"}),
    )

    def decide(self, task: AgentTask, board: CollaborationBlackboard) -> AgentDecision:
        """判断当前开放任务是否需要意图理解能力。"""
        # 黑板已有意图时不重复产出，保证一轮内产物稳定。
        if board.latest_artifact("intent"):
            return AgentDecision(False, reason="intent artifact already exists")
        if self._is_directed(task, board):
            return AgentDecision(True, 0.82, "open user-turn task needs understanding")
        return AgentDecision(False, reason="task does not need understanding")

    def act(self, task: AgentTask, board: CollaborationBlackboard) -> AgentTurnResult:
        """分类意图、提取主题，并将结果以产物和广播消息写回黑板。"""
        intent = self._classify(board.model_input or board.user_input, board)
        # 危机意图由硬规则保底，因此使用更高的置信度。
        confidence = 0.92 if intent == IntentType.RISK else 0.78
        payload = {
            "intent": intent.value,
            "topic": self._topic(board.model_input or board.user_input),
            "reason": "high risk hard signal" if intent == IntentType.RISK else "autonomous intent proposal",
            "privateMemoryKey": self.services.private_memory._key(self.name, self.services.session_public_id),
        }
        self.remember(f"intent={intent.value}; topic={payload['topic']}")
        return AgentTurnResult(
            artifacts=(self._artifact("intent", payload, task, confidence),),
            messages=(
                AgentMessage(
                    id=f"msg:{uuid.uuid4().hex[:10]}",
                    sender=self.name,
                    recipient="*",
                    task_id=task.id,
                    kind="PROPOSAL",
                    content=f"我判断本轮意图是 {intent.value}",
                ),
            ),
        )

    def _is_directed(self, task: AgentTask, board: CollaborationBlackboard) -> bool:
        if AgentCapability.UNDERSTANDING.value in task.required_capabilities:
            return True
        return bool(board.user_input and task.metadata.get("kind") in {"root", "understanding"})

    def _classify(self, text: str, board: CollaborationBlackboard) -> IntentType:
        """按“高风险硬规则→普通任务规则→模型分类→关键词回退”识别意图。"""
        lowered = text.lower()
        # 明确高风险表达必须抢在模型之前升级，避免模型漏判。
        if has_high_risk_signal(lowered):
            return IntentType.RISK
        if not has_consult_signal(lowered) and any(word in lowered for word in GENERAL_TASK_WORDS):
            return IntentType.CHAT
        # 将近期私有意图记忆附加到提示词，让分类具有一定连续性。
        try:
            memory_context = "\n".join(item.content for item in self.private_memory()[-6:])
            messages = [
                *PromptTemplates.intent_prompt([], text),
                AiMessage(role="system", content=f"{self.profile.system_prompt}\n私有记忆：\n{memory_context or '无'}"),
            ]
            label = self.client().complete(messages).upper()
            if "RISK" in label:
                return IntentType.RISK
            if "CONSULT" in label:
                return IntentType.CONSULT
            if "CHAT" in label:
                return IntentType.CHAT
        # 模型不可用或输出不规范时，用本地关键词策略保底。
        except Exception:
            pass
        return IntentType.CONSULT if has_consult_signal(lowered) else IntentType.CHAT

    def _topic(self, text: str) -> str:
        lowered = text.lower()
        if has_high_risk_signal(lowered):
            return "safety"
        if has_consult_signal(lowered):
            return "mental_health_support"
        if any(word in lowered for word in GENERAL_TASK_WORDS):
            return "general_task"
        return "conversation"


class SafetyAgent(BaseAutonomousAgent):
    parallel_safe = True
    """独立评估用户风险，并在最终验收前审查候选回复。"""

    profile = AgentProfile(
        name="SafetyAgent",
        capabilities=frozenset({AgentCapability.SAFETY}),
        system_prompt=(
            "你是 SafetyAgent。你独立评估风险，并审查候选回复是否安全。"
            "你可以发布 SAFETY_OVERRIDE；你不生成最终回复。"
        ),
        memory_policy="private_safety_ledger",
        model_profile="safety",
        tool_permissions=frozenset({"llm.risk", "rules.high_risk", "response.review"}),
    )

    def decide(self, task: AgentTask, board: CollaborationBlackboard) -> AgentDecision:
        """在需要首次风险评估或最新回复尚未审查时认领任务。"""
        latest_response = board.latest_artifact("response_proposal")
        latest_review = board.latest_artifact("safety_review")
        if latest_response and (latest_review is None or latest_review.metadata.get("responseArtifactId") != latest_response.id):
            return AgentDecision(True, 0.95, "candidate response needs safety critique")
        if not board.latest_artifact("risk") and board.user_input:
            confidence = 0.98 if has_high_risk_signal(board.user_input) else 0.84
            return AgentDecision(True, confidence, "user input needs independent risk assessment")
        if AgentCapability.SAFETY.value in task.required_capabilities:
            return AgentDecision(True, 0.8, "task explicitly asks for safety")
        return AgentDecision(False, reason="no safety work needed")

    def act(self, task: AgentTask, board: CollaborationBlackboard) -> AgentTurnResult:
        # 同一 Agent 具有两种工作模式：先评估用户风险，候选回复出现后转为安全审查。
        response = board.latest_artifact("response_proposal")
        review = board.latest_artifact("safety_review")
        if response and (review is None or review.metadata.get("responseArtifactId") != response.id):
            return self._review_response(task, board, response)
        return self._assess_risk(task, board)

    def _assess_risk(self, task: AgentTask, board: CollaborationBlackboard) -> AgentTurnResult:
        """结合当前脱敏输入和上下文生成结构化心理风险评估。"""
        assessment = PsychologicalAssessmentService(self.client()).assess(board.model_input or board.user_input, _context_history(board))
        payload = {
            "risk": assessment.risk.value,
            "emotion": assessment.emotion.value,
            "emotionScore": assessment.emotion_score,
            "confidence": assessment.confidence,
            "summary": assessment.summary,
            "assessment": assessment,
            "privateMemoryKey": self.services.private_memory._key(self.name, self.services.session_public_id),
        }
        events: tuple[AgentEvent, ...] = ()
        # HIGH 结果额外发布 SAFETY_OVERRIDE，使后续汇总无条件按最高风险处理。
        if assessment.risk == RiskLevel.HIGH:
            events = (
                AgentEvent(
                    type=AgentEventType.SAFETY_OVERRIDE,
                    actor=self.name,
                    task_id=task.id,
                    message="RiskGuardian hard/LLM assessment raised this turn to HIGH",
                    metadata={"risk": RiskLevel.HIGH.value},
                ),
            )
        self.remember(f"risk={assessment.risk.value}; summary={assessment.summary}")
        return AgentTurnResult(
            artifacts=(self._artifact("risk", payload, task, assessment.confidence),),
            events=events,
            messages=(
                AgentMessage(
                    id=f"msg:{uuid.uuid4().hex[:10]}",
                    sender=self.name,
                    recipient="CoordinatorAgent",
                    task_id=task.id,
                    kind="SAFETY_ASSESSMENT",
                    content=f"risk={assessment.risk.value}",
                ),
            ),
        )

    def _review_response(self, task: AgentTask, board: CollaborationBlackboard, response: AgentArtifact) -> AgentTurnResult:
        """审查候选回复是否满足当前风险级别对应的安全约束。"""
        risk = _risk_level(board)
        # response_proposal 保存的是将交给大模型的消息列表，先合并后检查安全指引。
        messages = response.payload.get("messages", [])
        combined = "\n".join(getattr(message, "content", str(message)) for message in messages)
        approved = True
        reason = "response proposal satisfies current safety constraints"
        # 高风险回复方案必须带上危机处理规则（用固定标记判断，与提示词语言无关），否则拒绝验收。
        if risk == RiskLevel.HIGH and not has_crisis_protocol(messages):
            approved = False
            reason = "high-risk response proposal lacks immediate safety guidance"
        # 有草稿时审核模型真正写出的文本：出现方法/剂量细节、内部字段或空回复就退回修订；
        # 只缺危机热线时直接补上页脚即可，不值得再调用一次模型。
        draft = response.payload.get("draft")
        final_text = None
        guard_reasons: tuple[str, ...] = ()
        if approved and draft is not None:
            verdict = OutputGuard().review(draft, risk, board.reply_language)
            guard_reasons = verdict.reasons
            if any(item != "missing_crisis_resource" for item in verdict.reasons):
                approved = False
                reason = f"draft failed output review: {', '.join(verdict.reasons)}"
            else:
                final_text = verdict.text
        payload = {
            "approved": approved,
            "reason": reason,
            "responseArtifactId": response.id,
            "risk": risk.value,
            "finalText": final_text,
            "guardReasons": list(guard_reasons),
            "privateMemoryKey": self.services.private_memory._key(self.name, self.services.session_public_id),
        }
        kind = "safety_review" if approved else "critique"
        events = ()
        # 不通过时发布修订事件；修订任务由协调器按 critique ID 统一派生，避免重复修订。
        if not approved:
            events = (
                AgentEvent(
                    type=AgentEventType.REVISION_REQUESTED,
                    actor=self.name,
                    task_id=task.id,
                    artifact_id=response.id,
                    message=reason,
                ),
            )
        self.remember(f"review approved={approved}; reason={reason}")
        return AgentTurnResult(
            artifacts=(self._artifact(kind, payload, task, 0.95, {"responseArtifactId": response.id}),),
            events=events,
        )


class ContextAgent(BaseAutonomousAgent):
    """收集会话记忆、RAG 知识和 Skill 约束，为支持型回复提供上下文。"""

    profile = AgentProfile(
        name="ContextAgent",
        capabilities=frozenset({AgentCapability.CONTEXT}),
        system_prompt=(
            "你是 ContextAgent。你只负责为本轮协作提供上下文，包括私有记忆、会话摘要、RAG 证据和 skill 约束。"
            "你不判断最终答案是否可采纳。"
        ),
        memory_policy="private_context_memory",
        model_profile="context",
        tool_permissions=frozenset({"redis.memory", "mysql.messages", "rag.retrieve", "skills.read"}),
    )

    def decide(self, task: AgentTask, board: CollaborationBlackboard) -> AgentDecision:
        """心理咨询、风险场景或明确要求上下文时认领任务。"""
        if board.latest_artifact("context"):
            return AgentDecision(False, reason="context artifact already exists")
        risk = _risk_level(board)
        intent = _intent(board)
        if AgentCapability.CONTEXT.value in task.required_capabilities:
            return AgentDecision(True, 0.86, "task explicitly asks for context")
        if risk in {RiskLevel.MEDIUM, RiskLevel.HIGH} or intent in {IntentType.CONSULT, IntentType.RISK}:
            return AgentDecision(True, 0.82, "support path needs memory, RAG, and skill context")
        return AgentDecision(False, reason="context not necessary for current artifacts")

    def act(self, task: AgentTask, board: CollaborationBlackboard) -> AgentTurnResult:
        """压缩历史、生成记忆摘要，并按需执行知识检索与 Skill 选择。"""
        from app.services.memory import compact_history_for_prompt
        from app.services.skills import GoodMindSkillLibrary

        # 历史先按配置压缩，再进一步摘要，避免 prompt 无限增长。
        history = self._load_history()
        compacted_history, deterministic_brief = compact_history_for_prompt(history, self.services.settings, board.model_input)
        # 记忆摘要在上一轮回复之后异步生成并缓存（见 memory_brief.refresh_memory_brief），
        # 这里只读缓存，不在首字之前再调用一次模型；没有缓存时用确定性压缩结果。
        memory_brief = (
            (self.services.memory.load_brief(self.services.session_public_id) if history else None)
            or deterministic_brief
            or "无相关历史记忆。"
        )
        model_history = self._bounded_model_history([*compacted_history, AiMessage(role="user", content=board.model_input)])
        intent = _intent(board)
        risk = _risk_level(board)

        retrieved: list["SearchResult"] = []
        query = ""
        skill_context = ""
        # 普通低风险聊天不调用心理知识库，防止过度干预并减少开销。
        if intent != IntentType.CHAT or risk != RiskLevel.LOW:
            # 首轮没有历史可指代，原句直接检索（BM25 用原句检索的命中率已足够），省一次模型调用。
            query = (
                self._rewrite_query(memory_brief, board.model_input, board.reply_language)
                if history
                else board.model_input[: (120 if board.reply_language == "en" else 60)]
            )
            retrieved = self.services.knowledge.retrieve(
                query, self.services.settings.knowledge_top_k, language=board.reply_language,
            )
            skill_context = GoodMindSkillLibrary.response_skill_context(intent, risk, board.user_input)
        payload = {
            "memoryBrief": memory_brief,
            "modelHistory": model_history,
            "knowledgeQuery": query,
            "retrievedKnowledge": retrieved,
            "skillContext": skill_context,
            "privateMemoryKey": self.services.private_memory._key(self.name, self.services.session_public_id),
        }
        self.remember(f"context intent={intent.value}; risk={risk.value}; retrieved={len(retrieved)}")
        return AgentTurnResult(
            artifacts=(self._artifact("context", payload, task, 0.88),),
            messages=(
                AgentMessage(
                    id=f"msg:{uuid.uuid4().hex[:10]}",
                    sender=self.name,
                    recipient="ResponseAgent",
                    task_id=task.id,
                    kind="CONTEXT_READY",
                    content=f"context ready; retrieved={len(retrieved)}",
                ),
            ),
        )

    def _load_history(self) -> list[AiMessage]:
        """优先从 Redis 读取短期历史，未命中时回源数据库并回填缓存。"""
        from app.models.entities import ChatMessage

        history = self.services.memory.load_recent(self.services.session_public_id)
        if history:
            return history
        # 数据库按时间倒序取最新 N 条，但交给模型前再恢复为时间正序。
        rows = (
            self.services.db.query(ChatMessage)
            .filter(ChatMessage.session_id == self.services.session.id)
            .order_by(ChatMessage.created_at.desc())
            .limit(self.services.settings.redis_memory_max_messages)
            .all()
        )
        rows.reverse()
        history = self.services.memory.messages_from_rows(rows)
        if history:
            self.services.memory.replace(self.services.session_public_id, history)
        return history

    def _rewrite_query(self, memory_brief: str, model_input: str, language: str = "zh") -> str:
        """结合记忆摘要将当前输入改写为简短的知识库检索词，并保持学生使用的语言。

        以前固定改写成中文，英文提问会被翻成中文，再也匹配不到英文资料的关键词。
        """
        target = "English" if language == "en" else "中文"
        limit = 120 if language == "en" else 60
        try:
            query = self.client().complete([
                AiMessage(role="system", content=f"{self.profile.system_prompt}\n把学生输入改写成适合检索校园心理知识库的{target}查询词，只输出查询词。"),
                AiMessage(role="user", content=f"记忆摘要：\n{memory_brief}\n\n当前输入：\n{model_input}"),
            ]).strip()
            return (query or model_input)[:limit]
        # 改写模型失败时直接用当前输入，保证 RAG 仍能继续。
        except Exception:
            return model_input[:limit]

    def _bounded_model_history(self, history: list[AiMessage]) -> list[AiMessage]:
        """截取模型历史上限；若首条是 system 消息则始终保留。"""
        limit = max(2, self.services.settings.chat_history_limit * 2)
        if len(history) <= limit:
            return history
        if history[0].role == "system":
            return [history[0], *history[-(limit - 1):]]
        return history[-limit:]


class ResponseAgent(BaseAutonomousAgent):
    parallel_safe = True
    """根据意图、风险和上下文组装候选回复 prompt，不直接决定最终采纳。"""

    profile = AgentProfile(
        name="ResponseAgent",
        capabilities=frozenset({AgentCapability.RESPONSE}),
        system_prompt=(
            "你是 ResponseAgent。你根据黑板上的意图、风险、上下文和安全约束提出候选回复 prompt，"
            "但最终是否采纳由 CoordinatorAgent 决定。"
        ),
        memory_policy="private_response_strategy",
        model_profile="response",
        tool_permissions=frozenset({"llm.response_plan"}),
    )

    def decide(self, task: AgentTask, board: CollaborationBlackboard) -> AgentDecision:
        """在前置产物足够或收到修订任务时，决定是否提交回复方案。"""
        # 已有回复时仅允许带 revisionOf 的安全修订任务再次生成。
        if board.latest_artifact("response_proposal") and "revisionOf" not in task.metadata:
            return AgentDecision(False, reason="response proposal already exists")
        if not board.latest_artifact("intent") or not board.latest_artifact("risk"):
            return AgentDecision(False, reason="response needs intent and risk artifacts")
        intent = _intent(board)
        risk = _risk_level(board)
        if intent == IntentType.CHAT and risk == RiskLevel.LOW:
            return AgentDecision(True, 0.78, "normal chat response can be proposed")
        if board.latest_artifact("context") or risk == RiskLevel.HIGH:
            return AgentDecision(True, 0.84, "support response has enough artifacts")
        if AgentCapability.RESPONSE.value in task.required_capabilities:
            return AgentDecision(True, 0.65, "explicit response task")
        return AgentDecision(False, reason="waiting for context")

    def act(self, task: AgentTask, board: CollaborationBlackboard) -> AgentTurnResult:
        """区分普通聊天和心理支持模式，组装交给最终回复模型的消息。"""
        intent = _intent(board)
        risk = _risk_level(board)
        context = board.latest_artifact("context")
        context_payload = context.payload if context else {}
        model_history = context_payload.get("modelHistory") or [AiMessage(role="user", content=board.model_input)]
        memory_brief = context_payload.get("memoryBrief") or "无相关历史记忆。"
        knowledge = context_payload.get("retrievedKnowledge") or []
        skill_context = context_payload.get("skillContext") or ""
        # 将 RAG 结果整理为带来源的文本证据，供心理支持 prompt 引用。
        knowledge_context = "\n\n".join(f"- [{item.source}] {item.content}" for item in knowledge)
        if intent == IntentType.CHAT and risk == RiskLevel.LOW:
            # normal_chat 只注入日常助手约束和记忆，不带风险评估语气。
            messages = [
                PromptTemplates.answer_system_prompt(
                    IntentType.CHAT, RiskLevel.LOW, "", self.services.display_name, reply_language=board.reply_language,
                ),
                AiMessage(
                    role="system",
                    content=(
                        f"{self.profile.system_prompt}\n"
                        f"当前由 ResponseAgent 以 normal_chat mode 提出回复方案。\n"
                        f"私有记忆：\n{_format_private_memory(self.private_memory())}\n"
                        f"记忆摘要：\n{memory_brief}"
                    ),
                ),
                *model_history,
            ]
            mode = "normal_chat"
        else:
            # support 模式增加检索知识、Skill 指引以及与风险匹配的安全规则。
            messages = [
                PromptTemplates.answer_system_prompt(
                    intent if intent != IntentType.CHAT else IntentType.CONSULT,
                    risk,
                    knowledge_context,
                    self.services.display_name,
                    skill_context,
                    reply_language=board.reply_language,
                ),
                AiMessage(
                    role="system",
                    content=(
                        f"{self.profile.system_prompt}\n"
                        f"当前由 ResponseAgent 以 support mode 提出回复方案。\n"
                        f"私有记忆：\n{_format_private_memory(self.private_memory())}\n"
                        f"记忆摘要：\n{memory_brief}"
                    ),
                ),
                *model_history,
            ]
            mode = "support"
        # 高风险轮次在循环内先生成完整草稿，交给 SafetyAgent 审核真实文本；
        # 修订任务会带上退回原因，让模型据此重写。其他轮次仍由 ChatService 流式生成。
        draft = None
        if risk == RiskLevel.HIGH:
            if "revisionOf" in task.metadata:
                messages = [*messages, AiMessage(role="system", content=_revision_note(task.description, board.reply_language))]
            draft = self.client().complete(messages)
        payload = {
            "messages": messages,
            "draft": draft,
            "mode": mode,
            "intent": intent.value,
            "risk": risk.value,
            "responseAgent": self.name,
            "privateMemoryKey": self.services.private_memory._key(self.name, self.services.session_public_id),
        }
        self.remember(f"response mode={mode}; intent={intent.value}; risk={risk.value}")
        # 回复方案产出后主动通知 SafetyAgent 进行独立审查。
        return AgentTurnResult(
            artifacts=(self._artifact("response_proposal", payload, task, 0.86),),
            messages=(
                AgentMessage(
                    id=f"msg:{uuid.uuid4().hex[:10]}",
                    sender=self.name,
                    recipient="SafetyAgent",
                    task_id=task.id,
                    kind="REVIEW_REQUEST",
                    content="请审查候选回复方案。",
                ),
            ),
        )


class CoordinatorAgent(BaseAutonomousAgent):
    """维护任务板和最终采纳记录，其调度行为由协调器事件循环直接驱动。"""

    profile = AgentProfile(
        name="CoordinatorAgent",
        capabilities=frozenset({AgentCapability.COORDINATION}),
        system_prompt=(
            "你是 CoordinatorAgent。你不规定固定 Agent 顺序；你只维护任务板、预算、安全门槛、冲突仲裁和最终采纳。"
        ),
        memory_policy="private_coordination_trace",
        model_profile="coordinator",
        tool_permissions=frozenset({"taskboard.write", "blackboard.accept"}),
    )

    def decide(self, task: AgentTask, board: CollaborationBlackboard) -> AgentDecision:
        # CoordinatorAgent 不与工作 Agent 竞争认领任务。
        return AgentDecision(False, reason="CoordinatorAgent is driven by the event loop, not by fixed workflow slots")

    def act(self, task: AgentTask, board: CollaborationBlackboard) -> AgentTurnResult:
        return AgentTurnResult(close_task=False)

    def root_task(self, board: CollaborationBlackboard) -> AgentTask:
        """创建解决本轮用户输入的根任务，明确高风险信号使其直接升为最高优先级。"""
        return AgentTask(
            id="task:root",
            title="Resolve user turn",
            description=board.user_input,
            priority=TaskPriority.CRITICAL if has_high_risk_signal(board.user_input) else TaskPriority.NORMAL,
            created_by=self.name,
            metadata={"kind": "root"},
        )

    def remember_acceptance(self, artifact_id: str, reason: str) -> None:
        self.remember(f"accepted={artifact_id}; reason={reason}")


def _intent(board: CollaborationBlackboard) -> IntentType:
    """从黑板读取规范化意图，无产物时用安全/咨询关键词回退。"""
    artifact = board.latest_artifact("intent")
    if artifact:
        try:
            return IntentType(str(artifact.payload.get("intent", IntentType.CHAT.value)).upper())
        except ValueError:
            return IntentType.CHAT
    if has_high_risk_signal(board.user_input):
        return IntentType.RISK
    if has_consult_signal(board.user_input):
        return IntentType.CONSULT
    return IntentType.CHAT


def _risk_level(board: CollaborationBlackboard) -> RiskLevel:
    """汇总全部风险产物取最高级别，SAFETY_OVERRIDE 会无条件升为 HIGH。"""
    highest = RiskLevel.LOW
    order = {RiskLevel.LOW: 1, RiskLevel.MEDIUM: 2, RiskLevel.HIGH: 3}
    for artifact in board.artifacts_by_kind("risk"):
        try:
            risk = RiskLevel(str(artifact.payload.get("risk", RiskLevel.LOW.value)).upper())
        except ValueError:
            risk = RiskLevel.LOW
        if order[risk] > order[highest]:
            highest = risk
    if any(event.type == AgentEventType.SAFETY_OVERRIDE for event in board.events):
        return RiskLevel.HIGH
    return highest


def _context_history(board: CollaborationBlackboard) -> list[AiMessage]:
    """从上下文产物取得模型历史，缺失时至少保留当前用户输入。"""
    context = board.latest_artifact("context")
    if not context:
        return [AiMessage(role="user", content=board.model_input or board.user_input)]
    return context.payload.get("modelHistory") or [AiMessage(role="user", content=board.model_input or board.user_input)]


def _format_private_memory(items: list[AiMessage]) -> str:
    """将最近五条 Agent 私有记忆格式化为可注入 prompt 的文本。"""
    if not items:
        return "无"
    return "\n".join(f"- {item.content}" for item in items[-5:])


def _revision_note(reason: str, language: str) -> str:
    """修订任务附加给模型的说明：上一版为什么被退回、这次必须做到什么。"""
    if language == "zh":
        return (
            f"上一版回复被安全审核退回（{reason}）。请重写：不要包含任何方法、剂量、工具或内部字段，"
            "先表达关心，再给出立即可做的安全步骤和新加坡求助渠道（995、SOS 1767、mindline 1771）。"
        )
    return (
        f"The previous draft was rejected by the safety review ({reason}). Rewrite it: include no methods, doses, "
        "tools or internal fields; acknowledge the student, then give immediate safety steps and Singapore "
        "resources (995, SOS 1767, mindline 1771)."
    )
