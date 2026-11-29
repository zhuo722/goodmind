from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.agents.factory import agent_framework_status
from app.agents.event_driven_runtime import EventDrivenAgentRuntimeService
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import current_user, require_admin, session_token_from
from app.models.entities import UserAccount
from app.schemas.dtos import CaseFollowUpRequest, KnowledgeIngestRequest, KnowledgeIngestResponse, ChatRequest, LoginRequest, authority
from app.services.auth import AuthService, GuestAccessDisabled, InvalidCredentials, TooManyAttempts, WrongAudience, is_guest
from app.services.chat import ChatService
from app.services.rate_limit import get_chat_limiter
from app.services.knowledge import KnowledgeService
from app.services.report import ReportService
from app.services.skills import GoodMindSkillLibrary
from app.services.tools import ToolOrchestrationService

router = APIRouter()


@router.get("/actuator/health")
def health():
    return {"status": "UP"}


def _profile(user: UserAccount) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "displayName": user.display_name,
        "roles": [authority(role) for role in user.roles],
        "guest": is_guest(user),
    }


def _client(request: Request) -> str:
    # 托管平台在反向代理之后，客户端地址取 X-Forwarded-For 的第一段。这一段可以被客户端伪造，
    # 所以只用于"尽力而为"的单客户端限流；真正的上限是全站总量（访客创建数、每日聊天数）。
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.auth_cookie_name,
        token,
        max_age=settings.auth_session_ttl_hours * 3600,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path="/",
    )


@router.post("/api/auth/login")
def login(body: LoginRequest, request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    """校验凭据，签发服务端会话，并写入 HttpOnly Cookie；响应体同时返回 token 供脚本使用。"""
    settings = get_settings()
    try:
        user, token = AuthService(db, settings).login(body.username, body.password, _client(request), body.audience)
    except TooManyAttempts as exc:
        raise HTTPException(429, str(exc), headers={"Retry-After": str(exc.retry_after)}) from exc
    except InvalidCredentials as exc:
        raise HTTPException(401, "Incorrect username or password") from exc
    except WrongAudience as exc:
        raise HTTPException(403, "This account can't sign in here") from exc
    _set_session_cookie(response, token)
    return {**_profile(user), "token": token}


@router.post("/api/auth/guest")
def guest(request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    """免登录体验：为这位访客创建独立的临时学生账号，并写入会话 Cookie。"""
    try:
        user, token = AuthService(db, get_settings()).start_guest(_client(request))
    except GuestAccessDisabled as exc:
        raise HTTPException(404, "Guest access is turned off") from exc
    except TooManyAttempts as exc:
        raise HTTPException(429, "Too many guest sessions", headers={"Retry-After": str(exc.retry_after)}) from exc
    _set_session_cookie(response, token)
    return _profile(user)


@router.post("/api/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    """吊销当前会话并清除 Cookie；未登录时也返回 204，便于前端无条件调用。"""
    settings = get_settings()
    token = session_token_from(request)
    if token:
        AuthService(db, settings).revoke(token)
    response.delete_cookie(settings.auth_cookie_name, path="/")
    response.status_code = 204
    return response


@router.get("/api/profile")
def profile(user: Annotated[UserAccount, Depends(current_user)]):
    return _profile(user)

# 注册一个 POST 接口
@router.post("/api/chat/stream")
async def chat_stream(
    request: ChatRequest, # fastapi自动 1.读取 JSON 2.校验必填字段+校验字段类型 3.转换成 Python 对象
    user: Annotated[UserAccount, Depends(current_user)], # orm对象
    db: Annotated[Session, Depends(get_db)], # 参数 db 是一个 SQLAlchemy Session，它不需要调用接口的人传入，而是由 FastAPI 调用 get_db() 自动提供。Annotated 是 Python 的类型标注工具，可以在一个类型上附加额外信息。
):
    if "ROLE_ADMIN" in user.roles:
        raise HTTPException(403, "管理员账号只能查看后台记录，不能发起学生对话。")
    settings = get_settings()
    try:
        get_chat_limiter(settings).hit(f"user:{user.id}")
    except TooManyAttempts as exc:
        raise HTTPException(429, "Too many messages", headers={"Retry-After": str(exc.retry_after)}) from exc
    service = ChatService(db, settings)
    return StreamingResponse(
        service.stream_chat(user, request),
        media_type="text/event-stream",
        # no-transform：禁止中间层（Next.js 的 gzip、CDN）压缩或缓冲 SSE，否则事件会攒到结束才一起送达；
        # X-Accel-Buffering：同样关闭 Nginx 的响应缓冲。
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/api/agent/status")
def agent_status(user: Annotated[UserAccount, Depends(current_user)]):
    settings = get_settings()
    provider = settings.ai_provider.lower()
    model = settings.openai_model if provider == "openai" else "mock"
    framework = agent_framework_status(settings)
    return {
        "provider": provider,
        "model": model,
        "realModelEnabled": provider == "openai",
        "agentFramework": framework,
        "agents": [
            {"name": "CoordinatorAgent", "status": "READY", "description": "维护任务板、预算、安全门槛、冲突仲裁和最终采纳"},
            {"name": "UnderstandingAgent", "status": "READY", "description": "独立理解用户输入，发布 intent artifact"},
            {"name": "SafetyAgent", "status": "READY", "description": "独立风险评估、SAFETY_OVERRIDE 和候选回复安全审查"},
            {"name": "ContextAgent", "status": "READY", "description": "独立记忆视图、RAG 检索和 skill 上下文聚合"},
            {"name": "ResponseAgent", "status": "READY", "description": "根据黑板 artifact 发布候选回复方案"},
        ],
        "skills": GoodMindSkillLibrary.status_items(),
        "runtimeHarness": {
            "name": "GoodMindAgentHarness",
            "status": "READY",
            "description": "统一管理单轮 Agent run 的输入脱敏、上下文注入、风险报告、工具计划和 trace 输出",
        },
        "loop": {
            "type": "event-driven-multi-agent",
            "maxSteps": EventDrivenAgentRuntimeService.max_steps,
            "scheduler": "claim-based-actor-runtime",
        },
        "collaboration": {
            "scheduler": "claim-based",
            "state": "append-only-blackboard",
            "messageBus": "per-agent inbox over shared mailbox",
            "fixedWorkflow": False,
            "agentIsolation": {
                "prompt": "per-agent system prompt",
                "memory": "per-agent private Redis key",
                "model": "per-agent model profile",
                "tools": "per-agent tool permissions",
            },
        },
    }


@router.get("/api/reports/me")
def my_reports(user: Annotated[UserAccount, Depends(current_user)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).latest_reports(user.id)


@router.get("/api/admin/reports")
def admin_reports(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).latest_reports()


@router.get("/api/admin/excel-records")
def admin_excel(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).excel_records()


@router.get("/api/admin/cases")
def admin_cases(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).risk_cases()


@router.get("/api/admin/cases/{case_id}/notes")
def admin_case_notes(case_id: int, _: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).case_notes(case_id)


@router.post("/api/admin/cases/{case_id}/follow-ups")
def admin_case_follow_up(
    case_id: int,
    body: CaseFollowUpRequest,
    staff: Annotated[UserAccount, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    """记录一次跟进；跟进人取当前登录的工作人员，不由前端传入。"""
    try:
        case = ToolOrchestrationService(db, get_settings()).follow_up(case_id, staff.display_name or staff.username, body.note)
    except LookupError as exc:
        raise HTTPException(404, "Case not found") from exc
    except ValueError as exc:
        raise HTTPException(422, "Follow-up note cannot be empty") from exc
    return ReportService.risk_case_response(case)


@router.get("/api/admin/tool-jobs")
def admin_tool_jobs(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).tool_jobs()


@router.get("/api/admin/dead-letters")
def admin_dead_letters(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).dead_letters()


@router.get("/api/admin/agent-traces")
def admin_agent_traces(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).agent_run_traces()


@router.get("/api/admin/tool-audits")
def admin_tool_audits(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).tool_audits()


@router.get("/api/admin/conversations/{session_id}")
def admin_conversation(session_id: str, _: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    try:
        return ReportService(db).conversation(session_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/api/admin/knowledge")
def ingest_knowledge(
    request: KnowledgeIngestRequest,
    _: Annotated[UserAccount, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    chunks = KnowledgeService(db, get_settings()).ingest(request.source, request.content)
    return KnowledgeIngestResponse(source=request.source, chunks=chunks)


@router.get("/api/admin/knowledge/status")
def knowledge_status(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return KnowledgeService(db, get_settings()).status()


@router.post("/api/admin/knowledge/rebuild-vector")
def rebuild_knowledge_vector(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    try:
        indexed = KnowledgeService(db, get_settings()).rebuild_vector_index()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"indexedChunks": indexed}


@router.post("/api/admin/knowledge/backup")
def backup_knowledge_vector(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    try:
        snapshot = KnowledgeService(db, get_settings()).backup_vector_index()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"snapshot": snapshot}


@router.post("/api/admin/knowledge/file")
async def ingest_file(
    _: Annotated[UserAccount, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
):
    chunks = KnowledgeService(db, get_settings()).ingest_file(file.filename or "uploaded-file", await file.read())
    return KnowledgeIngestResponse(source=file.filename or "uploaded-file", chunks=chunks)
