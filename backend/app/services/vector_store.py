from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx

from app.core.config import Settings
from app.models.entities import KnowledgeChunk


# 管理端状态接口使用的检索方案说明。
PRIMARY_RETRIEVAL_LABEL = "Chroma vector + BM25 hybrid + local reranker"
FALLBACK_RETRIEVAL_LABEL = "local BM25 + hybrid_score reranker"


class VectorStoreUnavailable(RuntimeError):
    """向量功能被强制要求，但配置、依赖或 Embedding 服务不可用。"""

    pass


@dataclass
class VectorSearchHit:
    """将 Chroma 的查询结果转换为业务层易于使用的结构。"""

    chunk_id: int | None
    source: str
    source_index: int
    content: str
    score: float


class ChromaKnowledgeStore:
    """将 OpenAI Embedding 生成的知识向量存入 Chroma，并提供语义相似度查询。"""

    def __init__(self, settings: Settings):
        self.settings = settings
        # can_embed 表示“Embedding API + Chroma”这条完整向量链路是否可用。
        self.can_embed = False
        self.error = ""
        # 配置明确关闭向量检索时，上层会直接使用 BM25 回退方案。
        if not settings.knowledge_vector_enabled:
            self.error = "Chroma 向量库未启用"
            return
        # 当前 Embedding 通过 OpenAI 兼容接口生成，因此必须配置 API Key。
        if not settings.resolved_embedding_api_key:
            if settings.knowledge_vector_required:
                raise VectorStoreUnavailable("缺少 EMBEDDING_API_KEY（或 OPENAI_API_KEY），无法启用 Chroma + text-embedding-3-small 主检索方案")
            self.error = f"缺少 EMBEDDING_API_KEY（或 OPENAI_API_KEY），Chroma + text-embedding-3-small 不可用，已回退到{FALLBACK_RETRIEVAL_LABEL}"
            return
        # chromadb 为可选依赖：非强制模式下缺失时只记录原因，不阻止应用启动。
        try:
            import chromadb
        except ImportError as exc:
            if settings.knowledge_vector_required:
                raise VectorStoreUnavailable("缺少 chromadb 依赖，无法启用 Chroma + text-embedding-3-small 主检索方案") from exc
            self.error = f"缺少 chromadb 依赖，Chroma + text-embedding-3-small 不可用，已回退到{FALLBACK_RETRIEVAL_LABEL}"
            return

        # PersistentClient 将 Chroma 索引保存到磁盘，重启应用后仍可复用。
        persist_dir = self._resolve_path(settings.chroma_persist_dir)
        persist_dir.mkdir(parents=True, exist_ok=True)
        self.persist_dir = persist_dir
        self.client = chromadb.PersistentClient(path=str(persist_dir))
        self.collection = self.client.get_or_create_collection(
            name=settings.chroma_collection_name,
            # 本项目自行调用 Embedding API 并传入向量，不让 Chroma 内部生成。
            embedding_function=None,
            # HNSW 索引使用余弦距离衡量文本语义相似度。
            metadata={"hnsw:space": "cosine", "embedding_model": settings.openai_embedding_model},
        )
        self.can_embed = settings.knowledge_vector_enabled

    def upsert_chunks(self, chunks: list[KnowledgeChunk], embeddings: list[list[float]]) -> int:
        """将知识块、元数据和对应向量新增或更新到 Chroma。"""
        # 只索引已获得数据库主键且内容非空的知识块。
        rows = [chunk for chunk in chunks if chunk.id is not None and chunk.content.strip()]
        if not rows:
            return 0
        # Chroma ID 由关系数据库 chunk.id 生成，便于检索后回源最新记录。
        ids = [self._id(chunk.id) for chunk in rows]
        documents = [chunk.content for chunk in rows]
        metadatas = [
            {"db_id": int(chunk.id), "source": chunk.source, "source_index": int(chunk.source_index)}
            for chunk in rows
        ]
        # upsert 表示 ID 不存在时插入，已存在时更新。
        self.collection.upsert(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
        # 每次索引更新后创建快照，便于数据损坏或误操作时恢复。
        self.snapshot()
        return len(rows)

    def sync_chunks(self, chunks: list[KnowledgeChunk], embeddings: list[list[float]]) -> int:
        """以数据库知识块为准全量同步 Chroma，先删旧 ID 再 upsert 现有块。"""
        valid_ids = {self._id(int(chunk.id)) for chunk in chunks if chunk.id is not None}
        current_ids = set(self.collection.get().get("ids", []))
        # 差集表示 Chroma 中仍存在、但关系数据库已删除的过期块。
        stale_ids = sorted(current_ids - valid_ids)
        if stale_ids:
            self.collection.delete(ids=stale_ids)
        return self.upsert_chunks(chunks, embeddings)

    def has_exact_chunk_ids(self, chunks: list[KnowledgeChunk]) -> bool:
        """检查 Chroma 与数据库的知识块 ID 集合是否完全一致。"""
        valid_ids = {self._id(int(chunk.id)) for chunk in chunks if chunk.id is not None}
        current_ids = set(self.collection.get().get("ids", []))
        return current_ids == valid_ids

    def delete_source(self, source: str) -> None:
        """按文档来源删除 Chroma 中的全部旧切块。"""
        if not self.can_embed:
            return
        self.collection.delete(where={"source": source})

    def query(self, query_embedding: list[float], top_k: int) -> list[VectorSearchHit]:
        """使用问题向量查询距离最近的 top_k 个知识块。"""
        result = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )
        # Chroma 支持批量查询，返回值因此是二维列表；本次只传了一个查询向量，取第 0 组。
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        hits = []
        for index, document in enumerate(documents):
            metadata = metadatas[index] if index < len(metadatas) else {}
            distance = float(distances[index]) if index < len(distances) else 1.0
            hits.append(
                VectorSearchHit(
                    chunk_id=int(metadata["db_id"]) if metadata.get("db_id") is not None else None,
                    source=str(metadata.get("source", "")),
                    source_index=int(metadata.get("source_index", 0)),
                    content=document or "",
                    # 将“越小越相似”的距离转为“越大越相似”的正分数。
                    score=1.0 / (1.0 + max(0.0, distance)),
                )
            )
        return hits

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """对外提供批量文本向量化，向量链路不可用时明确抛错。"""
        if not self.can_embed:
            raise VectorStoreUnavailable(self.error or "Chroma + text-embedding-3-small 主检索方案不可用")
        return self._embed(texts)

    def snapshot(self) -> str | None:
        """将当前 Chroma 持久化目录完整复制为按 UTC 时间命名的快照。"""
        if not self.can_embed:
            return None
        if not self.persist_dir.exists():
            return None
        snapshot_root = self._resolve_path(self.settings.chroma_snapshot_dir)
        snapshot_root.mkdir(parents=True, exist_ok=True)
        # 加入微秒避免短时间内多次更新产生同名目录。
        destination = snapshot_root / datetime.utcnow().strftime("%Y%m%d-%H%M%S-%f")
        shutil.copytree(self.persist_dir, destination)
        self._prune_snapshots(snapshot_root)
        return str(destination)

    def count(self) -> int:
        """返回 Chroma collection 中已索引的知识块数量。"""
        if not self.can_embed:
            return 0
        return int(self.collection.count())

    def _embed(self, texts: list[str]) -> list[list[float]]:
        """调用 OpenAI 兼容的 `/embeddings` API，将一批文本转换成浮点向量。"""
        payload = {
            "model": self.settings.openai_embedding_model,
            # Embedding API 不接受完全空白的输入，因此将其替换为单个空格。
            "input": [text if text.strip() else " " for text in texts],
        }
        headers = {"Authorization": f"Bearer {self.settings.resolved_embedding_api_key}"}
        response = httpx.post(
            f"{self.settings.resolved_embedding_base_url}/embeddings",
            headers=headers,
            json=payload,
            timeout=self.settings.embedding_timeout_seconds,
        )
        # 4xx/5xx 响应在此转换为异常，由 KnowledgeService 决定是否回退 BM25。
        response.raise_for_status()
        # 按 API 返回的 index 恢复输入顺序，确保 texts[i] 始终对应 embeddings[i]。
        rows = sorted(response.json().get("data", []), key=lambda item: item.get("index", 0))
        embeddings = [row.get("embedding") for row in rows]
        # 向量数量不等或包含空向量时不能继续，否则会造成知识块与向量错位。
        if len(embeddings) != len(texts) or any(not embedding for embedding in embeddings):
            raise VectorStoreUnavailable("OpenAI embeddings 接口返回向量数量不匹配")
        return [[float(value) for value in embedding] for embedding in embeddings]

    def _resolve_path(self, value: str) -> Path:
        """保留绝对路径；相对路径则统一相对项目根目录解析。"""
        path = Path(value)
        return path if path.is_absolute() else self.settings.project_root / path

    def _prune_snapshots(self, snapshot_root: Path) -> None:
        """只保留配置数量的最新快照，删除其余旧目录。"""
        keep = max(1, self.settings.chroma_snapshot_keep)
        snapshots = sorted([path for path in snapshot_root.iterdir() if path.is_dir()], reverse=True)
        for stale in snapshots[keep:]:
            shutil.rmtree(stale, ignore_errors=True)

    def _id(self, chunk_id: int) -> str:
        """将数据库整数主键转为稳定的 Chroma 字符串 ID。"""
        return f"knowledge-chunk-{chunk_id}"


# 保留旧类名别名，避免其他模块或部署脚本的现有导入失效。
ChromaKnowledgeVectorStore = ChromaKnowledgeStore
