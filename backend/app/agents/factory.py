from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.core.config import Settings

# 仅在静态类型检查时导入返回类型，避免运行时提前加载完整 Agent 模块。
if TYPE_CHECKING:
    from app.agents.event_driven_runtime import EventDrivenAgentRuntimeService


def create_agent_runtime(db: Session, settings: Settings) -> EventDrivenAgentRuntimeService:
    """根据当前数据库会话和配置创建 Agent 运行时。"""
    # 延迟到函数调用时再导入，可减少循环导入风险和不必要的启动开销。
    from app.agents.event_driven_runtime import EventDrivenAgentRuntimeService

    return EventDrivenAgentRuntimeService(db, settings)


def agent_framework_status(settings: Settings) -> dict:
    """返回用户请求的 Agent 框架、实际框架和是否发生回退。"""
    requested = settings.agent_framework.lower()
    # 当前只实现了事件驱动多 Agent，几个历史名称都视为同一框架的别名。
    active = "event_driven_multi_agent"
    aliases = {"event_driven_multi_agent", "multi_agent", "actors"}
    return {
        "requested": requested,
        "active": active,
        "available": ["event_driven_multi_agent"],
        # 配置值无法识别时仍使用默认框架，并向状态接口标记已回退。
        "fallback": requested not in aliases,
    }
