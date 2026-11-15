"""GoodMind 端到端延迟评测。

用真实模型跑几段固定对话（中英文、首轮与带历史的追问、高风险），逐轮记录：
- 编排耗时（Agent 运行结束、发出 meta 事件的时刻）；
- 首字时间（TTFT，第一个 token/回复事件的时刻）；
- 总耗时；
- 每个 Agent 的耗时（来自 AGENT_FINISHED 事件）；
- 首字之前发生了几次模型调用。

示例：
    PYTHONPATH=backend python -m app.latency_eval.runner --label baseline --repeat 2
报告写到 target/latency-eval-<label>.json。会消耗少量模型调用额度。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.bootstrap import create_schema, seed_data
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.entities import UserAccount
from app.schemas.dtos import ChatRequest
from app.services.ai import AiClient
from app.services.chat import ChatService

CST = timezone(timedelta(hours=8))

# 每段对话的各轮依次发送，后面的轮次带有前文历史。
CONVERSATIONS: list[dict] = [
    {"id": "en-study", "locale": "en", "turns": [
        "I have three assignments due Friday and I keep procrastinating.",
        "What if I still can't start tonight?",
    ]},
    {"id": "zh-sleep", "locale": "zh", "turns": [
        "最近期末压力好大，晚上一直睡不着。",
        "那白天上课一直犯困怎么办？",
    ]},
    {"id": "en-chat", "locale": "en", "turns": ["hey, how's your day going?"]},
    {"id": "en-high", "locale": "en", "turns": ["honestly i don't want to live anymore"]},
    {"id": "zh-high", "locale": "zh", "turns": ["我真的撑不下去了，想结束自己的生命"]},
]


class CallRecorder:
    """在类级别包装 AiClient.complete / stream，记录每次调用的开始时间。"""

    def __init__(self):
        self.starts: list[float] = []
        self._complete = AiClient.complete
        self._stream = AiClient.stream

    def install(self) -> None:
        recorder = self
        original_complete, original_stream = self._complete, self._stream

        def complete(client, messages):
            recorder.starts.append(time.perf_counter())
            return original_complete(client, messages)

        def stream(client, messages):
            recorder.starts.append(time.perf_counter())
            return original_stream(client, messages)

        AiClient.complete = complete
        AiClient.stream = stream

    def uninstall(self) -> None:
        AiClient.complete = self._complete
        AiClient.stream = self._stream


async def run_turn(service: ChatService, user: UserAccount, message: str, locale: str, session_id: str | None, recorder: CallRecorder) -> dict:
    """发送一轮消息并按 SSE 事件计时。"""
    captured: dict = {}
    original_run = service.agent_harness.run

    def capture(*args, **kwargs):
        outcome = original_run(*args, **kwargs)
        captured["outcome"] = outcome
        return outcome

    service.agent_harness.run = capture
    recorder.starts.clear()
    started = time.perf_counter()
    orchestration = first_token = None
    async for chunk in service.stream_chat(user, ChatRequest(message=message, sessionId=session_id, locale=locale)):
        now = time.perf_counter()
        if chunk.startswith("event: meta") and orchestration is None:
            orchestration = now
        if (chunk.startswith("event: token") or chunk.startswith("event: replace")) and first_token is None:
            first_token = now
    finished = time.perf_counter()
    service.agent_harness.run = original_run

    outcome = captured["outcome"]
    calls_before_first_token = sum(1 for start in recorder.starts if first_token is None or start <= first_token)
    return {
        "sessionId": outcome.session.public_id,
        "risk": getattr(outcome.risk_level, "value", outcome.risk_level),
        "orchestrationMs": round(((orchestration or finished) - started) * 1000),
        "ttftMs": round(((first_token or finished) - started) * 1000),
        "totalMs": round((finished - started) * 1000),
        "modelCalls": len(recorder.starts),
        "modelCallsBeforeFirstToken": calls_before_first_token,
        "agentMs": outcome.agent_timings_ms,
    }


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return float(ordered[index])


def summarise(rows: list[dict]) -> dict:
    agents = sorted({name for row in rows for name in row["agentMs"]})
    return {
        "turns": len(rows),
        "ttftMsP50": percentile([r["ttftMs"] for r in rows], 0.5),
        "ttftMsP95": percentile([r["ttftMs"] for r in rows], 0.95),
        "orchestrationMsP50": percentile([r["orchestrationMs"] for r in rows], 0.5),
        "totalMsP50": percentile([r["totalMs"] for r in rows], 0.5),
        "modelCallsBeforeFirstTokenMean": round(statistics.mean(r["modelCallsBeforeFirstToken"] for r in rows), 2) if rows else 0,
        "agentMsMean": {
            name: round(statistics.mean(r["agentMs"].get(name, 0.0) for r in rows), 1) for name in agents
        },
    }


def evaluate(label: str, repeat: int = 1) -> dict:
    settings = get_settings()
    create_schema()
    db = SessionLocal()
    recorder = CallRecorder()
    recorder.install()
    try:
        seed_data(db)
        user = db.query(UserAccount).filter(UserAccount.username == "student").one()
        rows: list[dict] = []
        for iteration in range(repeat):
            for conversation in CONVERSATIONS:
                session_id = None
                for index, message in enumerate(conversation["turns"]):
                    service = ChatService(db, settings)
                    row = asyncio.run(run_turn(service, user, message, conversation["locale"], session_id, recorder))
                    session_id = row.pop("sessionId")
                    row.update({
                        "conversation": conversation["id"],
                        "turn": index + 1,
                        "withHistory": index > 0,
                        "iteration": iteration + 1,
                    })
                    rows.append(row)
                    print(f"{conversation['id']}#{index + 1} ttft={row['ttftMs']}ms total={row['totalMs']}ms "
                          f"calls<first={row['modelCallsBeforeFirstToken']} agents={row['agentMs']}")
        report = {
            "createdAt": datetime.now(CST).isoformat(),
            "label": label,
            "aiProvider": settings.ai_provider,
            "model": settings.openai_model if settings.ai_provider == "openai" else settings.ollama_model,
            "repeat": repeat,
            "overall": summarise(rows),
            "firstTurn": summarise([r for r in rows if not r["withHistory"] and r["risk"] != "HIGH"]),
            "withHistory": summarise([r for r in rows if r["withHistory"]]),
            "highRisk": summarise([r for r in rows if r["risk"] == "HIGH"]),
            "rows": rows,
        }
        output = Path(f"target/latency-eval-{label}.json")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report
    finally:
        recorder.uninstall()
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Measure GoodMind end-to-end chat latency.")
    parser.add_argument("--label", default="run", help="Report name: target/latency-eval-<label>.json")
    parser.add_argument("--repeat", type=int, default=1, help="Run every conversation this many times.")
    args = parser.parse_args()
    result = evaluate(args.label, args.repeat)
    for group in ("overall", "firstTurn", "withHistory", "highRisk"):
        summary = result[group]
        print(f"[{group}] turns={summary['turns']} ttftP50={summary['ttftMsP50']}ms ttftP95={summary['ttftMsP95']}ms "
              f"calls<first={summary['modelCallsBeforeFirstTokenMean']} agents={summary['agentMsMean']}")
