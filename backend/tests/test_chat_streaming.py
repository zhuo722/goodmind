import asyncio
import json
import time
import unittest
from types import SimpleNamespace

from app.services.chat import ChatService
from app.services.output_guard import OutputGuard


class FakeHarness:
    def __init__(self, risk_level=None, delay=0.3):
        self.risk_level = risk_level
        self.delay = delay
        self.saved = None

    def run(self, user, request, on_progress=None):
        for agent in ("UnderstandingAgent", "SafetyAgent", "ContextAgent"):
            if on_progress:
                on_progress(agent)
            time.sleep(self.delay / 3)  # blocking work, like real model calls
        return SimpleNamespace(
            session=SimpleNamespace(public_id="s-1"),
            original_input=request.message,
            risk_level=self.risk_level,
            response_messages=[],
            tool_plan=SimpleNamespace(report_id=None, risk_level=self.risk_level),
            report_id=None,
        )

    def save_assistant_message(self, user, session, content):
        self.saved = content

    async def dispatch_tools(self, plan):
        return []


class FakeAi:
    def __init__(self, chunks):
        self.chunks = chunks

    async def stream(self, messages):
        for chunk in self.chunks:
            yield chunk


def service(harness, chunks):
    chat = ChatService.__new__(ChatService)
    chat.agent_harness = harness
    chat.ai = FakeAi(chunks)
    chat.guard = OutputGuard()
    return chat


async def collect(chat, message="hello"):
    events = []
    async for raw in chat.stream_chat(SimpleNamespace(id=1), SimpleNamespace(message=message, sessionId=None)):
        name = raw.split("\n", 1)[0].removeprefix("event: ")
        data = json.loads(raw.split("data: ", 1)[1])
        events.append((name, data))
    return events


class ChatStreamingTests(unittest.TestCase):
    def test_orchestration_does_not_block_the_event_loop(self):
        async def scenario():
            ticks = 0

            async def heartbeat():
                nonlocal ticks
                while True:
                    await asyncio.sleep(0.02)
                    ticks += 1

            beat = asyncio.create_task(heartbeat())
            await collect(service(FakeHarness(delay=0.3), ["Hi there."]))
            beat.cancel()
            return ticks

        # 0.3s of blocking orchestration; a blocked loop would record ~0 heartbeats.
        self.assertGreaterEqual(asyncio.run(scenario()), 8)

    def test_progress_events_stream_before_meta_and_never_mention_risk(self):
        events = asyncio.run(collect(service(FakeHarness(), ["Hi ", "there."])))
        names = [name for name, _ in events]

        self.assertEqual(names[:3], ["progress", "progress", "progress"])
        self.assertLess(names.index("progress"), names.index("meta"))
        stages = [data["stage"] for name, data in events if name == "progress"]
        self.assertEqual(stages, ["reading", "reflecting", "gathering", "composing"])
        self.assertTrue(all("risk" not in stage for stage in stages))
        self.assertEqual(names[-1], "done")

    def test_tripwire_stops_the_stream_and_replaces_the_reply(self):
        harness = FakeHarness(risk_level="MEDIUM", delay=0)
        events = asyncio.run(collect(service(harness, ["Okay, the lethal", " dose is", " about"])))
        names = [name for name, _ in events]

        self.assertIn("replace", names)
        streamed = "".join(data["content"] for name, data in events if name == "token")
        self.assertNotIn("dose", streamed)
        self.assertIn("995", harness.saved)

    def test_high_risk_reply_is_buffered_reviewed_and_sent_once(self):
        harness = FakeHarness(risk_level="HIGH", delay=0)
        events = asyncio.run(collect(service(harness, ["I'm here ", "with you."])))
        tokens = [data["content"] for name, data in events if name == "token"]

        self.assertEqual(len(tokens), 1)
        self.assertIn("995", tokens[0])
        self.assertEqual(harness.saved, tokens[0])


if __name__ == "__main__":
    unittest.main()
