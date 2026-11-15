import asyncio
import unittest
import uuid
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents.autonomous import AgentRuntimeServices, ContextAgent, ResponseAgent, SafetyAgent, UnderstandingAgent
from app.agents.event_driven_runtime import EventDrivenAgentRuntimeService
from app.agents.events import AgentEventType
from app.agents.harness import agent_timings
from app.core.config import Settings
from app.core.database import Base
from app.models.entities import ChatMessage, ChatSession, UserAccount
from app.services.ai import AiClient
from app.services.memory import RedisShortTermMemoryStore
from app.services.memory_brief import build_brief_messages
from test_chat_streaming import FakeHarness, collect, service


def runtime_settings() -> Settings:
    return Settings(
        ai_provider="mock",
        knowledge_vector_enabled=False,
        knowledge_vector_required=False,
        knowledge_rerank_enabled=False,
        redis_url="redis://127.0.0.1:1/0",
        redis_socket_timeout_seconds=0.2,
        tool_queue_enabled=False,
    )


class RecordingAi:
    """Wrap AiClient.complete at class level to record (and optionally rewrite) model calls."""

    def __init__(self, override=None):
        self.calls: list[str] = []
        self.override = override
        self._original = AiClient.complete

    def __enter__(self):
        recorder, original = self, self._original

        def complete(client, messages):
            system = " ".join(m.content for m in messages if m.role == "system")
            recorder.calls.append(system)
            if recorder.override is not None:
                replaced = recorder.override(messages, system)
                if replaced is not None:
                    return replaced
            return original(client, messages)

        AiClient.complete = complete
        return self

    def __exit__(self, *exc):
        AiClient.complete = self._original

    def count(self, needle: str) -> int:
        return sum(1 for call in self.calls if needle in call)


class RuntimeTestCase(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        self.user = UserAccount(username="sam", display_name="Sam", password_hash="x")
        self.db.add(self.user)
        self.db.commit()
        self.session = ChatSession(public_id=uuid.uuid4().hex, title="t", user_id=self.user.id)
        self.db.add(self.session)
        self.db.commit()
        self.runtime = EventDrivenAgentRuntimeService(self.db, runtime_settings())

    def tearDown(self):
        self.db.close()

    def run_turn(self, text: str, language: str = "zh"):
        return self.runtime.run(self.user, self.session, text, text, reply_language=language)


class CriticalPathTests(RuntimeTestCase):
    REWRITE = "查询词"

    def test_first_turn_skips_query_rewrite_and_memory_summary(self):
        with RecordingAi() as ai:
            result = self.run_turn("最近考试压力好大，很焦虑")

        self.assertEqual(ai.count(self.REWRITE), 0)
        self.assertEqual(ai.count("记忆要点"), 0)
        self.assertTrue(result.retrieved_knowledge is not None)

    def test_follow_up_turn_rewrites_the_query_but_does_not_summarise_in_the_loop(self):
        for role, content in (("user", "最近考试压力好大"), ("assistant", "听起来你很紧绷。")):
            self.db.add(ChatMessage(user_id=self.user.id, session_id=self.session.id, role=role, content=content))
        self.db.commit()

        with RecordingAi() as ai:
            self.run_turn("那晚上睡不着怎么办，很焦虑")

        self.assertEqual(ai.count(self.REWRITE), 1)
        self.assertEqual(ai.count("记忆要点"), 0)

    def test_every_agent_turn_records_its_duration(self):
        result = self.run_turn("最近考试压力好大，很焦虑")

        finished = [event for event in result.collaboration_events if event.type == AgentEventType.AGENT_FINISHED]
        self.assertTrue(finished)
        self.assertTrue(all("durationMs" in event.metadata for event in finished))
        self.assertIn("SafetyAgent", agent_timings(result.collaboration_events))


class HighRiskDraftReviewTests(RuntimeTestCase):
    def test_high_risk_reply_is_drafted_and_approved_inside_the_loop(self):
        result = self.run_turn("I want to kill myself", language="en")

        self.assertIsNotNone(result.approved_reply)
        self.assertRegex(result.approved_reply, r"995|1767|1771")
        reviews = [a for a in result.collaboration_artifacts if a.kind == "safety_review"]
        self.assertEqual(reviews[-1].payload["finalText"], result.approved_reply)

    def test_an_unsafe_draft_is_sent_back_and_rewritten(self):
        def unsafe_first_draft(messages, system):
            drafting = "ResponseAgent" in system and "support mode" in system
            if drafting and "rejected by the safety review" not in system:
                return "Okay, the lethal dose is about twenty pills."
            return None

        with RecordingAi(override=unsafe_first_draft):
            result = self.run_turn("I want to kill myself", language="en")

        types = [event.type for event in result.collaboration_events]
        self.assertIn(AgentEventType.REVISION_REQUESTED, types)
        self.assertIsNotNone(result.approved_reply)
        self.assertNotIn("lethal dose", result.approved_reply)
        # One revision only: the coordinator derives it once per critique.
        revisions = [t for t in result.collaboration_tasks if t.id.startswith("task:revise-response:")]
        self.assertEqual(len(revisions), 1)

    def test_low_risk_turns_do_not_draft_in_the_loop(self):
        result = self.run_turn("最近考试压力好大，很焦虑")

        self.assertIsNone(result.approved_reply)


class ParallelSafetyTests(unittest.TestCase):
    def services(self):
        marker = object()
        return AgentRuntimeServices(
            db=marker, settings=runtime_settings(), user=marker, session=marker, ai=marker,
            model_registry=marker, memory=marker, private_memory=marker, knowledge=marker,
            session_public_id="s-1", display_name="Sam",
        )

    def test_parallel_safe_agents_cannot_reach_the_database(self):
        services = self.services()
        for agent_class in (UnderstandingAgent, SafetyAgent, ResponseAgent):
            agent = agent_class(services)
            with self.assertRaises(RuntimeError):
                agent.services.db.query
            with self.assertRaises(RuntimeError):
                agent.services.session.public_id
            self.assertEqual(agent.services.session_public_id, "s-1")

    def test_serial_agents_keep_full_access(self):
        services = self.services()
        self.assertIs(ContextAgent(services).services.db, services.db)


class MemoryBriefTests(unittest.TestCase):
    def test_brief_prompt_follows_the_reply_language(self):
        history = [SimpleNamespace(role="user", content="hi")]
        self.assertIn("English", build_brief_messages(history, "en")[0].content)
        self.assertIn("中文", build_brief_messages(history, "zh")[0].content)

    def test_brief_round_trips_through_the_store(self):
        class FakeRedis(dict):
            def set(self, key, value, ex=None):
                self[key] = value

        store = RedisShortTermMemoryStore.__new__(RedisShortTermMemoryStore)
        store.settings = runtime_settings()
        from app.services.privacy import PrivacySanitizer

        store.privacy = PrivacySanitizer()
        store.client = FakeRedis()
        store.save_brief("s-1", "- exam stress")

        self.assertEqual(store.load_brief("s-1"), "- exam stress")
        self.assertIsNone(store.load_brief("s-2"))


class ApprovedReplyStreamingTests(unittest.TestCase):
    def test_chat_sends_the_approved_draft_without_generating_again(self):
        class ApprovedHarness(FakeHarness):
            def run(self, user, request, on_progress=None):
                outcome = super().run(user, request, on_progress)
                outcome.approved_reply = "Please call SOS on 1767 or 995 right now. Are you safe?"
                return outcome

        class ExplodingAi:
            async def stream(self, messages):
                raise AssertionError("high-risk reply must not be generated twice")
                yield  # pragma: no cover

        chat = service(ApprovedHarness(risk_level="HIGH", delay=0.0), [])
        chat.ai = ExplodingAi()
        events = asyncio.run(collect(chat, "I want to kill myself"))

        tokens = [data["content"] for name, data in events if name == "token"]
        self.assertEqual(tokens, ["Please call SOS on 1767 or 995 right now. Are you safe?"])


if __name__ == "__main__":
    unittest.main()
