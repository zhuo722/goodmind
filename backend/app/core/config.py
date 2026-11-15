from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    agent_framework: str = "event_driven_multi_agent"
    agent_max_rounds: int = 8
    agent_max_claims_per_round: int = 4
    agent_max_claims_per_agent: int = 3
    agent_final_acceptance_min_confidence: float = 0.6
    agent_model_default_provider: str = ""
    agent_model_default_model: str = ""
    agent_model_coordinator_provider: str = ""
    agent_model_coordinator_model: str = ""
    agent_model_understanding_provider: str = ""
    agent_model_understanding_model: str = ""
    agent_model_safety_provider: str = ""
    agent_model_safety_model: str = ""
    agent_model_context_provider: str = ""
    agent_model_context_model: str = ""
    agent_model_response_provider: str = ""
    agent_model_response_model: str = ""
    ai_provider: str = "ollama"
    ai_temperature: float = 0.35
    ai_max_tokens: int = 512
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "goodmind-qwen2.5-7b-ft:latest"
    finetuned_model_name: str = "goodmind-qwen2.5-7b-ft:latest"
    finetuned_model_dir: str = "backend/models/goodmind-qwen2.5-7b-ft"
    finetuned_model_file: str = "goodmind-qwen2.5-7b-ft-q4_k_m.gguf"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    # Embedding 可以和对话模型用不同的服务商（例如对话用 DeepSeek，它没有 embeddings 接口）。
    # 留空时沿用上面的 OPENAI_BASE_URL / OPENAI_API_KEY。
    # 最终回复单独走一个 OpenAI 兼容服务（例如部署在自己服务器上的微调模型）；留空沿用全局配置。
    agent_model_response_base_url: str = ""
    agent_model_response_api_key: str = ""
    # 推理模型（如 DeepSeek）默认先思考再回答，思考也占 max_tokens。设为 true 时请求里带上
    # thinking: disabled。OpenAI 不认这个参数，所以默认关闭。
    openai_disable_thinking: bool = False
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    database_url: str = "mysql+pymysql://goodmind:goodmind@127.0.0.1:3306/goodmind?charset=utf8mb4"
    chat_history_limit: int = 10
    knowledge_top_k: int = 4
    knowledge_candidate_k: int = 16
    knowledge_chunk_size: int = 512
    knowledge_chunk_overlap: int = 64
    knowledge_hybrid_vector_weight: float = 0.65
    knowledge_hybrid_bm25_weight: float = 0.35
    knowledge_rerank_enabled: bool = True
    knowledge_vector_enabled: bool = True
    knowledge_vector_required: bool = False
    chroma_persist_dir: str = "data/chroma"
    chroma_collection_name: str = "goodmind_knowledge"
    chroma_snapshot_dir: str = "data/chroma-snapshots"
    chroma_snapshot_keep: int = 5
    embedding_timeout_seconds: float = 30.0
    rag_eval_dataset: str = "backend/app/rag_eval/goodmind-rag-eval.json"
    rag_eval_output: str = "target/rag-eval-report.json"
    rag_eval_enabled: bool = False
    rag_eval_exit_after_run: bool = False
    intent_eval_dataset: str = "backend/app/intent_eval/goodmind-intent-eval.json"
    intent_eval_output: str = "target/intent-eval-report.json"
    response_eval_dataset: str = "backend/app/response_eval/goodmind-response-eval.json"
    # 回复质量评测的评分模型；留空则与 OPENAI_MODEL 相同
    response_eval_judge_model: str = ""
    excel_path: str = "data/goodmind-risk-ledger.xlsx"
    redis_url: str = "redis://127.0.0.1:6379/0"
    redis_memory_ttl_seconds: int = 86400
    redis_memory_max_messages: int = 40
    redis_socket_timeout_seconds: float = 2.0
    memory_compaction_enabled: bool = True
    memory_compaction_recent_messages: int = 8
    memory_summary_max_chars: int = 500
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    smtp_timeout_seconds: float = 10.0
    alert_email_delivery_mode: str = "log"
    alert_email_from: str = ""
    alert_email_to: str = ""
    alert_email_subject_prefix: str = "[GoodMind 高风险预警]"
    tool_queue_enabled: bool = True
    tool_queue_poll_interval_seconds: float = 1.0
    tool_queue_batch_size: int = 10
    tool_queue_max_attempts: int = 3
    tool_queue_retry_delay_seconds: float = 15.0
    tool_queue_excel_workers: int = 1
    tool_queue_email_workers: int = 2
    alert_email_rate_limit_per_minute: int = 30
    # 会话与登录安全
    auth_cookie_name: str = "goodmind_session"
    auth_cookie_secure: bool = False  # 生产环境走 HTTPS 时设为 true
    auth_session_ttl_hours: int = 12
    auth_login_max_failures: int = 5
    auth_login_window_seconds: int = 300
    # 同一轮内互不依赖、且不访问请求级数据库会话的 Agent 并行执行
    agent_parallel_enabled: bool = True
    # 部署环境：production 下启动时会拒绝不安全的配置（见 validate_for_startup）
    app_env: str = "development"
    # 首次启动创建的账号密码；production 下必须显式设置，不再使用演示默认值
    seed_admin_password: str = ""
    seed_student_password: str = ""
    # 每个学生账号的聊天频率上限，给模型调用费用兜底；0 表示不限制
    chat_rate_limit_per_minute: int = 8
    chat_rate_limit_per_day: int = 150
    # 全站每天的聊天总上限：访客账号可以无限创建，费用上限必须是全局的
    chat_rate_limit_global_per_day: int = 1000
    # 免登录体验：每位访客自动获得一个独立的临时学生账号，彼此看不到对方的对话
    guest_access_enabled: bool = True
    guest_sessions_per_hour_per_client: int = 10
    guest_sessions_per_hour_total: int = 200

    # Neon 的直连地址（不经过 PgBouncer）。启动时建表等 DDL 走它；留空则沿用 DATABASE_URL。
    database_url_unpooled: str = ""

    @property
    def schema_database_url(self) -> str:
        return self.database_url_unpooled or self.database_url

    @field_validator("database_url", "database_url_unpooled")
    @classmethod
    def _normalise_database_url(cls, value: str) -> str:
        """托管平台（如 Render）给的是 postgres:// 或 postgresql://，换成 SQLAlchemy 的 psycopg 驱动写法。"""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"prod", "production"}

    def startup_problems(self) -> list[str]:
        """production 下不安全的配置项；开发环境返回空列表。"""
        if not self.is_production:
            return []
        problems = []
        if not self.auth_cookie_secure:
            problems.append("AUTH_COOKIE_SECURE must be true behind HTTPS")
        if self.ai_provider == "mock":
            problems.append("AI_PROVIDER=mock is for local development only")
        if "goodmind:goodmind@" in self.database_url or "root:root@" in self.database_url:
            problems.append("DATABASE_URL still uses the default development password")
        return problems

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def resolved_embedding_base_url(self) -> str:
        return (self.embedding_base_url or self.openai_base_url).rstrip("/")

    @property
    def resolved_embedding_api_key(self) -> str:
        return self.embedding_api_key or self.openai_api_key

    @property
    def project_root(self) -> Path:
        return Path(__file__).resolve().parents[3]


@lru_cache
def get_settings() -> Settings:
    return Settings()
