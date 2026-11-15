"""登录、服务端会话与登录限流。"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import hash_password, needs_rehash, verify_password
from app.models.entities import AuthSession, UserAccount


class InvalidCredentials(Exception):
    """用户名或密码错误。对外不区分是哪一项错，避免枚举账号。"""


class WrongAudience(Exception):
    """凭据正确，但账号不属于这个登录入口（例如在学生入口用工作人员账号）。"""


GUEST_PREFIX = "guest-"


def is_guest(user: UserAccount) -> bool:
    return user.username.startswith(GUEST_PREFIX)


class GuestAccessDisabled(Exception):
    pass


class TooManyAttempts(Exception):
    def __init__(self, retry_after: int):
        super().__init__(f"Too many failed sign-in attempts. Try again in {retry_after}s.")
        self.retry_after = retry_after


class LoginRateLimiter:
    """滑动窗口记录失败次数，按 (用户名, 客户端) 分别计数。

    进程内实现，单实例足够；多实例部署时应换成 Redis 计数，接口保持不变。
    """

    def __init__(self, max_failures: int, window_seconds: int, clock=time.monotonic):
        self.max_failures = max_failures
        self.window = window_seconds
        self.clock = clock
        self.failures: dict[str, deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self.failures[key]
        while bucket and now - bucket[0] >= self.window:
            bucket.popleft()
        return bucket

    def check(self, key: str) -> None:
        with self.lock:
            now = self.clock()
            bucket = self._prune(key, now)
            if len(bucket) >= self.max_failures:
                raise TooManyAttempts(max(1, int(self.window - (now - bucket[0]))))

    def record_failure(self, key: str) -> None:
        with self.lock:
            self._prune(key, self.clock()).append(self.clock())

    def reset(self, key: str) -> None:
        with self.lock:
            self.failures.pop(key, None)


_limiter: LoginRateLimiter | None = None


def get_login_limiter(settings: Settings) -> LoginRateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = LoginRateLimiter(settings.auth_login_max_failures, settings.auth_login_window_seconds)
    return _limiter


_dummy_hash: str | None = None


def _dummy() -> str:
    """固定的假哈希，用于账号不存在时做等量计算。只算一次。"""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password(secrets.token_hex(8))
    return _dummy_hash


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AuthService:
    def __init__(self, db: Session, settings: Settings, limiter: LoginRateLimiter | None = None):
        self.db = db
        self.settings = settings
        self.limiter = limiter or get_login_limiter(settings)

    def login(self, username: str, password: str, client: str, audience: str | None = None) -> tuple[UserAccount, str]:
        """校验凭据并签发会话。返回用户和原始 token（只在这一次出现，数据库只存摘要）。"""
        key = f"{username.strip().lower()}|{client}"
        self.limiter.check(key)
        user = self.db.query(UserAccount).filter(UserAccount.username == username.strip()).first()
        if user is None:
            # 账号不存在时也计算一次哈希，让响应时间与密码错误时接近。
            verify_password(password, _dummy())
            self.limiter.record_failure(key)
            raise InvalidCredentials()
        if not verify_password(password, user.password_hash):
            self.limiter.record_failure(key)
            raise InvalidCredentials()
        self.limiter.reset(key)
        # 入口校验放在签发会话之前：不匹配时不留下任何有效会话。
        is_staff = "ROLE_ADMIN" in user.roles
        if (audience == "student" and is_staff) or (audience == "staff" and not is_staff):
            raise WrongAudience()
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
            self.db.add(user)
        return user, self._issue(user)

    def start_guest(self, client: str) -> tuple[UserAccount, str]:
        """为免登录访客创建独立的临时学生账号并签发会话。

        每位访客一个账号，所以访客之间看不到彼此的会话；密码是丢弃的随机值，
        这个账号只能通过本次签发的会话使用。按客户端限制创建频率，防止刷库。
        """
        if not self.settings.guest_access_enabled:
            raise GuestAccessDisabled()
        limiter = get_guest_limiter(self.settings)
        limiter.hit(f"guest|{client}")  # 尽力而为：客户端地址来自可伪造的 X-Forwarded-For
        limiter.hit("guest|all")  # 硬上限：全站每小时创建的访客账号数
        user = UserAccount(
            username=f"{GUEST_PREFIX}{secrets.token_hex(6)}",
            display_name="Guest",
            password_hash=hash_password(secrets.token_urlsafe(24)),
        )
        user.roles = {"ROLE_USER"}
        self.db.add(user)
        self.db.flush()
        return user, self._issue(user)

    def _issue(self, user: UserAccount) -> str:
        token = secrets.token_urlsafe(32)
        self.db.add(AuthSession(
            token_hash=_digest(token),
            user_id=user.id,
            expires_at=datetime.utcnow() + timedelta(hours=self.settings.auth_session_ttl_hours),
        ))
        self.db.commit()
        return token

    def resolve(self, token: str) -> UserAccount | None:
        record = self.db.query(AuthSession).filter(AuthSession.token_hash == _digest(token)).first()
        if record is None or record.revoked_at is not None or record.expires_at <= datetime.utcnow():
            return None
        return self.db.get(UserAccount, record.user_id)

    def revoke(self, token: str) -> None:
        record = self.db.query(AuthSession).filter(AuthSession.token_hash == _digest(token)).first()
        if record is not None and record.revoked_at is None:
            record.revoked_at = datetime.utcnow()
            self.db.add(record)
            self.db.commit()


_guest_limiter = None


def get_guest_limiter(settings: Settings):
    """按客户端限制访客账号的创建频率。"""
    global _guest_limiter
    if _guest_limiter is None:
        from app.services.rate_limit import UsageLimiter

        _guest_limiter = _GuestLimiter(
            UsageLimiter([(settings.guest_sessions_per_hour_per_client, 3600)]),
            UsageLimiter([(settings.guest_sessions_per_hour_total, 3600)]),
        )
    return _guest_limiter


class _GuestLimiter:
    """"guest|all" 走全站上限，其余键走单客户端上限。"""

    def __init__(self, per_client, total):
        self.per_client = per_client
        self.total = total

    def hit(self, key: str) -> None:
        (self.total if key == "guest|all" else self.per_client).hit(key)
