from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import SessionLocal
from app.core.enums import RiskLevel, ToolJobKind, ToolJobStatus, ToolStatus
from app.models.entities import DeadLetterRecord, PsychologicalReport, ToolJob
from app.services.tool_governance import ToolGovernanceService, ToolPolicyRegistry
from app.services.tools import ToolOrchestrationService


logger = logging.getLogger(__name__)


class ToolBlocked(RuntimeError):
    """工具策略不允许这次调用（例如 LOW 风险报告请求建立个案）。重试没有意义，直接进死信。"""


class ToolQueueService:
    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings

    def enqueue_report(self, report_id: int, risk_level: str | None) -> list[ToolJob]:
        excel_job = self._find_or_create(ToolJobKind.EXCEL_REPORT.value, report_id)
        jobs = [excel_job]
        # 中高风险报告进入工作台的风险个案，由后台工作人员在工作台里跟进；不对外发通知。
        if risk_level in {RiskLevel.MEDIUM.value, RiskLevel.HIGH.value}:
            jobs.append(self._find_or_create(ToolJobKind.CASE_CREATE.value, report_id))
        self.db.commit()
        return jobs

    def _find_or_create(self, kind: str, report_id: int) -> ToolJob:
        existing = (
            self.db.query(ToolJob)
            .filter(ToolJob.report_id == report_id, ToolJob.kind == kind)
            .filter(ToolJob.status.in_([ToolJobStatus.PENDING.value, ToolJobStatus.RUNNING.value, ToolJobStatus.SUCCESS.value]))
            .first()
        )
        if existing is not None:
            return existing
        job = ToolJob(
            report_id=report_id,
            kind=kind,
            status=ToolJobStatus.PENDING.value,
            attempts=0,
            max_attempts=self.settings.tool_queue_max_attempts,
            run_after=datetime.utcnow(),
            last_error="",
        )
        self.db.add(job)
        self.db.flush()
        return job


class ToolQueueWorker:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.stop_event = threading.Event()
        self.dispatcher: threading.Thread | None = None
        self.executor = ThreadPoolExecutor(
            max_workers=max(1, settings.tool_queue_excel_workers),
            thread_name_prefix="goodmind-tools",
        )

    def start(self) -> None:
        if not self.settings.tool_queue_enabled or self.dispatcher is not None:
            return
        self._recover_running_jobs()
        self.dispatcher = threading.Thread(target=self._loop, name="goodmind-tool-dispatcher", daemon=True)
        self.dispatcher.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.dispatcher is not None:
            self.dispatcher.join(timeout=5)
        self.executor.shutdown(wait=False, cancel_futures=True)

    def _loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                self._dispatch_once()
            except Exception:
                logger.exception("Tool queue dispatch failed")
            self.stop_event.wait(self.settings.tool_queue_poll_interval_seconds)

    def _dispatch_once(self) -> None:
        db = SessionLocal()
        try:
            now = datetime.utcnow()
            jobs = (
                db.query(ToolJob)
                .filter(ToolJob.status == ToolJobStatus.PENDING.value, ToolJob.run_after <= now)
                .order_by(ToolJob.created_at.asc())
                .limit(self.settings.tool_queue_batch_size)
                .all()
            )
            for job in jobs:
                job.status = ToolJobStatus.RUNNING.value
                job.updated_at = datetime.utcnow()
                db.add(job)
                db.commit()
                self.executor.submit(self._run_job, job.id)
        finally:
            db.close()

    def _run_job(self, job_id: int) -> None:
        db = SessionLocal()
        try:
            job = db.get(ToolJob, job_id)
            if job is None or job.status != ToolJobStatus.RUNNING.value:
                return
            # 先看策略：不允许的调用（例如 LOW 风险报告请求建立个案）立刻拦下，不重试。
            report = db.get(PsychologicalReport, job.report_id)
            allowed, reason, _ = ToolPolicyRegistry.authorize(job.kind, report)
            if not allowed:
                ToolGovernanceService(db).start_job(job, report)  # 写入 BLOCKED 审计记录
                raise ToolBlocked(reason)
            job.attempts += 1
            job.updated_at = datetime.utcnow()
            db.add(job)
            db.commit()
            self._execute(db, job)
            job.status = ToolJobStatus.SUCCESS.value
            job.last_error = ""
            job.updated_at = datetime.utcnow()
            db.add(job)
            db.commit()
        except ToolBlocked as exc:
            try:
                self._dead_letter_now(db, job_id, exc)
            except Exception:
                logger.exception("Failed to record blocked tool job")
        except Exception as exc:
            try:
                self._fail_or_dead_letter(db, job_id, exc)
            except Exception:
                logger.exception("Failed to record tool job failure")
        finally:
            db.close()

    def _execute(self, db: Session, job: ToolJob) -> None:
        """先按工具策略授权并写审计记录，再执行；执行结果回写到同一条审计记录。"""
        report = db.get(PsychologicalReport, job.report_id)
        governance = ToolGovernanceService(db)
        audit = governance.start_job(job, report)
        if not audit.allowed:
            raise ToolBlocked(audit.reason)
        try:
            self._run_tool(db, job, report)
        except Exception as exc:
            governance.finish(audit, "FAILED", f"{type(exc).__name__}: {exc}")
            raise
        governance.finish(audit, "SUCCEEDED")

    def _run_tool(self, db: Session, job: ToolJob, report: PsychologicalReport) -> None:
        tools = ToolOrchestrationService(db, self.settings)
        if job.kind == ToolJobKind.EXCEL_REPORT.value:
            record = tools.write_excel(report)
            if record.status != ToolStatus.SUCCESS.value:
                raise RuntimeError(record.message)
            return
        if job.kind == ToolJobKind.CASE_CREATE.value:
            tools.create_case(report)
            return
        raise RuntimeError(f"unknown tool job kind: {job.kind}")

    def _dead_letter_now(self, db: Session, job_id: int, exc: Exception) -> None:
        """被策略拦下的工具调用：不重试，直接标记 DEAD 并写死信。"""
        job = db.get(ToolJob, job_id)
        if job is None:
            return
        job.attempts = max(job.attempts, job.max_attempts)
        self._fail_or_dead_letter(db, job_id, exc)

    def _fail_or_dead_letter(self, db: Session, job_id: int, exc: Exception) -> None:
        job = db.get(ToolJob, job_id)
        if job is None:
            return
        message = f"{type(exc).__name__}: {exc}"
        job.last_error = message
        job.updated_at = datetime.utcnow()
        if job.attempts >= job.max_attempts:
            job.status = ToolJobStatus.DEAD.value
            db.add(
                DeadLetterRecord(
                    job_id=job.id,
                    report_id=job.report_id,
                    kind=job.kind,
                    reason=message,
                    payload=json.dumps(
                        {"reportId": job.report_id, "kind": job.kind, "attempts": job.attempts},
                        ensure_ascii=False,
                    ),
                )
            )
        else:
            job.status = ToolJobStatus.PENDING.value
            job.run_after = datetime.utcnow() + timedelta(seconds=self.settings.tool_queue_retry_delay_seconds * max(1, job.attempts))
        db.add(job)
        db.commit()

    def _recover_running_jobs(self) -> None:
        db = SessionLocal()
        try:
            rows = db.query(ToolJob).filter(ToolJob.status == ToolJobStatus.RUNNING.value).all()
            for job in rows:
                job.status = ToolJobStatus.PENDING.value
                job.last_error = "服务重启后恢复未完成任务"
                job.run_after = datetime.utcnow()
                job.updated_at = datetime.utcnow()
                db.add(job)
            db.commit()
        finally:
            db.close()


_worker: ToolQueueWorker | None = None


def get_tool_queue_worker(settings: Settings) -> ToolQueueWorker:
    global _worker
    if _worker is None:
        _worker = ToolQueueWorker(settings)
    return _worker
