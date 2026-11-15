from __future__ import annotations

import json
import logging
import math
import re
import threading
from dataclasses import dataclass
from typing import Hashable

import bm25s
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.entities import KnowledgeChunk
from app.services.language import detect_language
from app.services.vector_store import FALLBACK_RETRIEVAL_LABEL, PRIMARY_RETRIEVAL_LABEL, ChromaKnowledgeStore


logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """统一表示一条向量或关键词检索结果。"""

    chunk_id: int | None
    source: str
    content: str
    score: float


@dataclass
class RetrievalCandidate:
    """聚合同一知识块在向量检索和 BM25 检索中的分数。"""

    result: SearchResult
    vector_score: float = 0.0
    bm25_score: float = 0.0


class KnowledgeService:
    """管理 RAG 知识入库、向量索引和混合检索的核心服务。"""

    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings
        self.vector_store = ChromaKnowledgeStore(settings)

    def count(self) -> int:
        """返回关系数据库中的知识切块总数。"""
        return self.db.query(KnowledgeChunk).count()

    def ensure_source(self, source: str, content: str) -> int:
        """仅当文档切块发生变化时重新入库，避免应用启动时反复建索引。"""
        chunks = chunk_text(content, self.settings.knowledge_chunk_size, self.settings.knowledge_chunk_overlap)
        # 按 source_index 恢复原文顺序，才能与新切块做精确比较。
        existing = [
            chunk.content
            for chunk in self.db.query(KnowledgeChunk)
            .filter(KnowledgeChunk.source == source)
            .order_by(KnowledgeChunk.source_index.asc())
            .all()
        ]
        if existing == chunks:
            return len(existing)
        return self.ingest(source, content)

    def status(self) -> dict:
        """汇总知识库数量、检索策略、Chroma 状态和关键配置。"""
        vector_chunks = None
        vector_error = getattr(self.vector_store, "error", "")
        # 向量库计数失败时状态接口仍可返回，错误以文本字段暴露给管理端。
        if self.vector_store.can_embed:
            try:
                vector_chunks = self.vector_store.count()
            except Exception as exc:
                vector_error = f"{type(exc).__name__}: {exc}"
        return {
            "retrievalOrder": [
                PRIMARY_RETRIEVAL_LABEL,
                f"{FALLBACK_RETRIEVAL_LABEL} when OPENAI_API_KEY/chromadb/vector call is unavailable",
            ],
            "primaryRetrieval": PRIMARY_RETRIEVAL_LABEL,
            "fallbackRetrieval": FALLBACK_RETRIEVAL_LABEL,
            "databaseChunks": self.count(),
            "vectorEnabled": self.settings.knowledge_vector_enabled,
            "vectorAvailable": self.vector_store.can_embed,
            "vectorRequired": self.settings.knowledge_vector_required,
            "embeddingModel": self.settings.openai_embedding_model,
            "vectorChunks": vector_chunks,
            "chromaPersistDir": self.settings.chroma_persist_dir,
            "chromaCollectionName": self.settings.chroma_collection_name,
            "chromaSnapshotDir": self.settings.chroma_snapshot_dir,
            "candidateK": self.settings.knowledge_candidate_k,
            "hybridVectorWeight": self.settings.knowledge_hybrid_vector_weight,
            "hybridBm25Weight": self.settings.knowledge_hybrid_bm25_weight,
            "rerankEnabled": self.settings.knowledge_rerank_enabled,
            "languageChunks": self.language_counts(),
            "vectorError": vector_error,
        }

    def rebuild_vector_index(self) -> int:
        """以关系数据库中的所有知识块为准，全量同步 Chroma 向量索引。"""
        if not self.vector_store.can_embed:
            raise RuntimeError(getattr(self.vector_store, "error", "") or "Chroma 向量库不可用")
        rows = self.db.query(KnowledgeChunk).order_by(KnowledgeChunk.source.asc(), KnowledgeChunk.source_index.asc()).all()
        self._sync_vector_chunks(rows)
        self.db.commit()
        return len(rows)

    def backup_vector_index(self) -> str:
        """为 Chroma 持久化目录创建一份快照并返回路径。"""
        if not self.vector_store.can_embed:
            raise RuntimeError(getattr(self.vector_store, "error", "") or "Chroma 向量库不可用")
        snapshot = self.vector_store.snapshot()
        if snapshot is None:
            raise RuntimeError("Chroma 持久化目录不存在，无法生成快照")
        return snapshot

    def ingest(self, source: str, content: str) -> int:
        """用一份新文档替换同名来源的旧切块，并按需更新向量索引。"""
        chunks = chunk_text(content, self.settings.knowledge_chunk_size, self.settings.knowledge_chunk_overlap)
        # 先清理同来源的 Chroma 和数据库记录，保证更新后不留旧版本。
        self._delete_vector_source(source)
        self.db.query(KnowledgeChunk).filter(KnowledgeChunk.source == source).delete()
        rows = []
        for index, chunk in enumerate(chunks):
            row = KnowledgeChunk(source=source, source_index=index, content=chunk)
            self.db.add(row) # 告诉 SQLAlchemy 准备新增
            rows.append(row)
        # flush 先获取数据库生成的 chunk.id，Chroma 需要该 ID 做两端关联。
        self.db.flush() # 执行 SQL，拿到主键，但事务还没最终确认
        self._index_vector_chunks(rows)
        self.db.commit() # 正式提交事务
        return len(chunks)

    def ingest_file(self, filename: str, data: bytes) -> int:
        """从上传文件提取文本：PDF 逐页解析，其他文件按 UTF-8 读取。"""
        lower = filename.lower()
        if lower.endswith(".pdf"):
            text = extract_pdf(data)
        else:
            text = data.decode("utf-8", errors="ignore")
        return self.ingest(filename, text)

    def remove_sources(self, sources: set[str]) -> int:
        """删除指定来源的全部切块和向量，返回删除的切块数。"""
        removed = 0
        for source in sorted(sources):
            count = self.db.query(KnowledgeChunk).filter(KnowledgeChunk.source == source).count()
            if not count:
                continue
            self._delete_vector_source(source)
            self.db.query(KnowledgeChunk).filter(KnowledgeChunk.source == source).delete()
            removed += count
        if removed:
            self.db.commit()
        return removed

    def language_counts(self) -> dict[str, int]:
        """按语言统计切块数量，供工作台展示。"""
        counts = {"zh": 0, "en": 0, "other": 0}
        for source, content in self.db.query(KnowledgeChunk.source, KnowledgeChunk.content).all():
            counts[chunk_language(source, content) or "other"] += 1
        return counts

    def retrieve(self, query: str, top_k: int | None = None, language: str | None = None) -> list[SearchResult]:
        """同时召回向量和 BM25 候选，融合重排后返回最相关的 top_k 条。

        传入 language 时优先返回同语言资料：异语言资料降权而不是过滤，
        这样某个话题只有一种语言的资料时仍能兜底，模型再按回复语言转述。
        """
        top_k = top_k or self.settings.knowledge_top_k
        # 先多召回一些候选，再重排压缩到 top_k，可减少单一检索方式的漏召回。
        candidate_k = self._candidate_k(top_k)
        chunks = self.db.query(KnowledgeChunk).all()
        # 主检索使用混合召回：向量负责语义相似，BM25 负责关键词精确匹配，最后本地确定性重排。
        vector_results = self._retrieve_vector(query, candidate_k)
        bm25_results = self._retrieve_bm25(query, candidate_k, chunks)
        ranked = self._fuse_and_rerank(query, vector_results, bm25_results, candidate_k)
        if language:
            ranked = prefer_language(ranked, language)
        if ranked:
            return self._expand_best(ranked[:top_k], top_k)
        return []

    def _retrieve_bm25(self, query: str, top_k: int, chunks: list[KnowledgeChunk] | None = None) -> list[SearchResult]:
        """根据查询词频、文档频率和文档长度计算 BM25 排名。"""
        chunks = chunks if chunks is not None else self.db.query(KnowledgeChunk).all()
        scores = bm25_scores(query, chunks)
        ranked = [
            SearchResult(chunk.id, chunk.source, chunk.content, scores.get(chunk.id, 0.0))
            for chunk in chunks
            if chunk.id is not None and scores.get(chunk.id, 0.0) > 0
        ]
        ranked.sort(key=lambda item: item.score, reverse=True)
        return ranked[:top_k]

    def _fuse_and_rerank(
        self,
        query: str,
        vector_results: list[SearchResult],
        bm25_results: list[SearchResult],
        top_k: int,
    ) -> list[SearchResult]:
        """对两路候选去重、归一化、加权融合，再进行本地重排。"""
        candidates: dict[Hashable, RetrievalCandidate] = {}
        # 两类检索分数的尺度不同，必须先分别归一化到 0～1 再融合。
        vector_scores = {result_key(item): item.score for item in vector_results if item.score > 0}
        bm25_scores_by_key = {result_key(item): item.score for item in bm25_results if item.score > 0}
        normalized_vector = normalize_scores(vector_scores)
        normalized_bm25 = normalize_scores(bm25_scores_by_key)

        # 以知识块 ID 为主键合并两路结果，同一块只保留一个候选。
        for item in [*vector_results, *bm25_results]:
            key = result_key(item)
            candidate = candidates.get(key)
            if candidate is None:
                candidate = RetrievalCandidate(result=item)
                candidates[key] = candidate
            candidate.vector_score = max(candidate.vector_score, normalized_vector.get(key, 0.0))
            candidate.bm25_score = max(candidate.bm25_score, normalized_bm25.get(key, 0.0))

        if not candidates:
            return []

        # 向量结果为空时自动将向量权重置零，使系统退化为纯 BM25 仍可工作。
        vector_weight = max(0.0, self.settings.knowledge_hybrid_vector_weight) if vector_results else 0.0
        bm25_weight = max(0.0, self.settings.knowledge_hybrid_bm25_weight)
        if vector_weight == 0.0 and bm25_weight == 0.0:
            bm25_weight = 1.0
        total_weight = vector_weight + bm25_weight

        fused = []
        for candidate in candidates.values():
            score = (
                candidate.vector_score * vector_weight
                + candidate.bm25_score * bm25_weight
            ) / total_weight
            fused.append(replace_score(candidate.result, score))

        fused.sort(key=lambda item: item.score, reverse=True)
        fused = fused[:self._candidate_k(top_k)]
        return self._rerank(query, fused, top_k)

    def _rerank(self, query: str, candidates: list[SearchResult], top_k: int) -> list[SearchResult]:
        """用词法相似度、查询词覆盖率和短语命中对候选做二次排序。"""
        if not self.settings.knowledge_rerank_enabled:
            return candidates[:top_k]
        reranked = [
            replace_score(item, rerank_score(query, item.content, item.score))
            for item in candidates
        ]
        reranked.sort(key=lambda item: item.score, reverse=True)
        return reranked[:top_k]

    def _candidate_k(self, top_k: int) -> int:
        # 候选数不得小于最终要返回的数量。
        return max(top_k, self.settings.knowledge_candidate_k)

    def _retrieve_vector(self, query: str, top_k: int) -> list[SearchResult]:
        """将查询转为 embedding，在 Chroma 中按余弦距离召回语义相似块。"""
        if not self.vector_store.can_embed:
            return []
        try:
            # 检索前先确保 Chroma 与关系数据库中的块数和 ID 一致。
            self._ensure_vector_index()
            query_embedding = self.vector_store.embed_texts([query])[0]
            hits = self.vector_store.query(query_embedding, top_k)
        except Exception as exc:
            self._handle_vector_error("retrieve", exc)
            return []
        results = []
        # 优先回源数据库取最新来源和内容，Chroma 中的文本只作为回退。
        for hit in hits:
            chunk = self.db.get(KnowledgeChunk, hit.chunk_id) if hit.chunk_id is not None else None
            results.append(
                SearchResult(
                    chunk.id if chunk is not None else hit.chunk_id,
                    chunk.source if chunk is not None else hit.source,
                    chunk.content if chunk is not None else hit.content,
                    hit.score,
                )
            )
        return results

    def _ensure_vector_index(self) -> None:
        """检查 Chroma 的数量、块 ID 和 embedding 缓存，不一致时自动全量同步。"""
        rows = self.db.query(KnowledgeChunk).order_by(KnowledgeChunk.source.asc(), KnowledgeChunk.source_index.asc()).all()
        if not rows:
            return
        if (
            self.vector_store.count() == len(rows)
            and all(row.embedding_json for row in rows)
            and self.vector_store.has_exact_chunk_ids(rows)
        ):
            return
        self._sync_vector_chunks(rows)
        self.db.commit()

    def _delete_vector_source(self, source: str) -> None:
        """在更新某个文档前，删除 Chroma 中属于该来源的旧向量。"""
        if not self.vector_store.can_embed:
            return
        try:
            self.vector_store.delete_source(source)
        except Exception as exc:
            self._handle_vector_error("delete_source", exc)

    def _index_vector_chunks(self, chunks: list[KnowledgeChunk]) -> None:
        """为知识块生成或复用向量，更新 ORM 对象的向量字段，并写入 Chroma。

        本方法只修改 `chunk.embedding_json`，数据库持久化由调用方 `ingest()`
        后续执行的 `self.db.commit()` 完成。
        """
        if not chunks or not self.vector_store.can_embed:
            return
        try:
            embeddings = self._embeddings_for_chunks(chunks)
            # embedding_json 避免后续重建 Chroma 时再次调用外部 embedding 接口。
            for chunk, embedding in zip(chunks, embeddings):
                chunk.embedding_json = json.dumps(embedding, separators=(",", ":"))
            self.vector_store.upsert_chunks(chunks, embeddings)
        except Exception as exc:
            self._handle_vector_error("index", exc)

    def _sync_vector_chunks(self, chunks: list[KnowledgeChunk]) -> None:
        """全量同步知识块与 Chroma，并清理 Chroma 中已不存在的旧 ID。"""
        if not chunks or not self.vector_store.can_embed:
            return
        try:
            embeddings = self._embeddings_for_chunks(chunks)
            for chunk, embedding in zip(chunks, embeddings):
                chunk.embedding_json = json.dumps(embedding, separators=(",", ":"))
            self.vector_store.sync_chunks(chunks, embeddings)
        except Exception as exc:
            self._handle_vector_error("sync", exc)

    def _embeddings_for_chunks(self, chunks: list[KnowledgeChunk]) -> list[list[float]]:
        """优先复用 embedding_json，只为缺失向量的知识块请求新 embedding。"""
        embeddings: list[list[float] | None] = []
        missing_indexes = []
        missing_texts = []
        for index, chunk in enumerate(chunks):
            embedding = parse_embedding(chunk.embedding_json)
            embeddings.append(embedding)
            if embedding is None:
                missing_indexes.append(index)
                missing_texts.append(chunk.content)
        # 批量提交缺失文本，减少 embedding API 请求次数。
        if missing_texts:
            new_embeddings = self.vector_store.embed_texts(missing_texts)
            for index, embedding in zip(missing_indexes, new_embeddings):
                embeddings[index] = embedding
        resolved = [embedding for embedding in embeddings if embedding is not None]
        if len(resolved) != len(chunks):
            raise ValueError("Embedding response count did not match knowledge chunks.")
        return resolved

    def _handle_vector_error(self, action: str, exc: Exception) -> None:
        """根据 knowledge_vector_required 决定向量错误是终止请求还是回退 BM25。"""
        if self.settings.knowledge_vector_required:
            raise exc
        logger.warning(
            "%s %s failed; falling back to %s: %s",
            PRIMARY_RETRIEVAL_LABEL,
            action,
            FALLBACK_RETRIEVAL_LABEL,
            exc,
        )

    def _expand_best(self, ranked: list[SearchResult], top_k: int) -> list[SearchResult]:
        """展开排名第一的知识块，再用其他候选补足 top_k。"""
        if not ranked:
            return []
        best = ranked[0]
        expanded = self._expand(best)
        results = [expanded]
        for item in ranked[1:]:
            if item.chunk_id != expanded.chunk_id and len(results) < top_k:
                results.append(item)
        return results

    def _expand(self, result: SearchResult) -> SearchResult:
        """合并最优块在同文档中的前一块和后一块，补全被切断的语义。"""
        if result.chunk_id is None:
            return result
        chunk = self.db.get(KnowledgeChunk, result.chunk_id)
        if chunk is None:
            return result
        neighbors = (
            self.db.query(KnowledgeChunk)
            .filter(KnowledgeChunk.source == chunk.source)
            .filter(KnowledgeChunk.source_index >= max(0, chunk.source_index - 1))
            .filter(KnowledgeChunk.source_index <= chunk.source_index + 1)
            .order_by(KnowledgeChunk.source_index.asc())
            .all()
        )
        return SearchResult(chunk.id, chunk.source, "\n\n".join(item.content for item in neighbors), result.score)


def chunk_text(content: str, size: int, overlap: int) -> list[str]:
    """先压缩连续空白，再按固定字符数和重叠长度切分文档。"""
    text = re.sub(r"\s+", " ", content or "").strip()
    if not text:
        return []
    chunks = []
    start = 0
    # 每次只前进 size-overlap，使相邻块保留上下文重叠。
    step = max(1, size - overlap)
    while start < len(text):
        chunks.append(text[start:start + size])
        start += step
    return chunks


def hybrid_score(query: str, content: str) -> float:
    """结合 token 余弦相似度和完整关键短语命中率的本地词法分数。"""
    return token_cosine(query, content) * 0.75 + keyword_score(query, content) * 0.25


# 全局只有一份知识库语料，索引按知识块 ID 集合签名判断新鲜度并复用，
# 避免像手写版本那样每次查询都重新分词、重新统计词频/文档频率。
_bm25_index_lock = threading.Lock()
_bm25_index_signature: tuple[int, ...] | None = None
_bm25_index_retriever: bm25s.BM25 | None = None
_bm25_index_chunk_ids: list[int] = []


# 异语言资料的分数系数。0.6 足以让同语言的相关资料排在前面，
# 但当同语言资料完全不相关时，高度相关的异语言资料仍能进入结果。
CROSS_LANGUAGE_PENALTY = 0.6


def chunk_language(source: str, content: str = "") -> str | None:
    """内置资料按来源前缀（zh/、en/）判断语言；上传资料没有前缀时按内容判断。"""
    prefix, separator, _ = source.partition("/")
    if separator and prefix in ("zh", "en"):
        return prefix
    return detect_language(content)


def prefer_language(results: list[SearchResult], language: str) -> list[SearchResult]:
    """对异语言结果降权后重新排序；语言未知的结果不降权。"""
    adjusted = []
    for item in results:
        item_language = chunk_language(item.source, item.content)
        factor = CROSS_LANGUAGE_PENALTY if item_language and item_language != language else 1.0
        adjusted.append(replace_score(item, item.score * factor) if factor != 1.0 else item)
    adjusted.sort(key=lambda item: item.score, reverse=True)
    return adjusted


def bm25_scores(query: str, chunks: list[KnowledgeChunk]) -> dict[int, float]:
    """为所有知识块计算 BM25 分数，返回 chunk_id 到分数的映射。"""
    query_tokens = tokenize(query)
    if not query_tokens or not chunks:
        return {}
    retriever, chunk_ids = _get_bm25_index(chunks)
    if retriever is None:
        return {}
    # k 取语料全量，保证下游（如 _retrieve_bm25）能拿到任意 chunk 的分数再自行截断 top_k。
    results, scores = retriever.retrieve(
        [query_tokens], k=len(chunk_ids), show_progress=False, sorted=False
    )
    return {
        chunk_ids[doc_index]: float(score)
        for doc_index, score in zip(results[0], scores[0])
        if score > 0
    }


def _get_bm25_index(chunks: list[KnowledgeChunk]) -> tuple[bm25s.BM25 | None, list[int]]:
    """按知识块 ID 集合签名判断 BM25S 索引缓存是否新鲜，不新鲜才重建。"""
    global _bm25_index_signature, _bm25_index_retriever, _bm25_index_chunk_ids
    ordered = sorted((chunk for chunk in chunks if chunk.id is not None), key=lambda chunk: chunk.id)
    signature = tuple(chunk.id for chunk in ordered)
    if not signature:
        return None, []
    with _bm25_index_lock:
        if signature != _bm25_index_signature:
            # method="lucene" 是 bm25s 内置变体里 IDF 非负
            retriever = bm25s.BM25(method="lucene", k1=1.5, b=0.75)
            retriever.index([tokenize(chunk.content) for chunk in ordered], show_progress=False)
            _bm25_index_retriever = retriever
            _bm25_index_chunk_ids = [chunk.id for chunk in ordered]
            _bm25_index_signature = signature
        return _bm25_index_retriever, _bm25_index_chunk_ids


def rerank_score(query: str, content: str, base_score: float) -> float:
    """将原始融合分数与本地词法特征组合成最终重排分数。"""
    lexical = hybrid_score(query, content)
    coverage = query_token_coverage(query, content)
    phrase = phrase_score(query, content)
    return base_score * 0.55 + lexical * 0.25 + coverage * 0.15 + phrase * 0.05


def query_token_coverage(query: str, content: str) -> float:
    """计算查询中有多少不同 token 也出现在候选内容中。"""
    query_tokens = set(tokenize(query))
    if not query_tokens:
        return 0.0
    content_tokens = set(tokenize(content))
    return len(query_tokens & content_tokens) / len(query_tokens)


def phrase_score(query: str, content: str) -> float:
    """优先奖励完整查询短语命中，未命中时退回关键词分数。"""
    normalized_query = compact_text(query)
    if not normalized_query:
        return 0.0
    normalized_content = compact_text(content)
    if normalized_query in normalized_content:
        return 1.0
    return keyword_score(query, content)


def compact_text(text: str) -> str:
    """统一转小写并去除空白，用于忽略排版差异的短语匹配。"""
    return re.sub(r"\s+", "", text.lower())


def normalize_scores(scores: dict[Hashable, float]) -> dict[Hashable, float]:
    """使用 min-max 归一化将正分缩放到 0～1，便于融合不同检索分数。"""
    positives = [score for score in scores.values() if score > 0]
    if not positives:
        return {key: 0.0 for key in scores}
    lowest = min(positives)
    highest = max(positives)
    if math.isclose(lowest, highest):
        return {key: 1.0 if score > 0 else 0.0 for key, score in scores.items()}
    return {
        key: (score - lowest) / (highest - lowest) if score > 0 else 0.0
        for key, score in scores.items()
    }


def result_key(result: SearchResult) -> Hashable:
    """生成检索结果去重键：优先用块 ID，无 ID 时用来源和内容。"""
    return result.chunk_id if result.chunk_id is not None else (result.source, result.content)


def replace_score(result: SearchResult, score: float) -> SearchResult:
    """保留检索结果内容并返回一个替换分数后的新对象。"""
    return SearchResult(result.chunk_id, result.source, result.content, score)


def parse_embedding(raw: str | None) -> list[float] | None:
    """安全解析数据库中的 embedding JSON，格式不合法时返回 None 以触发重算。"""
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, list) or not data:
        return None
    if not all(isinstance(item, (int, float)) for item in data):
        return None
    return [float(item) for item in data]


ENGLISH_STOPWORDS = frozenset("""
a an and are as at be been but by can could did do does doing for from had has have having he her him his how i if in
into is it its just me more most my no not of on or our out so some such than that the their them then there these
they this to too up very was we were what when where which who why will with would you your yours i'm i've i'd don't
can't won't it's that's what's
""".split())


# 轻量英文词干化：去掉常见词尾，让 procrastinating / procrastination、assignments / assignment
# 归到同一个词根。比 Porter 简单得多，但足够应对心理支持语料里的常见变形。
_SUFFIXES = ("ings", "ions", "ing", "ion", "ies", "ied", "ed", "s")


def stem(word: str) -> str:
    if len(word) <= 4 or word.isdigit():
        return word
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            if suffix == "s" and word.endswith("ss"):
                return word
            root = word[: -len(suffix)]
            return root + "y" if suffix in ("ies", "ied") else root
    return word


def tokenize(text: str) -> list[str]:
    """为 BM25 和词法评分生成英文单词、数字、中文单字及中文二元词。"""
    words = re.findall(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]", text.lower())
    # 英文去掉 the / and / I 这类停用词和单字母，否则它们会稀释 BM25 分数。
    words = [word for word in words if not (word.isascii() and (len(word) < 2 or word in ENGLISH_STOPWORDS))]
    words = [stem(word) if word.isascii() else word for word in words]
    grams = words[:]
    compact = "".join(ch for ch in text.lower() if "\u4e00" <= ch <= "\u9fff")
    # 中文没有天然空格，补充相邻两字组合可提高“考试”“焦虑”等词的匹配能力。
    grams.extend(compact[i:i + 2] for i in range(max(0, len(compact) - 1)))
    return [item for item in grams if item.strip()]


def token_cosine(left: str, right: str) -> float:
    """将 token 频次视为向量，计算两段文本的余弦相似度。"""
    left_counts = counts(tokenize(left))
    right_counts = counts(tokenize(right))
    if not left_counts or not right_counts:
        return 0.0
    dot = sum(value * right_counts.get(key, 0) for key, value in left_counts.items())
    left_norm = math.sqrt(sum(value * value for value in left_counts.values()))
    right_norm = math.sqrt(sum(value * value for value in right_counts.values()))
    return 0.0 if left_norm == 0 or right_norm == 0 else dot / (left_norm * right_norm)


def keyword_score(query: str, content: str) -> float:
    """计算查询中长度至少为 2 的短语在内容中的命中比例。"""
    terms = [term for term in re.split(r"[\s，。！？、；：,.!?;:]+", query.lower()) if len(term) >= 2]
    if not terms:
        return 0.0
    lower = content.lower()
    matched = sum(1 for term in terms if term in lower)
    return min(1.0, matched / len(terms))


def counts(values: list[str]) -> dict[str, int]:
    """将 token 列表统计为 token-to-frequency 词频字典。"""
    result: dict[str, int] = {}
    for value in values:
        result[value] = result.get(value, 0) + 1
    return result


def extract_pdf(data: bytes) -> str:
    """从 PDF 字节中逐页提取文本并合并为一份知识文档。"""
    from io import BytesIO

    reader = PdfReader(BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


# 只给工作人员看的内部文档：风险分级和预警流程。它们服务于风险判断，不应出现在给学生的
# 回复提示词里（既占 token，又会提高模型复述内部风险标签的可能）。
INTERNAL_SOURCES = frozenset({"risk-policy.md"})
# 一条回复提示词里参考资料的上限（估算 token），以及最多几段。
REFERENCE_TOKEN_BUDGET = 650
REFERENCE_MAX_PASSAGES = 3
_SENTENCE_END = re.compile(r"[。！？.!?](?=\s|$)|[。！？]")


def estimate_tokens(text: str) -> int:
    """粗略估算 token 数：中日韩字符约 0.7 个 token，其他字符约 0.27 个。"""
    cjk = sum(1 for ch in text if "\u3400" <= ch <= "\u9fff")
    return int(cjk * 0.7 + (len(text) - cjk) * 0.27) + 1


def is_internal_source(source: str) -> bool:
    return source.rsplit("/", 1)[-1] in INTERNAL_SOURCES


def format_reference_passages(
    results: list["SearchResult"],
    budget_tokens: int = REFERENCE_TOKEN_BUDGET,
    max_passages: int = REFERENCE_MAX_PASSAGES,
) -> str:
    """把检索结果整理成回复提示词里的参考资料：跳过内部文档，按预算截断到完整句子。"""
    lines: list[str] = []
    remaining = budget_tokens
    for item in results:
        if len(lines) >= max_passages or remaining <= 40:
            break
        if is_internal_source(item.source):
            continue
        text = " ".join(item.content.split())
        cost = estimate_tokens(text)
        if cost > remaining:
            text = _clip_to_sentence(text, int(len(text) * remaining / cost))
            cost = estimate_tokens(text)
        if not text:
            continue
        lines.append(f"- [{item.source}] {text}")
        remaining -= cost
    return "\n".join(lines)


def _clip_to_sentence(text: str, limit: int) -> str:
    """截到 limit 个字符以内，尽量停在句末；找不到合适的句末就直接截断。"""
    if len(text) <= limit:
        return text
    head = text[:limit]
    ends = [m.end() for m in _SENTENCE_END.finditer(head)]
    if ends and ends[-1] >= limit // 2:
        return head[: ends[-1]].strip()
    return head.rstrip() + "…"
