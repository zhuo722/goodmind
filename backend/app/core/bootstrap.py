from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.security import hash_password
from app.models.entities import UserAccount
from app.services.knowledge import KnowledgeService


BUILTIN_KNOWLEDGE_LANGUAGES = ("zh", "en")


def create_schema() -> None:
    # 根据 SQLAlchemy 模型元数据创建尚未存在的数据表。
    Base.metadata.create_all(bind=engine)


def seed_data(db: Session) -> None:
    # 仅在用户表为空时创建演示账号，避免重复初始化。
    if db.query(UserAccount).count() == 0:
        admin = UserAccount(
            username="admin",
            display_name="Counselor Admin",
            password_hash=hash_password("admin123"),
        )
        admin.roles = {"ROLE_ADMIN", "ROLE_USER"}
        student = UserAccount(
            username="student",
            display_name="Demo Student",
            password_hash=hash_password("student123"),
        )
        student.roles = {"ROLE_USER"}
        db.add_all([admin, student])
        db.commit()

    # 无论用户是否已存在，都要同步项目内置的知识库文档。
    service = KnowledgeService(db, get_settings())
    # bootstrap.py 位于 app/core，向上一级定位到 app 目录。
    root = Path(__file__).resolve().parents[1]
    # 内置知识库分中文（zh/）和英文（en/）两套，来源名带语言前缀，例如 en/risk-policy.md。
    # 按文件名顺序导入，保证每次启动的处理顺序稳定。
    builtin_names: set[str] = set()
    for language in BUILTIN_KNOWLEDGE_LANGUAGES:
        for file in sorted((root / "knowledge" / language).glob("*.md")):
            builtin_names.add(file.name)
            service.ensure_source(f"{language}/{file.name}", file.read_text(encoding="utf-8"))
    # 旧版本以裸文件名（如 risk-policy.md）入库内置文档；迁移到带前缀的来源后删除这些旧记录，
    # 否则同一篇中文资料会被检索到两次。只删内置文档的同名来源，管理员上传的其他文件不受影响。
    service.remove_sources(builtin_names)
