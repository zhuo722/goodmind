from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import RiskCaseStatus, ToolStatus
from app.models.entities import CaseNote, ExcelRecord, PsychologicalReport, RiskCase, UserAccount
from app.services.skills import GoodMindSkillLibrary


EXCEL_WRITE_LOCK = threading.Lock()


class ToolOrchestrationService:
    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings

    def write_excel(self, report: PsychologicalReport) -> ExcelRecord:
        existing = (
            self.db.query(ExcelRecord)
            .filter(ExcelRecord.report_id == report.id, ExcelRecord.status == ToolStatus.SUCCESS.value)
            .first()
        )
        if existing is not None:
            return existing
        path = Path(self.settings.excel_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with EXCEL_WRITE_LOCK:
            if path.exists():
                workbook = load_workbook(path)
                sheet = workbook.active
            else:
                workbook = Workbook()
                sheet = workbook.active
                sheet.title = "GoodMind Risk Ledger"
                sheet.append(["reportId", "riskLevel", "emotion", "confidence", "summary", "createdAt"])
            sheet.append([report.id, report.risk_level, report.emotion, report.confidence, report.summary, report.created_at.isoformat()])
            workbook.save(path)
        record = ExcelRecord(report_id=report.id, file_path=str(path), status=ToolStatus.SUCCESS.value, message="Excel 台账已写入")
        self.db.add(record)
        self.db.commit()
        return record

    def create_case(self, report: PsychologicalReport) -> RiskCase:
        existing = self.db.query(RiskCase).filter(RiskCase.report_id == report.id).first()
        if existing is not None:
            return existing
        user = self.db.get(UserAccount, report.user_id)
        case = RiskCase(
            report_id=report.id,
            risk_level=report.risk_level,
            status=RiskCaseStatus.OPEN.value,
            owner="",
            summary=report.summary,
            handoff_summary=GoodMindSkillLibrary.counselor_handoff_summary(report, user),
        )
        self.db.add(case)
        self.db.commit()
        return case

    def follow_up(self, case_id: int, actor: str, note: str) -> RiskCase:
        """工作人员记录一次跟进。第一次跟进同时把个案标记为已跟进，并记下跟进人和时间。"""
        text = note.strip()
        if not text:
            raise ValueError("follow-up note cannot be empty")
        case = self.db.get(RiskCase, case_id)
        if case is None:
            raise LookupError(f"case {case_id} not found")
        actor_name = actor.strip() or "unknown"
        now = datetime.utcnow()
        if case.status != RiskCaseStatus.ACKNOWLEDGED.value:
            case.status = RiskCaseStatus.ACKNOWLEDGED.value
            case.acknowledged_by = actor_name
            case.acknowledged_at = now
            case.owner = actor_name
        case.updated_at = now
        self.db.add(case)
        self.db.add(CaseNote(case_id=case.id, actor=actor_name, note=text))
        self.db.commit()
        self.db.refresh(case)
        return case
