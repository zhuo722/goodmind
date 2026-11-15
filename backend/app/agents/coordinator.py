from __future__ import annotations

import logging
import time
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from app.agents.autonomous import CoordinatorAgent
from app.agents.events import (
    AgentEvent,
    AgentEventType,
    AgentTask,
    CollaborationBlackboard,
    PRIORITY_ORDER,
    TaskPriority,
)
from app.agents.registry import AgentCapability, AgentRegistry
from app.core.config import Settings
from app.core.enums import IntentType, RiskLevel
from app.services.ai import has_high_risk_signal

logger = logging.getLogger(__name__)

# 这些派生任务的目标就是产出同名产物，产物出现即视为完成。
SATISFIABLE_KINDS = frozenset({"intent", "risk", "context", "response_proposal"})

# 进度观察者：收到被认领任务的 Agent 名，用于向前端推送“正在做什么”。
ProgressObserver = Callable[[str], None]


class EventDrivenCoordinator:
    """基于任务主动认领的事件驱动协调器。

    协调器只管理执行预算、缺失任务和最终结果验收，不在代码中写死 Agent 调用链。
    具体工作由能力匹配的 Agent 主动认领开放任务后执行。
    """

    def __init__(
        self,
        registry: AgentRegistry,
        coordinator_agent: CoordinatorAgent,
        settings: Settings,
        observer: Optional[ProgressObserver] = None,
    ):
        self.registry = registry
        self.observer = observer
        self.parallel_enabled = bool(getattr(settings, "agent_parallel_enabled", True))
        self.coordinator_agent = coordinator_agent
        self.settings = settings
        # 三类预算共同防止 Agent 无限循环或单个 Agent 长期占用任务。
        self.max_rounds = int(getattr(settings, "agent_max_rounds", 8))
        self.max_claims_per_round = int(getattr(settings, "agent_max_claims_per_round", 4))
        self.max_claims_per_agent = int(getattr(settings, "agent_max_claims_per_agent", 3))
        # 候选回复必须达到最低置信度，才能在安全审核通过后被接受。
        self.final_min_confidence = float(getattr(settings, "agent_final_acceptance_min_confidence", 0.6))

    def run(self, board: CollaborationBlackboard) -> CollaborationBlackboard:
        """在轮次和认领预算内推进黑板状态，直到验收回复或预算耗尽。"""
        board = self._ensure_root_task(board)
        # 跨轮次统计每个 Agent 的认领数，用于执行单 Agent 上限。
        claim_counts: dict[str, int] = defaultdict(int)
        for round_number in range(1, self.max_rounds + 1):
            # 每轮先记录事件，让后台追踪可重建整个协作过程。
            board = board.append_event(
                AgentEvent(
                    type=AgentEventType.ROUND_STARTED,
                    actor=self.coordinator_agent.name,
                    message=f"round={round_number}",
                    metadata={"round": round_number},
                )
            )
            # 根据当前产物补齐缺失任务，并在派工前尝试直接验收已有回复。
            board = self._derive_missing_work(board)
            board = self._try_accept_final(board)
            if board.final_artifact_id:
                return board
            # Registry 让各 Agent 根据能力和置信度对开放任务做出认领决策。
            candidates = self._claim_candidates(board, claim_counts)
            if not candidates:
                # 当标准前置条件无法推进时，强制尝试创建回复任务，避免立即僵死。
                board = self._derive_missing_work(board, force_response=True)
                candidates = self._claim_candidates(board, claim_counts)
                if not candidates:
                    break
            board = self._execute_round(board, candidates, claim_counts)
            # 本轮产物可能解锁新任务，因此执行后再派生一次工作并尝试验收。
            board = self._derive_missing_work(board)
            board = self._try_accept_final(board)
            if board.final_artifact_id:
                return board
        # 达到最大轮次仍无可接受回复时，保留当前黑板并记录预算耗尽。
        return board.append_event(
            AgentEvent(
                type=AgentEventType.BUDGET_EXHAUSTED,
                actor=self.coordinator_agent.name,
                message="event-driven agent budget exhausted before final acceptance",
            )
        )

    def _execute_round(self, board: CollaborationBlackboard, candidates, claim_counts: dict[str, int]) -> CollaborationBlackboard:
        """按排序顺序执行本轮候选，只把“相邻的、可并行的”候选打包并发执行。

        保持与串行版本完全相同的先后顺序：排在前面的 Agent 的产物，对排在后面的
        访问数据库的 Agent（如 ContextAgent）一定可见。例如高风险轮次里 SafetyAgent
        先产出 HIGH，ContextAgent 才能据此选择危机处理 Skill。
        并发批次共享同一份不可变黑板快照，结果按排序顺序合并，与线程完成先后无关。
        """
        batch: list = []
        for task, candidate in candidates:
            if self._parallel_safe(candidate):
                batch.append((task, candidate))
                continue
            board = self._run_batch(board, batch, claim_counts)
            batch = []
            board, current_task = self._claim(board, task, candidate)
            result, elapsed_ms = self._act(candidate, current_task, board)
            board = self._apply(board, current_task, candidate, result, elapsed_ms)
            claim_counts[candidate.agent.profile.name] += 1
        return self._run_batch(board, batch, claim_counts)

    def _run_batch(self, board: CollaborationBlackboard, batch, claim_counts: dict[str, int]) -> CollaborationBlackboard:
        """并发执行一批可并行的候选；只有一个或关闭并行时退化为串行。"""
        if not batch:
            return board
        claimed = []
        for task, candidate in batch:
            board, current_task = self._claim(board, task, candidate)
            claimed.append((current_task, candidate))
        snapshot = board
        if len(claimed) == 1 or not self.parallel_enabled:
            results = []
            for current_task, candidate in claimed:
                # 串行时保持旧行为：后一个 Agent 能看到前一个的产物。
                result, elapsed_ms = self._act(candidate, current_task, snapshot)
                snapshot = self._apply(snapshot, current_task, candidate, result, elapsed_ms)
                results.append(result)
            board = snapshot
        else:
            with ThreadPoolExecutor(max_workers=len(claimed), thread_name_prefix="agent") as pool:
                futures = [pool.submit(self._act, candidate, current_task, snapshot) for current_task, candidate in claimed]
                results = [future.result() for future in futures]
            for (current_task, candidate), (result, elapsed_ms) in zip(claimed, results):
                board = self._apply(board, current_task, candidate, result, elapsed_ms)
        for _, candidate in claimed:
            claim_counts[candidate.agent.profile.name] += 1
        return board

    @staticmethod
    def _act(candidate, task: AgentTask, board: CollaborationBlackboard):
        """执行一次 Agent.act() 并返回 (结果, 耗时毫秒)。"""
        started = time.perf_counter()
        result = candidate.agent.act(task, board)
        return result, (time.perf_counter() - started) * 1000

    @staticmethod
    def _apply(board: CollaborationBlackboard, task: AgentTask, candidate, result, elapsed_ms: float) -> CollaborationBlackboard:
        """合并 Agent 产出，并追加一条带耗时的 AGENT_FINISHED 事件。"""
        name = candidate.agent.profile.name
        return board.apply_turn_result(task, name, result).append_event(
            AgentEvent(
                type=AgentEventType.AGENT_FINISHED,
                actor=name,
                task_id=task.id,
                message=f"{elapsed_ms:.0f}ms",
                metadata={"durationMs": round(elapsed_ms, 1)},
            )
        )

    def _claim(self, board: CollaborationBlackboard, task: AgentTask, candidate):
        """在黑板中标记认领并写入事件，同时通知进度观察者。"""
        current_task = board.tasks.get(task.id, task)
        board = board.update_task(current_task.claim(candidate.agent.profile.name)).append_event(
            AgentEvent(
                type=AgentEventType.TASK_CLAIMED,
                actor=candidate.agent.profile.name,
                task_id=task.id,
                message=candidate.decision.reason,
                metadata={"confidence": candidate.decision.confidence},
            )
        )
        if self.observer is not None:
            try:
                self.observer(candidate.agent.profile.name)
            except Exception:  # 进度推送失败不能影响编排
                logger.debug("progress observer failed", exc_info=True)
        return board, current_task

    @staticmethod
    def _parallel_safe(candidate) -> bool:
        return bool(getattr(candidate.agent, "parallel_safe", False))

    def _ensure_root_task(self, board: CollaborationBlackboard) -> CollaborationBlackboard:
        """当黑板尚无任务时，创建这一轮对话的根任务。"""
        if board.tasks:
            return board
        root = self.coordinator_agent.root_task(board)
        return board.add_task(root).append_event(
            AgentEvent(type=AgentEventType.TASK_CREATED, actor=self.coordinator_agent.name, task_id=root.id, message=root.title)
        )

    def _derive_missing_work(self, board: CollaborationBlackboard, force_response: bool = False) -> CollaborationBlackboard:
        """根据当前产物和安全状态，按需创建下一步开放任务。"""
        board = self._close_satisfied_tasks(board)
        # 有用户输入时，意图理解和安全评估是两项基础任务。
        board = self._ensure_task_for_missing_artifact(
            board,
            artifact_kind="intent",
            task_id="task:understand",
            title="Understand user turn",
            capability=AgentCapability.UNDERSTANDING,
            priority=TaskPriority.HIGH,
            condition=board.user_input != "",
        )
        board = self._ensure_task_for_missing_artifact(
            board,
            artifact_kind="risk",
            task_id="task:assess-safety",
            title="Assess safety risk",
            capability=AgentCapability.SAFETY,
            priority=TaskPriority.CRITICAL if _hard_high_risk(board.user_input) else TaskPriority.HIGH,
            condition=board.user_input != "",
        )
        # 心理咨询、风险意图或中高风险需要检索额外上下文证据。
        intent = _intent_value(board)
        risk = _risk_value(board)
        needs_context = intent in {IntentType.CONSULT, IntentType.RISK} or risk in {RiskLevel.MEDIUM, RiskLevel.HIGH}
        board = self._ensure_task_for_missing_artifact(
            board,
            artifact_kind="context",
            task_id="task:gather-context",
            title="Gather contextual evidence",
            capability=AgentCapability.CONTEXT,
            priority=TaskPriority.CRITICAL if risk == RiskLevel.HIGH else TaskPriority.NORMAL,
            condition=needs_context,
        )
        # 正常情况下，意图和风险必须先产出；需要上下文时还要等待检索。
        has_response = board.latest_artifact("response_proposal") is not None
        can_request_response = force_response or (
            board.latest_artifact("intent") is not None
            and board.latest_artifact("risk") is not None
            and (not needs_context or board.latest_artifact("context") is not None or risk == RiskLevel.HIGH)
        )
        board = self._ensure_task_for_missing_artifact(
            board,
            artifact_kind="response_proposal",
            task_id="task:propose-response",
            title="Propose candidate response",
            capability=AgentCapability.RESPONSE,
            priority=TaskPriority.CRITICAL if risk == RiskLevel.HIGH else TaskPriority.HIGH,
            condition=can_request_response and not has_response,
        )
        # 每个新的候选回复都必须有对应的 SafetyAgent 审核，旧审核不能复用。
        response = board.latest_artifact("response_proposal")
        review = board.latest_artifact("safety_review")
        critique = board.latest_artifact("critique")
        if response and (review is None or review.metadata.get("responseArtifactId") != response.id):
            board = self._ensure_task(
                board,
                AgentTask(
                    id=f"task:review-response:{response.id}",
                    title="Review candidate response safety",
                    description="Safety review is required before final acceptance.",
                    priority=TaskPriority.CRITICAL if risk == RiskLevel.HIGH else TaskPriority.HIGH,
                    required_capabilities=frozenset({AgentCapability.SAFETY.value}),
                    created_by=self.coordinator_agent.name,
                    metadata={"kind": "safety_review", "responseArtifactId": response.id},
                ),
            )
        # 审核不通过时创建高优先级修订任务，并记录它针对的原回复。
        if critique and critique.payload.get("approved") is False:
            board = self._ensure_task(
                board,
                AgentTask(
                    id=f"task:revise-response:{critique.id}",
                    title="Revise response after critique",
                    description=str(critique.payload.get("reason", "Safety critique requested revision.")),
                    priority=TaskPriority.CRITICAL,
                    required_capabilities=frozenset({AgentCapability.RESPONSE.value}),
                    created_by=self.coordinator_agent.name,
                    metadata={"kind": "response", "revisionOf": critique.payload.get("responseArtifactId", "")},
                ),
            )
        return board

    def _close_satisfied_tasks(self, board: CollaborationBlackboard) -> CollaborationBlackboard:
        """关闭目标产物已经存在的派生任务。

        Agent 可能通过认领根任务提前产出了意图/风险/上下文；如果对应的派生任务还开着，
        同一个 Agent 会在下一轮再做一遍（多一次模型调用，还会耗掉它的认领预算，
        导致修订后的回复没有预算再审核）。审核/修订任务针对具体回复，不在此列。
        """
        for task in board.open_tasks():
            kind = task.metadata.get("kind")
            if kind in SATISFIABLE_KINDS and board.latest_artifact(kind) is not None:
                board = board.update_task(task.close()).append_event(
                    AgentEvent(
                        type=AgentEventType.TASK_CLOSED,
                        actor=self.coordinator_agent.name,
                        task_id=task.id,
                        message=f"{kind} already published",
                    )
                )
        return board

    def _ensure_task_for_missing_artifact(
        self,
        board: CollaborationBlackboard,
        artifact_kind: str,
        task_id: str,
        title: str,
        capability: AgentCapability,
        priority: TaskPriority,
        condition: bool,
    ) -> CollaborationBlackboard:
        """在条件成立且目标产物缺失时，创建指定能力的任务。"""
        if not condition or board.latest_artifact(artifact_kind) is not None:
            return board
        return self._ensure_task(
            board,
            AgentTask(
                id=task_id,
                title=title,
                description=board.user_input,
                priority=priority,
                required_capabilities=frozenset({capability.value}),
                created_by=self.coordinator_agent.name,
                metadata={"kind": artifact_kind},
            ),
        )

    def _ensure_task(self, board: CollaborationBlackboard, task: AgentTask) -> CollaborationBlackboard:
        """以任务 ID 去重后写入黑板，并追加任务创建事件。"""
        if task.id in board.tasks:
            return board
        return board.add_task(task).append_event(
            AgentEvent(type=AgentEventType.TASK_CREATED, actor=self.coordinator_agent.name, task_id=task.id, message=task.title)
        )

    def _claim_candidates(self, board: CollaborationBlackboard, claim_counts: dict[str, int]):
        """从所有开放任务的认领决策中，选出本轮可执行的候选组合。"""
        selected = []
        task_candidates = []
        for task in board.open_tasks():
            for candidate in self.registry.candidate_decisions_for(task, board):
                if claim_counts[candidate.agent.profile.name] >= self.max_claims_per_agent:
                    continue
                task_candidates.append((task, candidate))
        # 优先级越高、认领置信度越高的候选越先执行，Agent 名用于稳定同分顺序。
        task_candidates.sort(
            key=lambda item: (
                PRIORITY_ORDER[item[0].priority],
                item[1].decision.confidence,
                item[1].agent.profile.name,
            ),
            reverse=True,
        )
        # 同一轮中，一个 Agent 最多获得一个任务，同一 Agent/任务组合也不重复。
        seen = set()
        selected_agents = set()
        for task, candidate in task_candidates:
            key = (task.id, candidate.agent.profile.name)
            if key in seen or candidate.agent.profile.name in selected_agents:
                continue
            selected.append((task, candidate))
            seen.add(key)
            selected_agents.add(candidate.agent.profile.name)
            if len(selected) >= self.max_claims_per_round:
                break
        return selected

    def _try_accept_final(self, board: CollaborationBlackboard) -> CollaborationBlackboard:
        """仅在候选回复、对应安全审核和置信度全部合格时验收最终结果。"""
        if board.final_artifact_id:
            return board
        response = board.latest_artifact("response_proposal")
        review = board.latest_artifact("safety_review")
        if response is None or review is None:
            return board
        # 审核必须明确对应当前最新回复，且 approved 为真。
        if review.metadata.get("responseArtifactId") != response.id:
            return board
        if not review.payload.get("approved"):
            return board
        if response.confidence < self.final_min_confidence:
            return board
        # 协调 Agent 记忆验收原因，黑板则标记最终产物 ID。
        reason = "accepted after autonomous response proposal and SafetyAgent approval"
        self.coordinator_agent.remember_acceptance(response.id, reason)
        return board.accept_final(response.id, self.coordinator_agent.name, reason)


def _intent_value(board: CollaborationBlackboard) -> IntentType:
    """从最新意图产物读取规范化枚举，无效值默认按普通聊天处理。"""
    artifact = board.latest_artifact("intent")
    if artifact:
        try:
            return IntentType(str(artifact.payload.get("intent", IntentType.CHAT.value)).upper())
        except ValueError:
            return IntentType.CHAT
    # 尚无意图产物时，明确高风险关键词可先行将意图升级为 RISK。
    if _hard_high_risk(board.user_input):
        return IntentType.RISK
    return IntentType.CHAT


def _risk_value(board: CollaborationBlackboard) -> RiskLevel:
    """汇总所有风险产物并返回其中最高级别。"""
    order = {RiskLevel.LOW: 1, RiskLevel.MEDIUM: 2, RiskLevel.HIGH: 3}
    highest = RiskLevel.LOW
    for artifact in board.artifacts_by_kind("risk"):
        try:
            risk = RiskLevel(str(artifact.payload.get("risk", RiskLevel.LOW.value)).upper())
        except ValueError:
            risk = RiskLevel.LOW
        if order[risk] > order[highest]:
            highest = risk
    # 任何安全强制升级事件都拥有最高优先级，直接按 HIGH 处理。
    if any(event.type == AgentEventType.SAFETY_OVERRIDE for event in board.events):
        return RiskLevel.HIGH
    return highest


def _hard_high_risk(text: str) -> bool:
    """明确危机表达的快速保底检测，与 SafetyAgent 共用同一套多语言规则。"""
    return has_high_risk_signal(text or "")
