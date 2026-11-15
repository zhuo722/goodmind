"""回复语言判定。GoodMind 支持中文和英文，默认英文。"""

from __future__ import annotations

from typing import Literal, Optional

Language = Literal["en", "zh"]
DEFAULT_LANGUAGE: Language = "en"

# 中文字符占全部字母类字符的比例超过这个值，就按中文处理。
# 0.3 让“I can't sleep, 真的”这类夹一两个汉字的英文仍算英文，
# 而“我最近 stress 很大”这类夹英文单词的中文仍算中文。
CJK_THRESHOLD = 0.3


def detect_language(text: str) -> Optional[Language]:
    """根据文字判断语言；没有可判断的文字（纯表情、数字）时返回 None。"""
    if not text:
        return None
    cjk = sum(1 for ch in text if "一" <= ch <= "鿿")
    letters = sum(1 for ch in text if ch.isalpha())
    if not letters:
        return None
    return "zh" if cjk / letters > CJK_THRESHOLD else "en"


def resolve_reply_language(message: str, hint: Optional[str] = None) -> Language:
    """消息本身的语言优先；判断不出时用界面语言提示；都没有时用英文。"""
    detected = detect_language(message)
    if detected:
        return detected
    if hint in ("en", "zh"):
        return hint  # type: ignore[return-value]
    return DEFAULT_LANGUAGE
