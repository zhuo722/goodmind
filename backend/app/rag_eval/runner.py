"""GoodMind RAG 离线检索评测运行器。

该模块不评估大模型最终回复，只检查每个问题的 Top-K 检索结果是否
命中期望来源或关键词，并汇总 Recall、Precision、MRR 和 NDCG 等指标。
"""

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.bootstrap import create_schema, seed_data
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.knowledge import KnowledgeService
from app.services.language import detect_language

# 报告时间戳统一用东八区（北京时间），避免和本地时钟对不上。
CST = timezone(timedelta(hours=8))


def evaluate() -> dict:
    """初始化知识库，执行整份评测集，汇总指标并写入 JSON 报告。"""
    settings = get_settings()
    # 评测会复用真实 KnowledgeService，因此先建表并加载内置 Markdown 知识。
    create_schema()
    db = SessionLocal()
    try:
        seed_data(db)
        service = KnowledgeService(db, settings)
        # 评测集中每个 case 包含问题、期望文档来源和/或期望关键词。
        dataset_path = Path(settings.rag_eval_dataset)
        cases = json.loads(dataset_path.read_text(encoding="utf-8"))
        # 每题都使用与生产检索相同的 top_k 配置。
        results = [evaluate_case(service, case, settings.knowledge_top_k) for case in cases]
        # max(1, ...) 避免空评测集在计算平均值时除零。
        # 整体指标均为逐题指标的宏平均，每个问题权重相同；另按语言分别统计。
        report = {
            "createdAt": datetime.now(CST).isoformat(),
            "dataset": settings.rag_eval_dataset,
            "topK": settings.knowledge_top_k,
            **aggregate(results),
            "byLanguage": {
                language: aggregate([item for item in results if item["language"] == language])
                for language in sorted({item["language"] for item in results})
            },
            "results": results,
        }
        # ensure_ascii=False 保留中文可读性，indent=2 便于人工审查单题明细。
        output = Path(settings.rag_eval_output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report
    finally:
        db.close()


def aggregate(results: list[dict]) -> dict:
    """把逐题结果汇总成宏平均指标。"""
    total = max(1, len(results))
    hits = [item for item in results if item["hit"]]
    return {
        "totalCases": len(results),
        "recallAtK": sum(item["recallAtK"] for item in results) / total,
        "precisionAtK": sum(item["precisionAtK"] for item in results) / total,
        "mrr": sum(item["reciprocalRank"] for item in results) / total,
        "ndcgAtK": sum(item["ndcgAtK"] for item in results) / total,
        "hitRate": len(hits) / total,
        # 只在已命中的问题中统计首个相关结果的平均名次。
        "averageFirstRelevantRank": sum(item["firstRelevantRank"] for item in hits) / max(1, len(hits)),
    }


def evaluate_case(service: KnowledgeService, case: dict, top_k: int) -> dict:
    """执行单个问题的 Top-K 检索，标注相关结果并计算单题指标。"""
    # 与线上一致：按提问语言检索（同语言资料优先）。
    language = case.get("language") or detect_language(case["question"]) or "en"
    retrieved = service.retrieve(case["question"], top_k, language=language)
    # 全部转小写，使来源和英文关键词匹配不受大小写影响。
    expected_sources = {source.lower() for source in case.get("expectedSources", [])}
    expected_terms = [term.lower() for term in case.get("expectedTerms", [])]
    items = []
    first_rank = 0
    relevant_count = 0
    # start=1 使 rank 符合人类阅读习惯：第一条的排名是 1 而不是 0。
    for index, item in enumerate(retrieved, start=1):
        relevant = is_relevant(item.source, item.content, expected_sources, expected_terms)
        if relevant:
            relevant_count += 1
            # 只记录第一个相关结果的名次，供 Hit、MRR 和平均首命中名次使用。
            if first_rank == 0:
                first_rank = index
        items.append({
            "rank": index,
            "chunkId": item.chunk_id,
            "source": item.source,
            "score": item.score,
            "relevant": relevant,
            # 报告只保留压缩空白后的前 160 个字符，避免明细过大。
            "preview": " ".join(item.content.split())[:160],
        })
    hit = first_rank > 0
    return {
        "id": case["id"],
        "language": language,
        "question": case["question"],
        "expectedSources": case.get("expectedSources", []),
        "expectedTerms": case.get("expectedTerms", []),
        "retrieved": items,
        "hit": hit,
        "firstRelevantRank": first_rank,
        # 本项目的 Recall@K 按单题二值命中计算：Top-K 有任一相关结果即为 1。
        "recallAtK": 1.0 if hit else 0.0,
        # Precision@K 表示相关结果数占配置 top_k 的比例。
        "precisionAtK": relevant_count / top_k if top_k > 0 else 0.0,
        # Reciprocal Rank 为首个相关结果名次的倒数：第 1 名得 1，第 2 名得 0.5。
        "reciprocalRank": 1.0 / first_rank if hit else 0.0,
        "ndcgAtK": ndcg(items),
    }


def is_relevant(source: str, content: str, expected_sources: set[str], expected_terms: list[str]) -> bool:
    """当文档来源符合期望，或内容包含任一有效期望词时，标记为相关。"""
    if source.lower() in expected_sources:
        return True
    lower = content.lower()
    # 忽略单字期望词，减少中文常见字导致的假阳性命中。
    return any(len(term) >= 2 and term in lower for term in expected_terms)


def ndcg(items: list[dict]) -> float:
    """计算二值相关性的 NDCG，相关结果排名越靠前，分数越接近 1。"""
    dcg = 0.0
    relevant = 0
    for index, item in enumerate(items):
        if item["relevant"]:
            relevant += 1
            # index 从 0 开始，+2 既避免 log(1)=0，也让后排相关结果逐步折损。
            dcg += 1.0 / math.log(index + 2.0)
    if relevant == 0:
        return 0.0
    # IDCG 假设已检索到的所有相关结果都排在最前，作为理想排序上限。
    ideal = sum(1.0 / math.log(index + 2.0) for index in range(relevant))
    return dcg / ideal


if __name__ == "__main__":
    # 直接以 Python 模块运行时执行评测，并在终端输出主要汇总指标。
    report = evaluate()
    print("RAG evaluation completed.")
    for key in ["totalCases", "topK", "recallAtK", "precisionAtK", "mrr", "ndcgAtK", "hitRate", "averageFirstRelevantRank"]:
        print(f"{key}={report[key]}")
    for language, metrics in report["byLanguage"].items():
        print(f"[{language}] cases={metrics['totalCases']} hitRate={metrics['hitRate']:.3f} mrr={metrics['mrr']:.3f} ndcg={metrics['ndcgAtK']:.3f}")
