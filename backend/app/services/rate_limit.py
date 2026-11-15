"""按用户限制聊天频率，给公网部署的模型调用费用设上限。

进程内滑动窗口，单实例部署足够；多实例时换成 Redis 计数，接口不变。
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.core.config import Settings
from app.services.auth import TooManyAttempts


class UsageLimiter:
    """同时执行多个 (次数, 窗口秒数) 上限，例如每分钟 8 次、每天 150 次。"""

    def __init__(self, limits: list[tuple[int, int]], clock=time.monotonic):
        self.limits = [(count, window) for count, window in limits if count > 0]
        self.window = max((window for _, window in self.limits), default=0)
        self.clock = clock
        self.hits: dict[str, deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()

    def hit(self, key: str) -> None:
        """记录一次使用；任一上限已满时抛出 TooManyAttempts（带建议的等待秒数）。"""
        if not self.limits:
            return
        with self.lock:
            now = self.clock()
            bucket = self.hits[key]
            while bucket and now - bucket[0] >= self.window:
                bucket.popleft()
            for count, window in self.limits:
                recent = [stamp for stamp in bucket if now - stamp < window]
                if len(recent) >= count:
                    raise TooManyAttempts(max(1, int(window - (now - recent[0]))))
            bucket.append(now)


class ChatLimiter:
    """每个账号的频率上限，加一个全站每天的总上限（费用的硬上限）。"""

    def __init__(self, settings: Settings, clock=time.monotonic):
        self.per_user = UsageLimiter([
            (settings.chat_rate_limit_per_minute, 60),
            (settings.chat_rate_limit_per_day, 86400),
        ], clock)
        self.global_daily = UsageLimiter([(settings.chat_rate_limit_global_per_day, 86400)], clock)

    def hit(self, user_key: str) -> None:
        self.per_user.hit(user_key)
        self.global_daily.hit("all")


_chat_limiter: ChatLimiter | None = None


def get_chat_limiter(settings: Settings) -> ChatLimiter:
    global _chat_limiter
    if _chat_limiter is None:
        _chat_limiter = ChatLimiter(settings)
    return _chat_limiter
