from app.core.bootstrap import create_schema
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.entities import PsychologicalReport
from app.services.tools import ToolOrchestrationService

try:
    # mcp 2.x 把 FastMCP 更名为 MCPServer，装饰器和 stdio run() 用法不变。
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    try:
        from mcp.server.fastmcp import FastMCP
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("请先安装 requirements.txt 中的 mcp 依赖") from exc


mcp = FastMCP("goodmind-python-tools")


@mcp.tool()
def goodmind_excel_report(report_id: int) -> str:
    """Write one psychological risk report into the GoodMind Excel ledger."""
    create_schema()
    db = SessionLocal()
    try:
        report = db.get(PsychologicalReport, report_id)
        if report is None:
            return f"report {report_id} not found"
        record = ToolOrchestrationService(db, get_settings()).write_excel(report)
        return f"success: {record.file_path}"
    finally:
        db.close()


@mcp.tool()
def goodmind_case_create(report_id: int) -> str:
    """Create or return the active GoodMind risk case for one psychological report."""
    create_schema()
    db = SessionLocal()
    try:
        report = db.get(PsychologicalReport, report_id)
        if report is None:
            return f"report {report_id} not found"
        case = ToolOrchestrationService(db, get_settings()).create_case(report)
        return f"success: caseId={case.id}, reportId={case.report_id}, status={case.status}"
    finally:
        db.close()


@mcp.tool()
def goodmind_case_follow_up(case_id: int, actor: str, note: str) -> str:
    """Record a staff follow-up on a GoodMind risk case; the first one marks the case as followed up."""
    create_schema()
    db = SessionLocal()
    try:
        case = ToolOrchestrationService(db, get_settings()).follow_up(case_id, actor, note)
        return f"success: caseId={case.id}, status={case.status}, followedUpBy={case.acknowledged_by}"
    except (LookupError, ValueError) as exc:
        return str(exc)
    finally:
        db.close()


if __name__ == "__main__":
    mcp.run()
