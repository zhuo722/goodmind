from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from urllib.parse import urlsplit

from app.core.database import Base, schema_engine
from app.core.security import hash_password
from app.models.entities import UserAccount
from app.services.knowledge import KnowledgeService


BUILTIN_KNOWLEDGE_LANGUAGES = ("zh", "en")


def create_schema() -> None:
    # 根据 SQLAlchemy 模型元数据创建尚未存在的数据表。
    # DDL 走直连地址（Neon 建议迁移/建表不经过 PgBouncer），用完即释放临时引擎。
    ddl_engine = schema_engine()
    Base.metadata.create_all(bind=ddl_engine)
    if ddl_engine is not engine_in_use():
        ddl_engine.dispose()


DEV_ADMIN_PASSWORD = "admin123"
DEV_STUDENT_PASSWORD = "student123"


LOCAL_DATABASE_HOSTS = {"localhost", "127.0.0.1", "::1", "mysql", "postgres", "db"}


def is_local_database(url: str) -> bool:
    """SQLite 或本机/本地 compose 里的数据库。远程库（例如 Neon）不算本地。"""
    if url.startswith("sqlite"):
        return True
    return (urlsplit(url).hostname or "") in LOCAL_DATABASE_HOSTS


def engine_in_use():
    from app.core.database import engine

    return engine


def seed_passwords(settings) -> tuple[str, str]:
    """首次启动的账号密码。开发环境沿用演示默认值；production 必须显式配置，且不能是默认值。

    演示默认值只用于本地数据库：本地 .env 指向远程库（例如 Neon production）时，
    开发模式也必须显式配置密码，否则 admin123 会被写进线上库，之后正式部署也不会再覆盖它。
    """
    if not settings.is_production and not is_local_database(settings.database_url):
        if not settings.seed_admin_password or not settings.seed_student_password:
            raise RuntimeError(
                "DATABASE_URL points at a remote database: set SEED_ADMIN_PASSWORD and SEED_STUDENT_PASSWORD "
                "instead of using the demo passwords, or use a local database for development"
            )
    admin = settings.seed_admin_password or ("" if settings.is_production else DEV_ADMIN_PASSWORD)
    student = settings.seed_student_password or ("" if settings.is_production else DEV_STUDENT_PASSWORD)
    if settings.is_production:
        weak = {DEV_ADMIN_PASSWORD, DEV_STUDENT_PASSWORD}
        if not admin or not student or admin in weak or student in weak:
            raise RuntimeError("Set SEED_ADMIN_PASSWORD and SEED_STUDENT_PASSWORD (not the demo defaults) before the first production start")
        if len(admin) < 12:
            raise RuntimeError("SEED_ADMIN_PASSWORD must be at least 12 characters in production")
    return admin, student


def validate_for_startup(settings) -> None:
    """production 下发现不安全配置就拒绝启动，而不是带着默认密码上公网。"""
    problems = settings.startup_problems()
    if problems:
        raise RuntimeError("Refusing to start in production: " + "; ".join(problems))


def seed_data(db: Session) -> None:
    # 仅在用户表为空时创建初始账号，避免重复初始化。
    if db.query(UserAccount).count() == 0:
        admin_password, student_password = seed_passwords(get_settings())
        admin = UserAccount(
            username="admin",
            display_name="Counselor Admin",
            password_hash=hash_password(admin_password),
        )
        admin.roles = {"ROLE_ADMIN", "ROLE_USER"}
        student = UserAccount(
            username="student",
            display_name="Demo Student",
            password_hash=hash_password(student_password),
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
