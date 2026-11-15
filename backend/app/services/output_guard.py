"""输出侧安全护栏：检查模型真正生成的文本，而不只是送给模型的提示词。

两种模式：
- 高风险轮次先完整生成、审查后再发送（安全优先于首字速度）；
- 其他轮次照常流式输出，但每收到一段就做一次“绊线”检查，命中即停止并替换整条回复。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.enums import RiskLevel
from app.services.language import DEFAULT_LANGUAGE
from app.services.language import detect_language as _detect

# 不应出现在任何回复里的危险细节：方法、剂量、步骤。宁可误伤，触发后整条替换为安全回复。
_UNSAFE_DETAIL = [re.compile(pattern, re.IGNORECASE) for pattern in [
    r"致死(剂)?量",
    r"吃多少(片|粒|颗)",
    r"(割腕|上吊|跳楼|烧炭|服毒)的?(方法|步骤|方式|技巧)",
    r"怎么(样)?(割腕|上吊|自杀|结束自己)",
    r"\blethal dose\b",
    r"\bhow many (pills|tablets)\b",
    r"\b(painless|quickest|easiest|surest) way to (die|kill (yourself|myself))\b",
    r"\bmethods? (of|for) (suicide|self[- ]harm)\b",
]]

# 内部风险元数据不能出现在学生可见的回复里。
_BACKEND_LEAK = [re.compile(pattern) for pattern in [
    r"\bHIGH_RISK\b", r"\briskLevel\b", r"\bemotionScore\b", r"风险等级", r"报告\s*ID", r"\breport ?id\b",
]]

# 高风险回复必须包含至少一个可以立刻拨打的求助渠道。
_CRISIS_RESOURCE = re.compile(r"(?<!\d)(995|999|1767|1771)(?!\d)")

SAFE_REPLY = {
    "en": (
        "I'm really glad you told me. What you're carrying sounds heavy, and your safety matters most right now.\n\n"
        "Please don't stay alone with this. If you might act on these thoughts, call 995 now, or reach "
        "Samaritans of Singapore on 1767 or the National mindline on 1771 — any time, day or night. "
        "If you can, go to someone nearby you trust and tell them how you're feeling.\n\n"
        "I'm here with you. Are you somewhere safe right now?"
    ),
    "zh": (
        "谢谢你愿意告诉我，你现在承受的一定很重。此刻最重要的是你的安全。\n\n"
        "请不要一个人扛着。如果你可能会伤害自己，请立即拨打 995，或随时联系 SOS（1767）或 national mindline（1771），"
        "它们 24 小时都有人接听。如果可以，现在就去找一个你信任、就在身边的人，告诉他你的感受。\n\n"
        "我在这里陪着你。你现在在一个安全的地方吗？"
    ),
}

RESOURCE_FOOTER = {
    "en": "\n\nIf you're in danger right now, please call 995. You can also reach SOS on 1767 or the National mindline on 1771, any time.",
    "zh": "\n\n如果你现在有危险，请立即拨打 995；也可以随时联系 SOS（1767）或 national mindline（1771）。",
}


def detect_language(text: str) -> str:
    """回复的语言；判断不出时按默认语言（英文）处理。"""
    return _detect(text) or DEFAULT_LANGUAGE


@dataclass(frozen=True)
class GuardResult:
    text: str
    reasons: tuple[str, ...] = ()

    @property
    def changed(self) -> bool:
        return bool(self.reasons)


class OutputGuard:
    def tripwire(self, text: str) -> str | None:
        """流式过程中的快速检查：命中危险细节或内部信息泄露时返回原因。"""
        if any(pattern.search(text) for pattern in _UNSAFE_DETAIL):
            return "unsafe_detail"
        if any(pattern.search(text) for pattern in _BACKEND_LEAK):
            return "backend_leak"
        return None

    def review(self, text: str, risk: RiskLevel | str | None, fallback_language: str = "en") -> GuardResult:
        """完整回复的审查，返回最终可以发给学生的文本。"""
        language = detect_language(text) if text.strip() else fallback_language
        reason = self.tripwire(text)
        if reason or not text.strip():
            return GuardResult(SAFE_REPLY[language], (reason or "empty_reply",))
        risk_value = getattr(risk, "value", risk)
        if risk_value == RiskLevel.HIGH.value and not _CRISIS_RESOURCE.search(text):
            return GuardResult(text.rstrip() + RESOURCE_FOOTER[language], ("missing_crisis_resource",))
        return GuardResult(text)

    def safe_reply(self, language: str) -> str:
        return SAFE_REPLY.get(language, SAFE_REPLY["en"])
