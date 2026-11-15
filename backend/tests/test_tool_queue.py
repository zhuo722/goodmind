import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import Base
from app.core.enums import RiskLevel, ToolJobKind, ToolJobStatus
from app.models.entities import AlertRecord, DeadLetterRecord, PsychologicalReport, ToolAuditRecord, ToolJob, UserAccount
from app.services.tool_queue import ToolQueueWorker


class ToolGovernanceWiringTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.Session = sessionmaker(bind=engine, autoflush=False)
        self.patch = patch("app.services.tool_queue.SessionLocal", self.Session)
        self.patch.start()
        self.worker = ToolQueueWorker(Settings(alert_email_delivery_mode="log", tool_queue_max_attempts=3))
        with self.Session() as db:
            user = UserAccount(username="s", display_name="S", password_hash="x")
            db.add(user)
            db.commit()
            self.user_id = user.id

    def tearDown(self):
        self.patch.stop()
        self.worker.excel_executor.shutdown(wait=False)
        self.worker.email_executor.shutdown(wait=False)

    def job_for(self, risk: RiskLevel | None, kind: ToolJobKind) -> int:
        with self.Session() as db:
            report_id = 999
            if risk is not None:
                report = PsychologicalReport(
                    user_id=self.user_id, session_id=1, content="x", intent="RISK", emotion="NORMAL",
                    emotion_score=0.0, risk_level=risk.value, confidence=0.9, summary="s",
                )
                db.add(report)
                db.commit()
                report_id = report.id
            job = ToolJob(report_id=report_id, kind=kind.value, status=ToolJobStatus.RUNNING.value, attempts=0, max_attempts=3)
            db.add(job)
            db.commit()
            return job.id

    def test_allowed_job_runs_and_is_audited(self):
        job_id = self.job_for(RiskLevel.MEDIUM, ToolJobKind.CASE_CREATE)
        self.worker._run_job(job_id)

        with self.Session() as db:
            self.assertEqual(db.get(ToolJob, job_id).status, ToolJobStatus.SUCCESS.value)
            audit = db.query(ToolAuditRecord).filter_by(job_id=job_id).one()
            self.assertTrue(audit.allowed)
            self.assertEqual(audit.status, "SUCCEEDED")

    def test_alert_for_low_risk_is_blocked_without_running_or_retrying(self):
        job_id = self.job_for(RiskLevel.LOW, ToolJobKind.ALERT_SEND)
        self.worker._run_job(job_id)

        with self.Session() as db:
            self.assertEqual(db.get(ToolJob, job_id).status, ToolJobStatus.DEAD.value)
            audit = db.query(ToolAuditRecord).filter_by(job_id=job_id).one()
            self.assertFalse(audit.allowed)
            self.assertEqual(audit.status, "BLOCKED")
            self.assertEqual(db.query(DeadLetterRecord).filter_by(job_id=job_id).count(), 1)
            self.assertEqual(db.query(AlertRecord).count(), 0)  # nothing was sent

    def test_missing_report_is_blocked(self):
        job_id = self.job_for(None, ToolJobKind.EXCEL_REPORT)
        self.worker._run_job(job_id)

        with self.Session() as db:
            self.assertEqual(db.get(ToolJob, job_id).status, ToolJobStatus.DEAD.value)
            self.assertEqual(db.query(ToolAuditRecord).filter_by(job_id=job_id).one().status, "BLOCKED")


if __name__ == "__main__":
    unittest.main()
