import threading
import time
import unittest
from types import SimpleNamespace

from app.agents.coordinator import EventDrivenCoordinator
from app.agents.events import AgentArtifact, AgentEventType, AgentTask, AgentTurnResult, CollaborationBlackboard, TaskPriority
from app.agents.registry import AgentCapability, AgentDecision, AgentProfile, AgentRegistry


class TimedAgent:
    """Fake agent that sleeps, so overlap between agents can be measured."""

    def __init__(self, name, capability, confidence, delay, parallel_safe=True):
        self.profile = AgentProfile(
            name=name,
            capabilities=frozenset({capability}),
            system_prompt=name,
            memory_policy="private",
            model_profile=name,
        )
        self.confidence = confidence
        self.delay = delay
        self.parallel_safe = parallel_safe
        self.seen_kinds: tuple[str, ...] = ()
        self.thread = None

    def decide(self, task, board):
        return AgentDecision(True, self.confidence, f"{self.profile.name} claims")

    def act(self, task, board):
        self.seen_kinds = tuple(artifact.kind for artifact in board.artifacts)
        self.thread = threading.current_thread().name
        time.sleep(self.delay)
        return AgentTurnResult(
            artifacts=(
                AgentArtifact(
                    id=f"{self.profile.name}:artifact",
                    owner=self.profile.name,
                    kind=self.profile.name,
                    payload={},
                    task_id=task.id,
                ),
            )
        )


def coordinator(agents, parallel=True, observer=None):
    settings = SimpleNamespace(
        agent_max_rounds=1,
        agent_max_claims_per_round=4,
        agent_max_claims_per_agent=1,
        agent_final_acceptance_min_confidence=0.6,
        agent_parallel_enabled=parallel,
    )
    coordinator_agent = SimpleNamespace(
        name="CoordinatorAgent",
        root_task=lambda board: AgentTask(id="task:root", title="Resolve", priority=TaskPriority.NORMAL, metadata={"kind": "root"}),
        remember_acceptance=lambda artifact_id, reason: None,
    )
    return EventDrivenCoordinator(AgentRegistry(agents), coordinator_agent, settings, observer=observer)


class ParallelCoordinatorTests(unittest.TestCase):
    def board(self):
        return CollaborationBlackboard(turn_id="t1", user_input="hello", model_input="hello")

    def test_independent_agents_in_one_round_overlap_in_time(self):
        agents = [
            TimedAgent("AgentA", AgentCapability.UNDERSTANDING, 0.9, 0.3),
            TimedAgent("AgentB", AgentCapability.SAFETY, 0.8, 0.3),
        ]
        started = time.perf_counter()
        coordinator(agents).run(self.board())
        elapsed = time.perf_counter() - started

        self.assertLess(elapsed, 0.5, "two 0.3s agents should run concurrently")
        self.assertNotEqual(agents[0].thread, agents[1].thread)

    def test_disabling_parallelism_restores_sequential_execution(self):
        agents = [
            TimedAgent("AgentA", AgentCapability.UNDERSTANDING, 0.9, 0.2),
            TimedAgent("AgentB", AgentCapability.SAFETY, 0.8, 0.2),
        ]
        started = time.perf_counter()
        coordinator(agents, parallel=False).run(self.board())

        self.assertGreaterEqual(time.perf_counter() - started, 0.4)

    def test_merge_order_is_deterministic_regardless_of_finish_order(self):
        # AgentA ranks first but finishes last; its artifact must still be merged first.
        agents = [
            TimedAgent("AgentA", AgentCapability.UNDERSTANDING, 0.9, 0.25),
            TimedAgent("AgentB", AgentCapability.SAFETY, 0.8, 0.0),
        ]
        result = coordinator(agents).run(self.board())

        owners = [artifact.owner for artifact in result.artifacts]
        self.assertEqual(owners, ["AgentA", "AgentB"])

    def test_db_bound_agent_keeps_its_place_in_priority_order(self):
        # A (parallel) ranks above B (db-bound), which ranks above C (parallel).
        # B must see A's result, C must see B's, and A/C must not be batched together across B.
        first = TimedAgent("AgentA", AgentCapability.SAFETY, 0.9, 0.0)
        db_bound = TimedAgent("ContextLike", AgentCapability.CONTEXT, 0.8, 0.0, parallel_safe=False)
        last = TimedAgent("ResponseLike", AgentCapability.RESPONSE, 0.7, 0.0)
        result = coordinator([first, db_bound, last]).run(self.board())

        self.assertIn("AgentA", db_bound.seen_kinds)
        self.assertIn("ContextLike", last.seen_kinds)
        self.assertEqual(db_bound.thread, threading.current_thread().name)
        self.assertEqual([artifact.owner for artifact in result.artifacts], ["AgentA", "ContextLike", "ResponseLike"])

    def test_observer_hears_every_claim_and_failures_do_not_break_the_run(self):
        heard = []

        def observer(agent_name):
            heard.append(agent_name)
            raise RuntimeError("observer is broken")

        agents = [
            TimedAgent("AgentA", AgentCapability.UNDERSTANDING, 0.9, 0.0),
            TimedAgent("AgentB", AgentCapability.SAFETY, 0.8, 0.0),
        ]
        result = coordinator(agents, observer=observer).run(self.board())

        self.assertEqual(sorted(heard), ["AgentA", "AgentB"])
        claimed = [event.actor for event in result.events if event.type == AgentEventType.TASK_CLAIMED]
        self.assertEqual(sorted(claimed), ["AgentA", "AgentB"])


if __name__ == "__main__":
    unittest.main()
