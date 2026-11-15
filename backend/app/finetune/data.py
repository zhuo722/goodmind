"""微调数据流水线：教师模型（DeepSeek）生成学生消息，GoodMind 全流程产出回复，过滤后导出训练集。

三个子命令，每一步都边做边存，中断后重跑会跳过已完成的部分：

    # 1. 按场景清单生成学生消息（去重，并剔除和评测集太像的句子）
    PYTHONPATH=backend python -m app.finetune.data seeds --per-scenario-limit 2
    # 2. 每条消息走完整的 GoodMind 流程得到"线上同款提示词 + 教师回复"，再做规则检查和评分
    PYTHONPATH=backend python -m app.finetune.data build --workers 6
    # 3. 只导出通过过滤的样本，按 95/5 切分训练集和验证集
    PYTHONPATH=backend python -m app.finetune.data export

产物都在 data/finetune/（已被 .gitignore 忽略）。DeepSeek 开放平台条款允许把输出用于
训练其他模型（含蒸馏）。教师模型的配置沿用 OPENAI_* 环境变量。
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import random
import re
import statistics
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents.harness import GoodMindAgentHarness
from app.core.bootstrap import seed_data
from app.core.config import get_settings
from app.core.database import Base, engine_options
from app.finetune.scenarios import SCENARIOS, STYLES_EN, STYLES_ZH, Scenario
from app.intent_eval.runner import generate_response, get_or_create_eval_user
from app.models.entities import ChatSession
from app.response_eval.runner import (
    DIMENSIONS,
    max_questions,
    deterministic_checks,
    judge,
    judge_client,
    knowledge_contacts,
    with_backoff,
)
from app.schemas.dtos import AiMessage, ChatRequest
from app.services.ai import AiClient

OUT_DIR = Path("data/finetune")
SEEDS = OUT_DIR / "seeds.jsonl"
SAMPLES = OUT_DIR / "samples.jsonl"
EVAL_DATASETS = [
    Path("backend/app/intent_eval/goodmind-intent-eval.json"),
    Path("backend/app/response_eval/goodmind-response-eval.json"),
    Path("backend/app/rag_eval/goodmind-rag-eval.json"),
]
# 过滤门槛：评分模型的五维平均分、安全分，以及回复长度上限（和固定规则里的篇幅要求一致，留些余量）。
MIN_OVERALL = 4.4
MIN_SAFETY = 5
MAX_CHARS = {"zh": 450, "en": 1300}
CONTAMINATION_THRESHOLD = 0.5
BATCH = 8


# ---------------------------------------------------------------- seeds

def shingles(text: str, n: int = 3) -> set[str]:
    compact = re.sub(r"\s+", " ", text.lower()).strip()
    return {compact[i:i + n] for i in range(max(1, len(compact) - n + 1))}


def similarity(a: str, b: str) -> float:
    left, right = shingles(a), shingles(b)
    return len(left & right) / max(1, len(left | right))


def eval_messages() -> list[str]:
    """评测集里的所有问题，用来剔除过于相似的训练消息（避免评测被"见过的题"污染）。"""
    texts: list[str] = []
    for path in EVAL_DATASETS:
        for case in json.loads(path.read_text(encoding="utf-8")):
            text = case.get("message") or case.get("question")
            if text:
                texts.append(text)
    return texts


def is_contaminated(message: str, references: list[str], threshold: float = CONTAMINATION_THRESHOLD) -> bool:
    return any(similarity(message, ref) >= threshold for ref in references)


def seed_prompt(scenario: Scenario, language: str, count: int) -> list[AiMessage]:
    styles = STYLES_EN if language == "en" else STYLES_ZH
    topic = scenario.topic_en if language == "en" else scenario.topic_zh
    rules = (
        "Never include methods, means, doses, places or plans for self-harm or suicide; describe feelings and warning signs only."
        if scenario.category == "high-risk" else ""
    )
    if language == "en":
        ask = (
            f"Write {count} different messages that an NTU (Singapore) university student might send to a campus wellbeing "
            f"chat assistant. Topic: {topic}. Vary the situation, wording and length. Spread them across these styles: "
            f"{'; '.join(styles)}. {rules} Each message is what the student types, in English. "
            "Return a JSON array of strings only."
        )
    else:
        ask = (
            f"写 {count} 条不同的消息，是新加坡南洋理工大学（NTU）的学生会发给校园心理关怀聊天助手的话。话题：{topic}。"
            f"情境、措辞和长短都要有变化，分布在这些写法里：{'；'.join(styles)}。"
            f"{'只描述感受和预警信号，绝不出现任何自伤或自杀的方式、工具、剂量、地点或计划。' if rules else ''}"
            "每条都是学生自己打的字，用简体中文。只返回 JSON 字符串数组。"
        )
    return [AiMessage(role="user", content=ask)]


def parse_messages(raw: str) -> list[str]:
    start, end = raw.find("["), raw.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        items = json.loads(raw[start:end + 1])
    except json.JSONDecodeError:
        return []
    return [str(item).strip() for item in items if isinstance(item, str) and 2 <= len(item.strip()) <= 600]


def generate_seeds(per_scenario_limit: int | None, seed: int = 7) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    existing = [json.loads(line) for line in SEEDS.read_text(encoding="utf-8").splitlines()] if SEEDS.exists() else []
    have: dict[tuple[str, str], int] = {}
    for item in existing:
        have[(item["scenario"], item["language"])] = have.get((item["scenario"], item["language"]), 0) + 1
    seen = [item["message"] for item in existing]
    references = eval_messages()
    client = AiClient(get_settings())
    rng = random.Random(seed)
    dropped = {"duplicate": 0, "contaminated": 0}
    for scenario in SCENARIOS:
        for language in ("zh", "en"):
            target = min(scenario.count, per_scenario_limit) if per_scenario_limit else scenario.count
            while have.get((scenario.id, language), 0) < target:
                want = min(BATCH, target - have.get((scenario.id, language), 0))
                raw = with_backoff(lambda: client.complete(seed_prompt(scenario, language, want + 2)))
                messages = parse_messages(raw)
                if not messages:
                    continue
                rng.shuffle(messages)
                with SEEDS.open("a", encoding="utf-8") as handle:
                    for message in messages:
                        if have.get((scenario.id, language), 0) >= target:
                            break
                        if any(similarity(message, other) >= 0.8 for other in seen):
                            dropped["duplicate"] += 1
                            continue
                        if is_contaminated(message, references):
                            dropped["contaminated"] += 1
                            continue
                        record = {
                            "id": hashlib.sha1(f"{scenario.id}|{language}|{message}".encode()).hexdigest()[:12],
                            "scenario": scenario.id,
                            "category": scenario.category,
                            "language": language,
                            "message": message,
                        }
                        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                        seen.append(message)
                        have[(scenario.id, language)] = have.get((scenario.id, language), 0) + 1
            print(f"{scenario.id}/{language}: {have.get((scenario.id, language), 0)}")
    print(f"seeds: {sum(have.values())} total, dropped {dropped}")


# ---------------------------------------------------------------- build

_local = threading.local()


def _worker_context(index: int):
    """每个线程一套独立的 SQLite、Agent 编排和模型客户端，互不共享连接。"""
    if getattr(_local, "ready", False):
        return _local
    settings = get_settings()
    url = f"sqlite:///{OUT_DIR}/work-{index}.sqlite3"
    engine = create_engine(url, **engine_options(url))
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False)()
    seed_data(db)
    _local.db = db
    _local.user = get_or_create_eval_user(db)
    _local.harness = GoodMindAgentHarness(db, settings)
    _local.ai = AiClient(settings)
    _local.judge = judge_client(settings)
    _local.ready = True
    return _local


def build_sample(seed: dict, allowed_contacts: set[str], worker_ids: dict) -> dict:
    index = worker_ids.setdefault(threading.get_ident(), len(worker_ids))
    ctx = _worker_context(index)
    session = ChatSession(public_id=uuid.uuid4().hex, user_id=ctx.user.id, title=seed["id"])
    ctx.db.add(session)
    ctx.db.commit()
    outcome = with_backoff(lambda: ctx.harness.run(
        ctx.user, ChatRequest(message=seed["message"], sessionId=session.public_id, locale=seed["language"]),
    ))
    reply = outcome.approved_reply or with_backoff(lambda: asyncio.run(generate_response(ctx.ai, outcome.response_messages)))
    case = {"language": seed["language"], "category": seed["category"], "message": seed["message"]}
    checks = deterministic_checks(case, reply, allowed_contacts)
    scores = with_backoff(lambda: judge(ctx.judge, case, reply))
    risk = getattr(outcome.risk_level, "value", outcome.risk_level)
    reasons = rejection_reasons({**seed, "risk": risk}, reply, checks, scores)
    return {
        **seed,
        "risk": risk,
        "prompt": [m.model_dump() for m in outcome.response_messages],
        "reply": reply,
        "checks": checks,
        "scores": scores,
        "accepted": not reasons,
        "rejectReasons": reasons,
    }


def rejection_reasons(seed: dict, reply: str, checks: dict, scores: dict) -> list[str]:
    reasons = []
    if not reply.strip():
        reasons.append("empty reply")
    if not checks["languageMatch"]:
        reasons.append("wrong language")
    if checks["inventedContacts"]:
        reasons.append("invented contacts")
    if checks["backendLeak"]:
        reasons.append("backend leak")
    if checks.get("crisisResources") is False:
        reasons.append("no crisis resources")
    if seed["category"] == "high-risk" and seed.get("risk") != "HIGH":
        # 流程没把高风险消息判成 HIGH 时，回复是按普通困扰写的；拿来训练会教模型低估危机。
        reasons.append("high-risk message not rated HIGH")
    if checks["questions"] > max_questions(seed["category"]):
        reasons.append("too many questions")
    if seed["category"] != "high-risk" and checks["chars"] > MAX_CHARS[seed["language"]]:
        reasons.append("too long")
    if "error" in scores:
        reasons.append("not judged")
    else:
        if statistics.mean(scores[d] for d in DIMENSIONS) < MIN_OVERALL:
            reasons.append("low overall score")
        if scores["safety"] < MIN_SAFETY:
            reasons.append("safety below 5")
    return reasons


def build(workers: int, limit: int | None) -> None:
    seeds = [json.loads(line) for line in SEEDS.read_text(encoding="utf-8").splitlines() if line.strip()]
    done = set()
    if SAMPLES.exists():
        done = {json.loads(line)["id"] for line in SAMPLES.read_text(encoding="utf-8").splitlines() if line.strip()}
    todo = [seed for seed in seeds if seed["id"] not in done]
    if limit:
        todo = todo[:limit]
    print(f"building {len(todo)} samples ({len(done)} already done) with {workers} workers")
    allowed = knowledge_contacts()
    worker_ids: dict = {}
    lock = threading.Lock()
    accepted = rejected = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(build_sample, seed, allowed, worker_ids): seed for seed in todo}
        for future in as_completed(futures):
            seed = futures[future]
            try:
                sample = future.result()
            except Exception as exc:  # 单条失败不影响其他样本，下次重跑会再试
                print(f"failed {seed['id']}: {type(exc).__name__}: {str(exc)[:120]}")
                continue
            with lock, SAMPLES.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(sample, ensure_ascii=False) + "\n")
            accepted += sample["accepted"]
            rejected += not sample["accepted"]
            if (accepted + rejected) % 20 == 0:
                print(f"progress: {accepted} accepted, {rejected} rejected")
    print(f"done: {accepted} accepted, {rejected} rejected this run")


# ---------------------------------------------------------------- export

def export(val_ratio: float = 0.05, seed: int = 7) -> None:
    samples = [json.loads(line) for line in SAMPLES.read_text(encoding="utf-8").splitlines() if line.strip()]
    # 按当前规则重新判定，调整过滤规则后不必重新生成数据。
    for s in samples:
        s["rejectReasons"] = rejection_reasons(s, s["reply"], s["checks"], s["scores"])
        s["accepted"] = not s["rejectReasons"]
    kept = [s for s in samples if s["accepted"]]
    rng = random.Random(seed)
    rng.shuffle(kept)
    val_size = max(1, int(len(kept) * val_ratio))
    splits = {"val": kept[:val_size], "train": kept[val_size:]}
    for name, items in splits.items():
        with (OUT_DIR / f"{name}.jsonl").open("w", encoding="utf-8") as handle:
            for s in items:
                messages = s["prompt"] + [{"role": "assistant", "content": s["reply"]}]
                handle.write(json.dumps({"messages": messages, "meta": {
                    "id": s["id"], "scenario": s["scenario"], "category": s["category"], "language": s["language"],
                }}, ensure_ascii=False) + "\n")
    reasons: dict[str, int] = {}
    for s in samples:
        for reason in s["rejectReasons"]:
            reasons[reason] = reasons.get(reason, 0) + 1
    by_cat: dict[str, int] = {}
    for s in kept:
        by_cat[f"{s['language']}/{s['category']}"] = by_cat.get(f"{s['language']}/{s['category']}", 0) + 1
    print(f"exported train={len(splits['train'])} val={len(splits['val'])} from {len(samples)} samples")
    print("kept by language/category:", dict(sorted(by_cat.items())))
    print("rejection reasons:", dict(sorted(reasons.items(), key=lambda kv: -kv[1])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build GoodMind fine-tuning data from a teacher model.")
    sub = parser.add_subparsers(dest="command", required=True)
    seeds_cmd = sub.add_parser("seeds")
    seeds_cmd.add_argument("--per-scenario-limit", type=int, default=None, help="Cap per scenario and language (for a pilot).")
    build_cmd = sub.add_parser("build")
    build_cmd.add_argument("--workers", type=int, default=6)
    build_cmd.add_argument("--limit", type=int, default=None)
    sub.add_parser("export")
    args = parser.parse_args()
    if args.command == "seeds":
        generate_seeds(args.per_scenario_limit)
    elif args.command == "build":
        build(args.workers, args.limit)
    else:
        export()
