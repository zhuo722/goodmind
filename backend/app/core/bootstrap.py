from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.security import hash_password
from app.models.entities import UserAccount
from app.services.knowledge import KnowledgeService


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
    # 按文件名顺序导入 Markdown，保证每次启动的处理顺序稳定。
    for file in sorted((root / "knowledge").glob("*.md")):
        service.ensure_source(file.name, file.read_text(encoding="utf-8"))
