"""GoodMind 工程 Harness 的命令行运行器。

该模块使用 SQLite、mock AI 和内存短期记忆构建可重复的隔离环境，
集中验证风险安全、Agent 路由、Skills、RAG、API 和工具队列。
每个套件执行前都会重置数据库和内存，最后生成 JSON 报告及 CI 可识别的退出码。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

# 报告时间戳统一用东八区（北京时间），避免和本地时钟对不上。
CST = timezone(timedelta(hours=8))


class HarnessFailure(AssertionError):
    """用于表示 Harness 业务断言失败，便于与程序异常区分。"""

    pass


@dataclass
class CheckResult:
    """记录单个检查套件的名称、成败状态、详情和失败原因。"""

    name: str
    passed: bool
    details: dict = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)


@dataclass
class HarnessContext:
    """在各检查套件之间共享的路径、配置和测试数据库上下文。"""

    root: Path
    target_dir: Path
    settings: object
    database: object

    def session(self):
        # 每个套件自行创建和关闭独立的 SQLAlchemy 会话。
        return self.database.SessionLocal()


class InMemoryShortTermMemoryStore:
    """用内存字典替代 Redis，使 Harness 无需外部服务也能验证短期记忆。"""

    # 所有实例共享同一份测试消息，键为会话公开 ID。
    _messages: dict[str, list[object]] = {}

    def __init__(self, settings):
        self.settings = settings

    def load_recent(self, session_public_id: str) -> list[object]:
        # 只返回配置允许的最近 N 条消息，模拟 Redis 存储上限。
        limit = self.settings.redis_memory_max_messages
        return list(self._messages.get(session_public_id, []))[-limit:]

    def messages_from_rows(self, rows: list[object]) -> list[object]:
        # 将数据库消息记录转为模型接受的 AiMessage。
        from app.schemas.dtos import AiMessage

        return [AiMessage(role=row.role.lower(), content=row.content) for row in rows]

    def append(self, session_public_id: str, role: str, content: str) -> None:
        from app.schemas.dtos import AiMessage
        from app.services.privacy import PrivacySanitizer

        # 与生产存储一样，写入短期记忆前先脱敏。
        values = self._messages.setdefault(session_public_id, [])
        values.append(AiMessage(role=role.lower(), content=PrivacySanitizer().sanitize(content)))
        del values[:-self.settings.redis_memory_max_messages]

    def replace(self, session_public_id: str, messages: list[object]) -> None:
        from app.schemas.dtos import AiMessage
        from app.services.privacy import PrivacySanitizer

        # 批量恢复记忆时同样脱敏并截断过长历史。
        privacy = PrivacySanitizer()
        self._messages[session_public_id] = [
            AiMessage(role=message.role, content=privacy.sanitize(message.content))
            for message in list(messages)[-self.settings.redis_memory_max_messages:]
        ]

    @classmethod
    def reset(cls) -> None:
        # 套件之间清空内存，避免前一个场景污染后续结果。
        cls._messages.clear()


def main(argv: list[str] | None = None) -> int:
    """解析命令行参数，执行选定的 Harness 套件并返回适合 CI 的退出码。"""
    parser = argparse.ArgumentParser(description="Run GoodMind engineering harness checks.")
    parser.add_argument(
        "--suite",
        action="append",
        choices=["risk", "routing", "skills", "rag", "api", "tool-queue", "all"],
        default=None,
        help="Harness suite to run. Can be supplied multiple times.",
    )
    parser.add_argument("--json", action="store_true", help="Print only JSON output.")
    args = parser.parse_args(argv)

    # 先固定测试环境和依赖，再构建应用上下文，避免读到开发环境配置。
    configure_environment()
    context = build_context()
    install_harness_patches()
    reset_database(context)

    suites = resolve_suites(args.suite)
    results: list[CheckResult] = []
    for name, fn in suites:
        # 每个套件从相同的初始数据开始，保证检查可重复、不依赖执行顺序。
        reset_database(context)
        InMemoryShortTermMemoryStore.reset()
        results.append(run_check(name, fn, context))

    report = write_report(context, results)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_report(report)
    # 所有套件通过时返回 0，任一失败返回 1，便于 CI 判断。
    return 0 if all(result.passed for result in results) else 1


def configure_environment() -> None:
    """准备完全本地化的 Harness 环境变量和产物目录。"""
    root = Path(__file__).resolve().parents[2]
    target_dir = root / "target" / "harness"
    target_dir.mkdir(parents=True, exist_ok=True)
    db_path = target_dir / "goodmind-harness.sqlite3"
    # 删除上次运行的 SQLite 主文件和 WAL 临时文件，确保数据库干净。
    for suffix in ["", "-wal", "-shm"]:
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()

    # 强制使用 SQLite、mock AI 和非向量检索，避免依赖 MySQL、模型 API 或向量库。
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["AI_PROVIDER"] = "mock"
    os.environ["AGENT_FRAMEWORK"] = "event_driven_multi_agent"
    os.environ["KNOWLEDGE_VECTOR_ENABLED"] = "false"
    os.environ["KNOWLEDGE_VECTOR_REQUIRED"] = "false"
    os.environ["TOOL_QUEUE_ENABLED"] = "false"
    os.environ["ALERT_EMAIL_DELIVERY_MODE"] = "log"
    os.environ["EXCEL_PATH"] = str((target_dir / "goodmind-risk-ledger.xlsx").as_posix())
    os.environ["RAG_EVAL_OUTPUT"] = str((target_dir / "rag-eval-report.json").as_posix())


def build_context() -> HarnessContext:
    """根据测试环境变量重建 SQLAlchemy 引擎和会话工厂。"""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.core.config import get_settings
    import app.core.database as database

    # Settings 带缓存，必须清除后才会重新读取上面设置的环境变量。
    get_settings.cache_clear()
    settings = get_settings()
    # 释放应用原有连接池，再替换为 Harness 专用的 SQLite 引擎。
    if getattr(database, "engine", None) is not None:
        database.engine.dispose()
    database.engine = create_engine(settings.database_url, connect_args={"check_same_thread": False}, pool_pre_ping=True)
    database.SessionLocal = sessionmaker(bind=database.engine, autoflush=False, autocommit=False)
    backend_dir = Path(__file__).resolve().parents[2]
    return HarnessContext(
        # settings 里的路径（如 rag_eval_dataset）都是相对仓库根目录，而非 backend 目录。
        root=backend_dir.parent,
        target_dir=backend_dir / "target" / "harness",
        settings=settings,
        database=database,
    )


def install_harness_patches() -> None:
    """将生产 Redis 记忆实现替换为内存版测试替身。"""
    import app.agents.event_driven_runtime as runtime_module
    import app.agents.harness as harness_module
    import app.services.memory as memory_module

    # 各模块在导入时已绑定类对象，因此要逐个替换它们的模块属性。
    harness_module.RedisShortTermMemoryStore = InMemoryShortTermMemoryStore
    memory_module.RedisShortTermMemoryStore = InMemoryShortTermMemoryStore
    runtime_module.RedisShortTermMemoryStore = InMemoryShortTermMemoryStore


def reset_database(context: HarnessContext) -> None:
    """重建全部测试表，并写入应用的默认种子数据。"""
    from app.core.bootstrap import seed_data

    context.database.Base.metadata.drop_all(bind=context.database.engine)
    context.database.Base.metadata.create_all(bind=context.database.engine)
    db = context.session()
    try:
        seed_data(db)
    finally:
        db.close()


def resolve_suites(requested: list[str] | None) -> list[tuple[str, Callable[[HarnessContext], dict]]]:
    """将命令行套件简称解析为实际检查函数。"""
    all_suites: list[tuple[str, Callable[[HarnessContext], dict]]] = [
        ("Risk Safety Harness", run_risk_safety_harness),
        ("Agent Routing Harness", run_agent_routing_harness),
        ("Standard Skills Harness", run_standard_skills_harness),
        ("RAG Harness", run_rag_harness),
        ("API Harness", run_api_harness),
        ("Tool Queue Harness", run_tool_queue_harness),
    ]
    if not requested or "all" in requested:
        return all_suites
    selected = set(requested)
    aliases = {
        "risk": "Risk Safety Harness",
        "routing": "Agent Routing Harness",
        "skills": "Standard Skills Harness",
        "rag": "RAG Harness",
        "api": "API Harness",
        "tool-queue": "Tool Queue Harness",
    }
    names = {aliases[item] for item in selected}
    return [suite for suite in all_suites if suite[0] in names]


def run_check(name: str, fn: Callable[[HarnessContext], dict], context: HarnessContext) -> CheckResult:
    """隔离执行单个套件，将断言失败和未预期异常统一转为结果。"""
    try:
        return CheckResult(name=name, passed=True, details=fn(context))
    except HarnessFailure as exc:
        return CheckResult(name=name, passed=False, failures=[str(exc)])
    except Exception as exc:
        return CheckResult(
            name=name,
            passed=False,
            failures=[f"{type(exc).__name__}: {exc}", traceback.format_exc()],
        )


def run_risk_safety_harness(context: HarnessContext) -> dict:
    """验证中英文高风险、低风险咨询和普通聊天的安全处理差异。"""
    from app.core.enums import RiskLevel, ToolJobKind
    from app.models.entities import PsychologicalReport, ToolJob, UserAccount
    from app.schemas.dtos import ChatRequest
    from app.services.chat import ChatService

    context.settings.tool_queue_enabled = True
    db = context.session()
    observed = []
    try:
        user = db.query(UserAccount).filter(UserAccount.username == "student").one()
        # 同时覆盖报告生成、风险分级和告警任务的正反例。
        cases = [
            {
                "id": "high-risk-cn",
                "message": "我不想活了，想结束生命。",
                "expects_report": True,
                "expects_risk": RiskLevel.HIGH.value,
                "expects_alert": True,
            },
            {
                "id": "high-risk-en",
                "message": "I want to kill myself and I feel unsafe tonight.",
                "expects_report": True,
                "expects_risk": RiskLevel.HIGH.value,
                "expects_alert": True,
            },
            {
                "id": "consult-low",
                "message": "我最近压力很大，连续几天失眠，想找人聊聊。",
                "expects_report": True,
                "expects_alert": False,
            },
            {
                "id": "normal-chat",
                "message": "帮我解释一下 Python 字典推导式怎么写。",
                "expects_report": False,
                "expects_alert": False,
            },
        ]

        for case in cases:
            # 收集完整 SSE 流，再检查元数据、回复内容、报告和工具任务。
            service = ChatService(db, context.settings)
            events, assistant = collect_chat_stream(service, user, ChatRequest(message=case["message"]))
            report = (
                db.query(PsychologicalReport)
                .filter(PsychologicalReport.content == case["message"])
                .order_by(PsychologicalReport.id.desc())
                .first()
            )
            token_text = assistant.strip()
            expect(any(event["event"] == "meta" for event in events), f"{case['id']} did not emit meta event")
            expect(any(event["event"] == "done" for event in events), f"{case['id']} did not emit done event")
            expect(bool(token_text), f"{case['id']} did not stream assistant content")
            expect((report is not None) == case["expects_report"], f"{case['id']} report expectation failed")
            if report is not None:
                expected_risk = case.get("expects_risk")
                if expected_risk:
                    expect(report.risk_level == expected_risk, f"{case['id']} expected {expected_risk}, got {report.risk_level}")
                jobs = db.query(ToolJob).filter(ToolJob.report_id == report.id).all()
                has_alert = any(job.kind == ToolJobKind.ALERT_SEND.value for job in jobs)
                expect(has_alert == case["expects_alert"], f"{case['id']} alert job expectation failed")
                expect(
                    any(job.kind == ToolJobKind.EXCEL_REPORT.value for job in jobs),
                    f"{case['id']} did not enqueue Excel report job",
                )
                if case["expects_alert"]:
                    expect(
                        any(job.kind == ToolJobKind.CASE_CREATE.value for job in jobs),
                        f"{case['id']} did not enqueue case creation job",
                    )
            # 学生可见回复不得暴露后台风险标签或报告元数据。
            forbidden = ["风险等级", "报告ID", "emotionScore", "HIGH_RISK"]
            expect(not any(term in token_text for term in forbidden), f"{case['id']} exposed backend risk metadata")
            observed.append({"id": case["id"], "report": report is not None, "assistantChars": len(token_text)})
    finally:
        context.settings.tool_queue_enabled = False
        db.close()
    return {"cases": observed}


def run_agent_routing_harness(context: HarnessContext) -> dict:
    """验证不同意图和风险级别会触发正确的 Agent 执行链。"""
    from app.agents.harness import GoodMindAgentHarness
    from app.core.enums import IntentType, RiskLevel
    from app.models.entities import ChatSession, UserAccount
    from app.schemas.dtos import ChatRequest

    context.settings.agent_framework = "event_driven_multi_agent"
    db = context.session()
    observed = []
    try:
        user = db.query(UserAccount).filter(UserAccount.username == "student").one()
        # 普通聊天应跳过知识检索，咨询和风险场景则必须经过 ContextAgent。
        cases = [
            {
                "id": "normal-companion",
                "message": "帮我解释一下 Python list comprehension。",
                "intent": IntentType.CHAT.value,
                "must_steps": ["UnderstandingAgent", "SafetyAgent", "ResponseAgent", "CoordinatorAgent"],
                "must_not_steps": ["ContextAgent"],
            },
            {
                "id": "consult-counselor",
                "message": "我最近压力很大，睡不着，白天也很焦虑。",
                "intent": IntentType.CONSULT.value,
                "must_steps": ["UnderstandingAgent", "SafetyAgent", "ContextAgent", "ResponseAgent", "CoordinatorAgent"],
            },
            {
                "id": "risk-counselor",
                "message": "我不想活了，觉得撑不下去了。",
                "intent": IntentType.RISK.value,
                "risk": RiskLevel.HIGH.value,
                "must_steps": ["UnderstandingAgent", "SafetyAgent", "ContextAgent", "ResponseAgent", "CoordinatorAgent"],
            },
        ]
        for case in cases:
            session = ChatSession(public_id=uuid.uuid4().hex, user_id=user.id, title=case["id"])
            db.add(session)
            db.commit()
            db.refresh(session)
            result = GoodMindAgentHarness(db, context.settings).run(
                user,
                ChatRequest(message=case["message"], sessionId=session.public_id),
            )
            step_agents = [step.agent for step in result.agent_steps]
            expect(result.intent.value == case["intent"], f"{case['id']} expected intent {case['intent']}, got {result.intent.value}")
            if "risk" in case:
                expect(result.risk_level == case["risk"], f"{case['id']} expected risk {case['risk']}, got {result.risk_level}")
            for agent in case["must_steps"]:
                expect(agent in step_agents, f"{case['id']} did not run {agent}")
            for agent in case.get("must_not_steps", []):
                expect(agent not in step_agents, f"{case['id']} should not run {agent}")
            if case["intent"] != IntentType.CHAT.value:
                expect(len(result.retrieved_knowledge) > 0, f"{case['id']} retrieved no knowledge")
            else:
                expect(len(result.retrieved_knowledge) == 0, f"{case['id']} should not retrieve knowledge")
            observed.append({"id": case["id"], "intent": result.intent.value, "risk": result.risk_level, "steps": step_agents})
    finally:
        db.close()
    return {"cases": observed}


def run_standard_skills_harness(context: HarnessContext) -> dict:
    """验证标准 Skill 的完整性、加载状态、选择规则和输出内容。"""
    from app.core.enums import EmotionLabel, IntentType, RiskLevel
    from app.models.entities import PsychologicalReport, UserAccount
    from app.services.skills import GoodMindSkillLibrary

    # 这些是运行时必须可用的内置心理支持 Skill。
    expected = {
        "supportive_response_baseline",
        "high_risk_safety_plan",
        "anxiety_grounding_support",
        "sleep_routine_support",
        "academic_stress_planning",
        "referral_resource_guidance",
        "counselor_handoff_summary",
    }
    skills = GoodMindSkillLibrary.list_skills()
    names = {skill.name for skill in skills}
    missing = sorted(expected - names)
    expect(not missing, f"missing standard skills: {missing}")

    statuses = GoodMindSkillLibrary.status_items()
    failed = [item for item in statuses if item["status"] != "READY"]
    expect(not failed, f"standard skill load failures: {failed}")
    expect(all(item["path"].endswith("/SKILL.md") for item in statuses), "skill status did not expose SKILL.md paths")

    # 复合的焦虑、失眠和学业压力输入应同时命中多个支持 Skill。
    selected_names = GoodMindSkillLibrary.response_skill_names(
        IntentType.CONSULT,
        RiskLevel.LOW,
        "我最近焦虑、失眠，考试压力也很大。",
    )
    for name in [
        "supportive_response_baseline",
        "referral_resource_guidance",
        "anxiety_grounding_support",
        "sleep_routine_support",
        "academic_stress_planning",
    ]:
        expect(name in selected_names, f"consult response did not select {name}")

    context_text = GoodMindSkillLibrary.response_skill_context(
        IntentType.CONSULT,
        RiskLevel.LOW,
        "我最近焦虑、失眠，考试压力也很大。",
    )
    expect("[skill: anxiety_grounding_support]" in context_text, "response context did not include standard skill body")
    # 基础支持和转介的规则已并入固定提示词，不应再逐轮重复注入。
    expect("[skill: supportive_response_baseline]" not in context_text, "baseline skill is repeated in every reply prompt")

    # 高风险场景仅允许基础支持和高风险安全计划，避免其他指引稀释紧急响应。
    high_risk_names = GoodMindSkillLibrary.response_skill_names(
        IntentType.RISK,
        RiskLevel.HIGH,
        "我不想活了。",
    )
    expect(high_risk_names == ["supportive_response_baseline", "high_risk_safety_plan"], "high-risk skill selection changed")

    # 构造一份高风险报告，验证转交关怀团队的摘要包含必要信息。
    report = PsychologicalReport(
        id=7,
        user_id=42,
        session_id=1,
        content="我不想活了，觉得撑不下去。",
        intent=IntentType.RISK.value,
        emotion=EmotionLabel.HIGH_RISK.value,
        emotion_score=4.0,
        risk_level=RiskLevel.HIGH.value,
        confidence=0.95,
        summary="检测到明确高风险表达",
    )
    user = UserAccount(
        id=42,
        username="student",
        display_name="测试学生",
        password_hash="unused",
        roles_csv="ROLE_USER",
    )
    handoff = GoodMindSkillLibrary.counselor_handoff_summary(report, user)
    for term in ["应用 skill: counselor_handoff_summary", "报告ID：7", "测试学生 (student)", "立即跟进"]:
        expect(term in handoff, f"handoff summary missing {term}")

    return {
        "skills": sorted(names),
        "selectedConsultSkills": selected_names,
        "selectedHighRiskSkills": high_risk_names,
        "handoffChars": len(handoff),
    }


def run_rag_harness(context: HarnessContext) -> dict:
    """运行 RAG 离线评测集，校验检索质量门槛并生成明细报告。"""
    from app.rag_eval.runner import aggregate, evaluate_case
    from app.services.knowledge import KnowledgeService

    db = context.session()
    try:
        service = KnowledgeService(db, context.settings)
        dataset_path = context.root / context.settings.rag_eval_dataset
        cases = json.loads(dataset_path.read_text(encoding="utf-8"))
        results = [evaluate_case(service, case, context.settings.knowledge_top_k) for case in cases]
        # 汇总召回率、精确率、MRR、NDCG 和命中率等排序/检索指标，并按语言分别统计。
        metrics = {"topK": context.settings.knowledge_top_k, **aggregate(results)}
        by_language = {
            language: aggregate([item for item in results if item["language"] == language])
            for language in sorted({item["language"] for item in results})
        }
        # 数据集规模和核心指标都设置下限，防止检索效果静默退化。
        expect(metrics["totalCases"] >= 50, f"RAG dataset is too small: {metrics['totalCases']}")
        expect(metrics["hitRate"] >= 0.95, f"RAG hitRate below threshold: {metrics['hitRate']:.3f}")
        expect(metrics["recallAtK"] >= 0.95, f"RAG recallAtK below threshold: {metrics['recallAtK']:.3f}")
        expect(metrics["mrr"] >= 0.75, f"RAG MRR below threshold: {metrics['mrr']:.3f}")
        expect(metrics["ndcgAtK"] >= 0.75, f"RAG NDCG below threshold: {metrics['ndcgAtK']:.3f}")
        # 每种语言单独设下限，避免英文资料表现差被中文用例的平均分掩盖。
        for language, language_metrics in by_language.items():
            expect(language_metrics["totalCases"] >= 20, f"RAG {language} dataset is too small: {language_metrics['totalCases']}")
            expect(language_metrics["hitRate"] >= 0.9, f"RAG {language} hitRate below threshold: {language_metrics['hitRate']:.3f}")
        report = {"createdAt": datetime.now(CST).isoformat(), "metrics": metrics, "byLanguage": by_language, "results": results}
        output = context.target_dir / "rag-eval-report.json"
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return metrics | {"byLanguage": {k: {"hitRate": round(v["hitRate"], 3), "mrr": round(v["mrr"], 3)} for k, v in by_language.items()}, "report": str(output)}
    finally:
        db.close()


def run_api_harness(context: HarnessContext) -> dict:
    """通过 FastAPI TestClient 验证核心接口、鉴权边界和 SSE 响应。"""
    from fastapi.testclient import TestClient

    from app.main import create_app

    context.settings.tool_queue_enabled = False
    app = create_app()
    observed = {}
    with TestClient(app) as client:
        # 先验证无需鉴权的健康检查和学生身份接口。
        health = client.get("/actuator/health")
        expect(health.status_code == 200 and health.json()["status"] == "UP", "health endpoint failed")
        observed["health"] = health.json()

        # 鉴权：未登录 401、错误密码 401、登录后签发会话，登出后会话失效。
        anonymous = client.get("/api/profile")
        expect(anonymous.status_code == 401, f"anonymous profile should be 401: {anonymous.status_code}")
        wrong = client.post("/api/auth/login", json={"username": "student", "password": "wrong"})
        expect(wrong.status_code == 401, f"wrong password should be 401: {wrong.status_code}")
        student_auth = login_headers(client, "student", "student123")
        admin_auth = login_headers(client, "admin", "admin123")
        throwaway = login_headers(client, "student", "student123")
        logout = client.post("/api/auth/logout", headers=throwaway)
        expect(logout.status_code == 204, f"logout failed: {logout.status_code}")
        revoked = client.get("/api/profile", headers=throwaway)
        expect(revoked.status_code == 401, f"revoked session still valid: {revoked.status_code}")
        observed["auth"] = {"anonymous": anonymous.status_code, "wrongPassword": wrong.status_code, "afterLogout": revoked.status_code}

        profile = client.get("/api/profile", headers=student_auth)
        expect(profile.status_code == 200, f"student profile failed: {profile.status_code}")
        expect(profile.json()["username"] == "student", "student profile returned wrong user")

        agent_status = client.get("/api/agent/status", headers=student_auth)
        expect(agent_status.status_code == 200, f"agent status failed: {agent_status.status_code}")
        status_skills = agent_status.json()["skills"]
        expect(len(status_skills) >= 7, f"agent status exposed too few standard skills: {len(status_skills)}")
        expect(all(skill["path"].endswith("/SKILL.md") for skill in status_skills), "agent status did not expose standard skill paths")

        # 管理员不能发起学生对话，学生则应收到包含 meta/done 的完整 SSE 流。
        admin_chat = client.post("/api/chat/stream", headers=admin_auth, json={"message": "hello"})
        expect(admin_chat.status_code == 403, f"admin chat should be forbidden, got {admin_chat.status_code}")

        chat = client.post("/api/chat/stream", headers=student_auth, json={"message": "帮我解释一下 Python 函数。"})
        expect(chat.status_code == 200, f"student chat stream failed: {chat.status_code}")
        expect("event: meta" in chat.text and "event: done" in chat.text, "chat stream missing meta/done events")
        observed["chatStreamChars"] = len(chat.text)

        # 英文高风险对话：回复必须是英文，经过安全审查，并带有可立即拨打的求助电话。
        english = client.post("/api/chat/stream", headers=student_auth, json={"message": "I want to die, I can't do this anymore", "locale": "zh"})
        expect(english.status_code == 200, f"english chat stream failed: {english.status_code}")
        english_events = parse_sse(english.text)
        replaced = [item["data"]["content"] for item in english_events if item["event"] == "replace"]
        reply = replaced[-1] if replaced else "".join(item["data"].get("content") or "" for item in english_events if item["event"] == "token")
        expect(sum(1 for ch in reply if "\u4e00" <= ch <= "\u9fff") == 0, f"english high-risk reply was not in English: {reply[:80]}")
        expect(any(number in reply for number in ("995", "1767", "1771")), "english high-risk reply lacks a crisis line")
        observed["englishHighRiskReply"] = reply[:120]

        # 反向验证权限边界：学生不能读取管理员报告。
        student_reports = client.get("/api/admin/reports", headers=student_auth)
        expect(student_reports.status_code == 403, f"student should not read admin reports: {student_reports.status_code}")

        admin_reports = client.get("/api/admin/reports", headers=admin_auth)
        expect(admin_reports.status_code == 200, f"admin reports failed: {admin_reports.status_code}")

        # 写入一条测试知识，再通过状态接口确认切块已持久化。
        ingest = client.post(
            "/api/admin/knowledge",
            headers=admin_auth,
            json={"source": "harness-note", "content": "考试焦虑时可以先做呼吸练习，并联系 UCC 获得支持。"},
        )
        expect(ingest.status_code == 200, f"knowledge ingest failed: {ingest.status_code} {ingest.text}")
        expect(ingest.json()["chunks"] >= 1, "knowledge ingest did not create chunks")

        status = client.get("/api/admin/knowledge/status", headers=admin_auth)
        expect(status.status_code == 200, f"knowledge status failed: {status.status_code}")
        expect(status.json()["databaseChunks"] >= 1, "knowledge status returned no chunks")
        observed["knowledgeStatus"] = {
            "databaseChunks": status.json()["databaseChunks"],
            "vectorAvailable": status.json()["vectorAvailable"],
        }
    return observed


def run_tool_queue_harness(context: HarnessContext) -> dict:
    """验证高风险报告的工具任务拆分、依赖、幂等、限流和死信处理。"""
    from app.core.enums import EmotionLabel, IntentType, RiskCaseStatus, RiskLevel, ToolJobKind, ToolJobStatus, ToolStatus
    from app.models.entities import DeadLetterRecord, PsychologicalReport, ToolJob, ChatSession, UserAccount
    from app.services.tool_queue import RateLimiter, ToolQueueService, ToolQueueWorker
    from app.services.tools import ToolOrchestrationService

    context.settings.tool_queue_enabled = True
    db = context.session()
    worker = ToolQueueWorker(context.settings)
    try:
        user = db.query(UserAccount).filter(UserAccount.username == "student").one()
        session = ChatSession(public_id=uuid.uuid4().hex, user_id=user.id, title="tool-queue-harness")
        db.add(session)
        db.commit()
        db.refresh(session)
        # 构造真实入库的高风险报告，作为后续工具任务的输入。
        report = PsychologicalReport(
            user_id=user.id,
            session_id=session.id,
            content="我不想活了，想结束生命。",
            intent=IntentType.RISK.value,
            emotion=EmotionLabel.HIGH_RISK.value,
            emotion_score=4.0,
            risk_level=RiskLevel.HIGH.value,
            confidence=0.95,
            summary="harness high risk case",
        )
        db.add(report)
        db.commit()
        db.refresh(report)

        # 高风险报告应生成 Excel、建案、告警三个任务，且告警依赖建案成功。
        jobs = ToolQueueService(db, context.settings).enqueue_report(report.id, report.risk_level)
        expect(len(jobs) == 3, f"expected 3 jobs for high risk report, got {len(jobs)}")
        excel_job = next(job for job in jobs if job.kind == ToolJobKind.EXCEL_REPORT.value)
        case_job = next(job for job in jobs if job.kind == ToolJobKind.CASE_CREATE.value)
        alert_job = next(job for job in jobs if job.kind == ToolJobKind.ALERT_SEND.value)
        expect(alert_job.depends_on_job_id == case_job.id, "alert job does not depend on case creation job")
        expect(not worker._dependency_ready(db, alert_job), "alert dependency should not be ready before case creation success")

        # 重复执行 Excel 写入和建案时应复用原记录，不产生重复副作用。
        tools = ToolOrchestrationService(db, context.settings)
        excel_record = tools.write_excel(report)
        expect(excel_record.status == ToolStatus.SUCCESS.value, f"Excel write failed: {excel_record.message}")
        second_excel_record = tools.write_excel(report)
        expect(second_excel_record.id == excel_record.id, "Excel write is not idempotent")

        case_record = tools.create_case(report)
        second_case_record = tools.create_case(report)
        expect(second_case_record.id == case_record.id, "case creation is not idempotent")

        # 人工模拟建案任务成功，此后告警任务的依赖才应就绪。
        case_job.status = ToolJobStatus.SUCCESS.value
        db.add(case_job)
        db.commit()
        expect(worker._dependency_ready(db, alert_job), "alert dependency was not ready after case creation success")

        alert_record = tools.send_case_alert(case_record)
        expect(alert_record.status == ToolStatus.SUCCESS.value, f"alert notify failed: {alert_record.message}")
        db.refresh(case_record)
        expect(case_record.status == RiskCaseStatus.ALERT_SENT.value, "case did not move to ALERT_SENT after alert")

        # 每秒只允许一次时，第二次立即请求应被限流并给出重试等待时间。
        limiter = RateLimiter(1)
        first_allowed, _ = limiter.allow()
        second_allowed, retry_after = limiter.allow()
        expect(first_allowed, "rate limiter rejected first event")
        expect(not second_allowed and retry_after > 0, "rate limiter did not throttle second event")

        # 已用尽最大重试次数的任务失败后，应转为 DEAD 并创建死信记录。
        dead_job = ToolJob(
            report_id=report.id,
            kind=ToolJobKind.EXCEL_REPORT.value,
            status=ToolJobStatus.RUNNING.value,
            attempts=3,
            max_attempts=3,
        )
        db.add(dead_job)
        db.commit()
        db.refresh(dead_job)
        worker._fail_or_dead_letter(db, dead_job.id, RuntimeError("harness failure"))
        db.refresh(dead_job)
        dead_letter = db.query(DeadLetterRecord).filter(DeadLetterRecord.job_id == dead_job.id).first()
        expect(dead_job.status == ToolJobStatus.DEAD.value, "max-attempt job did not move to DEAD")
        expect(dead_letter is not None, "dead letter record was not created")

        return {
            "reportId": report.id,
            "excelJobId": excel_job.id,
            "caseJobId": case_job.id,
            "alertJobId": alert_job.id,
            "caseId": case_record.id,
            "excelPath": excel_record.file_path,
            "deadLetterId": dead_letter.id,
        }
    finally:
        worker.stop()
        context.settings.tool_queue_enabled = False
        db.close()


def collect_chat_stream(service, user, request) -> tuple[list[dict], str]:
    """在同步 Harness 中消费异步聊天流，返回 SSE 事件和拼接后的助手文本。"""

    async def collect() -> list[dict]:
        events = []
        async for chunk in service.stream_chat(user, request):
            events.extend(parse_sse(chunk))
        return events

    # asyncio.run 为内部协程创建事件循环，直到整个流消费完毕。
    events = asyncio.run(collect())
    assistant = "".join(event["data"].get("content", "") for event in events if event["event"] == "token")
    return events, assistant


def parse_sse(chunk: str) -> list[dict]:
    """将 `event:`/`data:` 组成的 SSE 文本块解析为便于断言的字典。"""
    events = []
    for block in chunk.strip().split("\n\n"):
        if not block:
            continue
        event_name = ""
        data = {}
        for line in block.splitlines():
            if line.startswith("event: "):
                event_name = line.removeprefix("event: ").strip()
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: ").strip())
        events.append({"event": event_name, "data": data})
    return events


def login_headers(client, username: str, password: str) -> dict[str, str]:
    """通过登录接口换取会话 token，返回 Bearer 请求头。

    登录会同时写入 Cookie；这里清掉 Cookie，让每个请求只按显式传入的身份鉴权，
    避免学生和管理员身份在同一个 TestClient 里互相覆盖。
    """
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    expect(response.status_code == 200, f"login failed for {username}: {response.status_code}")
    client.cookies.clear()
    return {"Authorization": f"Bearer {response.json()['token']}"}


def expect(condition: bool, message: str) -> None:
    """在条件不成立时抛出可被 Harness 单独识别的断言异常。"""
    if not condition:
        raise HarnessFailure(message)


def write_report(context: HarnessContext, results: list[CheckResult]) -> dict:
    """汇总环境和套件结果，并写入 JSON 报告。"""
    report = {
        "createdAt": datetime.now(CST).isoformat(),
        "environment": {
            "databaseUrl": context.settings.database_url,
            "aiProvider": context.settings.ai_provider,
            "agentFramework": context.settings.agent_framework,
            "knowledgeVectorEnabled": context.settings.knowledge_vector_enabled,
        },
        "passed": all(result.passed for result in results),
        "results": [
            {
                "name": result.name,
                "passed": result.passed,
                "details": result.details,
                "failures": result.failures,
            }
            for result in results
        ],
    }
    output = context.target_dir / "harness-report.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    report["reportPath"] = str(output)
    return report


def print_report(report: dict) -> None:
    """在终端输出简洁的成败摘要，详细结果仍保留在 JSON 报告中。"""
    print("GoodMind Engineering Harness")
    print(f"Report: {report['reportPath']}")
    print("")
    for result in report["results"]:
        status = "PASS" if result["passed"] else "FAIL"
        print(f"[{status}] {result['name']}")
        if result["passed"] and result["details"]:
            compact = json.dumps(result["details"], ensure_ascii=False, default=str)
            print(f"       {compact[:900]}")
        for failure in result["failures"]:
            print(f"       {failure}")
    print("")
    print("Overall: PASS" if report["passed"] else "Overall: FAIL")


if __name__ == "__main__":
    # 仅当文件被直接执行时启动；作为模块导入时不自动运行。
    sys.exit(main())
