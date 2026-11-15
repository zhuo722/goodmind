"""在回复发出之后异步刷新会话的记忆摘要。

以前 ContextAgent 每轮都在首字之前调用一次模型做摘要；现在摘要在上一轮回复之后
后台生成并缓存在 Redis，下一轮 ContextAgent 直接读取，关键路径上少一次模型调用。
"""

from __future__ import annotations

import logging

from app.core.config import Settings
from app.schemas.dtos import AiMessage
from app.services.agent_models import AgentModelRegistry
from app.services.memory import RedisShortTermMemoryStore

logger = logging.getLogger(__name__)

BRIEF_INSTRUCTIONS = {
    "en": "Summarise the conversation so far as 1-3 short memory notes in English. "
          "Do not mention risk levels or diagnoses. Output only the notes.",
    "zh": "把目前的对话整理成 1-3 条中文记忆要点。不输出风险等级或诊断，只输出要点。",
}


def build_brief_messages(history: list[AiMessage], language: str) -> list[AiMessage]:
    transcript = "\n".join(f"{item.role}: {item.content}" for item in history[-12:])
    return [
        AiMessage(role="system", content=BRIEF_INSTRUCTIONS.get(language, BRIEF_INSTRUCTIONS["en"])),
        AiMessage(role="user", content=transcript),
    ]


def refresh_memory_brief(settings: Settings, session_public_id: str, language: str) -> bool:
    """读取短期记忆、生成摘要并写回缓存。返回是否写入；任何失败都只记录日志。"""
    store = RedisShortTermMemoryStore(settings)
    if store.client is None:
        return False
    history = store.load_recent(session_public_id)
    if not history:
        return False
    try:
        client = AgentModelRegistry(settings).client_for("ContextAgent")
        brief = client.complete(build_brief_messages(history, language)).strip()
    except Exception as exc:
        logger.warning("Memory brief refresh failed for session=%s: %s", session_public_id, exc)
        return False
    store.save_brief(session_public_id, brief[: max(120, settings.memory_summary_max_chars)])
    return bool(brief)
