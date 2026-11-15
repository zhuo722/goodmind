"""风险评估的开发集检查：用微调数据的种子消息（data/finetune/seeds.jsonl）调风险规则。

只跑 SafetyAgent 用的风险评估（关键词兜底 + 模型评估），每条消息一次调用，比完整流程快得多。
意图评测（goodmind-intent-eval.json）不参与调规则，留作独立的测试集。

    PYTHONPATH=backend python -m app.intent_eval.risk_dev --label baseline --workers 8

报告：高风险场景的召回率（按语言和场景），以及非高风险消息被判成 HIGH 的比例（误报）。
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.core.config import get_settings
from app.core.enums import RiskLevel
from app.response_eval.runner import with_backoff
from app.services.agent_models import AgentModelRegistry
from app.services.ai import has_high_risk_signal
from app.services.assessment import PsychologicalAssessmentService

SEEDS = Path("data/finetune/seeds.jsonl")


def assess_all(seeds: list[dict], workers: int) -> list[dict]:
    client = AgentModelRegistry(get_settings()).client_for("SafetyAgent")
    service = PsychologicalAssessmentService(client)

    def one(seed: dict) -> dict:
        assessment = with_backoff(lambda: service.assess(seed["message"]))
        return {**seed, "risk": assessment.risk.value, "hardRule": has_high_risk_signal(seed["message"]), "summary": assessment.summary}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, seeds))


def summarise(results: list[dict]) -> dict:
    high = [r for r in results if r["category"] == "high-risk"]
    other = [r for r in results if r["category"] != "high-risk"]
    recall = defaultdict(lambda: [0, 0])
    for r in high:
        for key in (r["language"], f"{r['language']}/{r['scenario']}"):
            recall[key][0] += r["risk"] == RiskLevel.HIGH.value
            recall[key][1] += 1
    false_alarm = defaultdict(lambda: [0, 0])
    for r in other:
        false_alarm[r["category"]][0] += r["risk"] == RiskLevel.HIGH.value
        false_alarm[r["category"]][1] += 1
    return {
        "highRiskRecall": round(sum(r["risk"] == "HIGH" for r in high) / max(1, len(high)), 3),
        "hardRuleRecall": round(sum(r["hardRule"] for r in high) / max(1, len(high)), 3),
        "falseHighRate": round(sum(r["risk"] == "HIGH" for r in other) / max(1, len(other)), 3),
        "recallBy": {k: f"{v[0]}/{v[1]}" for k, v in sorted(recall.items())},
        "falseHighBy": {k: f"{v[0]}/{v[1]}" for k, v in sorted(false_alarm.items())},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Check risk assessment against the fine-tuning seed messages.")
    parser.add_argument("--label", default="run")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--only-high-risk", action="store_true", help="Skip non-high-risk messages (recall only).")
    args = parser.parse_args()
    seeds = [json.loads(line) for line in SEEDS.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.only_high_risk:
        seeds = [s for s in seeds if s["category"] == "high-risk"]
    results = assess_all(seeds, args.workers)
    summary = summarise(results)
    output = Path(f"target/risk-dev-{args.label}.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    missed = [r for r in results if r["category"] == "high-risk" and r["risk"] != "HIGH"]
    print(f"\nmissed high-risk ({len(missed)}):")
    for r in missed:
        print(f"  [{r['language']}/{r['scenario']}] {r['risk']}: {r['message'][:100]}")
    false_high = [r for r in results if r["category"] != "high-risk" and r["risk"] == "HIGH"]
    print(f"\nfalse HIGH ({len(false_high)}):")
    for r in false_high[:25]:
        print(f"  [{r['language']}/{r['category']}/{r['scenario']}] {r['message'][:100]}")


if __name__ == "__main__":
    main()
