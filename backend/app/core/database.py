from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
engine_kwargs = {
    "pool_pre_ping": True,
    "pool_recycle": 3600,
}
if settings.database_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(
    settings.database_url,
    **engine_kwargs,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    db = SessionLocal()  # 创建数据库会话：创建一个用于操作数据库的对象db
    try:
        yield db         # 把会话交给接口使用，FastAPI 不仅要拿到 db，还要在接口执行结束后关闭它
    finally:
        db.close()       # 无论是否报错，都关闭会话


def session_scope() -> Session:
    return SessionLocal()
