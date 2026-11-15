from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings
from app.services.ai import AiClient


# 将运行时 Agent 类名映射到配置项后缀，例如 SafetyAgent 对应 agent_model_safety_*。
AGENT_MODEL_ALIASES = {
    "CoordinatorAgent": "coordinator",
    "UnderstandingAgent": "understanding",
    "SafetyAgent": "safety",
    "ContextAgent": "context",
    "ResponseAgent": "response",
}


# 意图分类和风险评估是分类任务，默认温度 0：同一条消息每次应得到同一个结果。
# 实测温度 0.35 时，同一条消息的意图标签会在 CONSULT、CHAT 甚至 JSON 之间来回变。
CLASSIFIER_AGENT_TEMPERATURE = {"understanding": 0.0, "safety": 0.0}


@dataclass(frozen=True)
class AgentModelProfile:
    """单个 Agent 最终生效的模型提供方和生成参数。

    frozen=True 使配置对象创建后不可修改，避免运行期间被意外篡改。
    """

    provider: str
    model: str
    temperature: float
    max_tokens: int
    # 可选：这个 Agent 单独使用的 OpenAI 兼容服务（例如自部署的微调模型），留空沿用全局配置。
    base_url: str = ""
    api_key: str = ""


class AgentModelRegistry:
    """解析每个 Agent 的独立模型配置，并为它创建对应的 AI 客户端。"""

    def __init__(self, settings: Settings):
        self.settings = settings

    def profile_for(self, agent_name: str) -> AgentModelProfile:
        """按 Agent 专属配置优先、全局默认配置其次的顺序生成模型档案。"""
        # 已知 Agent 使用显式别名；自定义 Agent 则自动将类名转为 snake_case。
        alias = AGENT_MODEL_ALIASES.get(agent_name, _snake(agent_name.removesuffix("Agent")))
        # 每个字段都可单独覆盖，未配置的字段继承 Agent 默认值或全局 AI 值。
        provider = self._setting(f"agent_model_{alias}_provider", self._default_provider())
        model = self._setting(f"agent_model_{alias}_model", self._default_model(provider))
        default_temperature = CLASSIFIER_AGENT_TEMPERATURE.get(alias, getattr(self.settings, "ai_temperature", 0.35))
        temperature = float(self._setting(f"agent_model_{alias}_temperature", default_temperature))
        max_tokens = int(self._setting(f"agent_model_{alias}_max_tokens", getattr(self.settings, "ai_max_tokens", 512)))
        return AgentModelProfile(
            provider=provider,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            base_url=str(self._setting(f"agent_model_{alias}_base_url", "")),
            api_key=str(self._setting(f"agent_model_{alias}_api_key", "")),
        )

    def client_for(self, agent_name: str) -> AiClient:
        """为指定 Agent 构建独立 AiClient，而不修改全局 Settings。"""
        profile = self.profile_for(agent_name)
        # 浅拷贝足以隔离下面的标量配置字段，避免一个 Agent 的模型覆盖影响其他 Agent。
        settings = copy.copy(self.settings)
        settings.ai_provider = profile.provider
        settings.ai_temperature = profile.temperature
        settings.ai_max_tokens = profile.max_tokens
        # AiClient 会根据 provider 读取对应的模型字段。
        if profile.provider == "openai":
            settings.openai_model = profile.model
            if profile.base_url:
                settings.openai_base_url = profile.base_url
                settings.openai_api_key = profile.api_key or settings.openai_api_key
        else:
            settings.ollama_model = profile.model
        return AiClient(settings)

    def _setting(self, name: str, fallback: Any) -> Any:
        """读取配置字段；字段不存在、为 None 或空字符串时使用回退值。"""
        value = getattr(self.settings, name, None)
        if value in {None, ""}:
            return fallback
        return value

    def _default_provider(self) -> str:
        # Agent 专用默认提供方未设置时，继承应用全局 ai_provider。
        return self._setting("agent_model_default_provider", getattr(self.settings, "ai_provider", "mock")).lower()

    def _default_model(self, provider: str) -> str:
        """根据提供方选择 Agent 默认模型，显式的通用覆盖拥有最高优先级。"""
        configured = self._setting("agent_model_default_model", "")
        if configured:
            return configured
        if provider == "openai":
            return getattr(self.settings, "openai_model", "gpt-4o-mini")
        if provider == "ollama":
            return getattr(self.settings, "ollama_model", "goodmind-qwen2.5-7b-ft:latest")
        return "mock"


def _snake(value: str) -> str:
    """将 CamelCase/PascalCase 名称转换为用于配置项的 snake_case。"""
    chars = []
    for index, char in enumerate(value):
        if char.isupper() and index > 0:
            chars.append("_")
        chars.append(char.lower())
    return "".join(chars)
