import unittest
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import admin_case_follow_up
from app.core.config import Settings
from app.core.database import Base
from app.core.enums import RiskCaseStatus, RiskLevel, ToolJobKind
from app.models.entities import CaseNote, PsychologicalReport, RiskCase, UserAccount
from app.schemas.dtos import CaseFollowUpRequest
from app.services.tool_queue import ToolQueueService
from app.services.tools import ToolOrchestrationService


class CaseFollowUpTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine, autoflush=False)()
        self.settings = Settings()
        user = UserAccount(username="s", display_name="S", password_hash="x")
        self.db.add(user)
        self.db.commit()
        self.report = PsychologicalReport(
            user_id=user.id, session_id=1, content="x", intent="RISK", emotion="HIGH_RISK",
            emotion_score=4.0, risk_level=RiskLevel.HIGH.value, confidence=0.95, summary="s",
        )
        self.db.add(self.report)
        self.db.commit()
        self.tools = ToolOrchestrationService(self.db, self.settings)

    def tearDown(self):
        self.db.close()

    def test_high_risk_report_queues_ledger_and_case_but_no_notification(self):
        jobs = ToolQueueService(self.db, self.settings).enqueue_report(self.report.id, RiskLevel.HIGH.value)

        self.assertEqual(sorted(job.kind for job in jobs), [ToolJobKind.CASE_CREATE.value, ToolJobKind.EXCEL_REPORT.value])

    def test_new_case_is_open_with_nobody_following_up(self):
        case = self.tools.create_case(self.report)

        self.assertEqual(case.status, RiskCaseStatus.OPEN.value)
        self.assertEqual(case.owner, "")
        self.assertIsNone(case.acknowledged_by)

    def test_first_follow_up_marks_case_and_keeps_first_staff_member(self):
        case = self.tools.create_case(self.report)

        self.tools.follow_up(case.id, "Staff A", "Called the student; safe tonight.")
        case = self.tools.follow_up(case.id, "Staff B", "Student attended UCC.")

        self.assertEqual(case.status, RiskCaseStatus.ACKNOWLEDGED.value)
        self.assertEqual(case.acknowledged_by, "Staff A")
        notes = self.db.query(CaseNote).filter_by(case_id=case.id).order_by(CaseNote.id).all()
        self.assertEqual([(n.actor, n.note) for n in notes], [("Staff A", "Called the student; safe tonight."), ("Staff B", "Student attended UCC.")])

    def test_blank_note_is_rejected_without_changing_the_case(self):
        case = self.tools.create_case(self.report)

        with self.assertRaises(ValueError):
            self.tools.follow_up(case.id, "Staff A", "   ")
        self.db.refresh(case)
        self.assertEqual(case.status, RiskCaseStatus.OPEN.value)
        self.assertEqual(self.db.query(CaseNote).count(), 0)

    def test_route_records_signed_in_staff_as_actor(self):
        case = self.tools.create_case(self.report)
        staff = SimpleNamespace(display_name="Counsellor Lim", username="admin")

        response = admin_case_follow_up(case.id, CaseFollowUpRequest(note="Emailed UCC details."), staff, self.db)

        self.assertEqual(response.status, RiskCaseStatus.ACKNOWLEDGED.value)
        self.assertEqual(response.followedUpBy, "Counsellor Lim")

    def test_route_returns_404_for_unknown_case(self):
        staff = SimpleNamespace(display_name="", username="admin")

        with self.assertRaises(HTTPException) as raised:
            admin_case_follow_up(12345, CaseFollowUpRequest(note="x"), staff, self.db)
        self.assertEqual(raised.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
