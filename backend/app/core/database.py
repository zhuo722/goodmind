from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def engine_options(url: str) -> dict:
    """按数据库类型给出连接参数。"""
    options: dict = {
        # 连接被服务端关闭（例如 Neon 计算节点空闲缩到零）后，借出前先探活，失效就重连。
        "pool_pre_ping": True,
        "pool_recycle": 3600,
    }
    if url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
    elif url.startswith("postgresql+psycopg") and "-pooler." in url:
        # Neon 的池化地址经过 PgBouncer（事务模式）。关闭 psycopg 的自动预编译语句，
        # 避免连接在不同客户端之间复用时出现 "prepared statement already exists"。
        options["connect_args"] = {"prepare_threshold": None}
    return options


settings = get_settings()
engine = create_engine(settings.database_url, **engine_options(settings.database_url))
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def schema_engine():
    """建表用的引擎：配置了直连地址（Neon DATABASE_URL_UNPOOLED）时走直连，否则复用应用引擎。"""
    current = get_settings()
    if current.database_url_unpooled and current.database_url_unpooled != current.database_url:
        return create_engine(current.database_url_unpooled, **engine_options(current.database_url_unpooled))
    return engine


def get_db():
    db = SessionLocal()  # 创建数据库会话：创建一个用于操作数据库的对象db
    try:
        yield db         # 把会话交给接口使用，FastAPI 不仅要拿到 db，还要在接口执行结束后关闭它
    finally:
        db.close()       # 无论是否报错，都关闭会话


def session_scope() -> Session:
    return SessionLocal()
