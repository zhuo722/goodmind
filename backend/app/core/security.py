"""密码哈希与请求鉴权。

- 密码使用标准库 scrypt（内存困难型 KDF）加随机盐，不依赖第三方库。
- 旧版无盐 SHA-256 哈希仍可验证，并在用户下次登录时自动升级为 scrypt。
- 请求通过服务端会话 token 鉴权：浏览器走 HttpOnly Cookie，脚本/测试走 Bearer 头。
  不再接受 HTTP Basic，浏览器里也不再保存密码。
"""

import base64
import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import UserAccount

# scrypt 参数：N=2^15、r=8 约占 32 MiB 内存。OWASP 建议的下限是 N=2^17，
# 这里为本地开发机取较小值；生产环境可调大，已有哈希会通过 needs_rehash 自动升级。
SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
_SCHEME = "scrypt"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=SCRYPT_DKLEN, maxmem=128 * n * r * 2,
    )


def hash_password(password: str) -> str:
    """返回自描述格式：scrypt$N$r$p$salt$hash，参数随哈希一起保存，便于以后调参。"""
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    return f"{_SCHEME}${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith(f"{_SCHEME}$"):
        try:
            _, n, r, p, salt, digest = stored.split("$")
            candidate = _scrypt(password, _unb64(salt), int(n), int(r), int(p))
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(candidate, _unb64(digest))
    # 旧版：无盐 SHA-256 十六进制摘要。
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored)


def needs_rehash(stored: str) -> bool:
    """旧格式或参数过时的哈希需要在下次成功登录时重新计算。"""
    if not stored.startswith(f"{_SCHEME}$"):
        return True
    try:
        _, n, r, p, *_ = stored.split("$")
        return (int(n), int(r), int(p)) != (SCRYPT_N, SCRYPT_R, SCRYPT_P)
    except ValueError:
        return True


def session_token_from(request: Request) -> str | None:
    """优先读取 HttpOnly Cookie，其次读取 Authorization: Bearer。"""
    cookie = request.cookies.get(get_settings().auth_cookie_name)
    if cookie:
        return cookie
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header.split(" ", 1)[1].strip() or None
    return None


def current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> UserAccount:
    from app.services.auth import AuthService

    token = session_token_from(request)
    user = AuthService(db, get_settings()).resolve(token) if token else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in or session expired")
    return user


def require_admin(user: Annotated[UserAccount, Depends(current_user)]) -> UserAccount:
    if "ROLE_ADMIN" not in user.roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin role required")
    return user
