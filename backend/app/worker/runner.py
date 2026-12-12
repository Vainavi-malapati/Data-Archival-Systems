"""Worker loop: a heartbeat thread plus a job poll loop with graceful shutdown.

The heartbeat runs on its own thread and session so that a long-running job can never
make the worker appear stale. Jobs are claimed one at a time with SKIP LOCKED.
"""

from __future__ import annotations

import logging
import os
import socket
import threading
import time
import uuid
from collections.abc import Mapping

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app import __version__
from app.jobs import queue
from app.jobs.registry import Handler, JobCancelled, JobContext, PermanentJobError
from app.services import audit
from app.worker.heartbeat import upsert_heartbeat

_log = logging.getLogger("archivaliq.worker")
RECLAIM_EVERY_SECONDS = 60.0


class Worker:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        handlers: Mapping[str, Handler],
        heartbeat_interval: float,
        poll_interval: float,
        lock_timeout_seconds: float,
        worker_id: str | None = None,
    ) -> None:
        self._sf = session_factory
        self._handlers = dict(handlers)
        self._hb_interval = heartbeat_interval
        self._poll_interval = poll_interval
        self._lock_timeout = lock_timeout_seconds
        self.hostname = socket.gethostname()
        self.pid = os.getpid()
        self.worker_id = worker_id or f"{self.hostname}:{self.pid}:{uuid.uuid4().hex[:8]}"
        self.jobs_processed = 0
        self._stop = threading.Event()
        self._hb_thread: threading.Thread | None = None
        self._last_reclaim = 0.0
        self._background: list[tuple[float, object]] = []

    # ----------------------------------------------------------------- heartbeat
    def beat(self, status: str = "running") -> bool:
        """Write one heartbeat. Returns False (and logs) if the database is unavailable."""
        try:
            with self._sf() as session, session.begin():
                upsert_heartbeat(
                    session,
                    worker_id=self.worker_id,
                    hostname=self.hostname,
                    pid=self.pid,
                    version=__version__,
                    status=status,
                    jobs_processed=self.jobs_processed,
                )
            return True
        except SQLAlchemyError as exc:
            _log.warning("heartbeat failed", extra={"error_type": type(exc).__name__})
            return False

    def _heartbeat_loop(self) -> None:
        while not self._stop.wait(self._hb_interval):
            self.beat()

    # ----------------------------------------------------------------- jobs
    def run_once(self) -> bool:
        """Claim and execute at most one job. Returns True if a job was processed."""
        now = time.monotonic()
        if now - self._last_reclaim >= RECLAIM_EVERY_SECONDS:
            with self._sf() as session, session.begin():
                reclaimed = queue.reclaim_stale(session, self._lock_timeout)
            if reclaimed:
                _log.warning("reclaimed stale jobs", extra={"count": reclaimed})
            self._last_reclaim = now

        with self._sf() as session, session.begin():
            job = queue.claim_next(session, self.worker_id)
        if job is None:
            return False

        _log.info("job started", extra={"job_id": str(job.id), "job_type": job.job_type})
        handler = self._handlers.get(job.job_type)
        if handler is None:
            with self._sf() as session, session.begin():
                queue.fail(
                    session,
                    job.id,
                    f"no handler registered for job_type {job.job_type!r}",
                    permanent=True,
                )
            _log.error("job has no handler", extra={"job_id": str(job.id), "job_type": job.job_type})
            self.jobs_processed += 1
            return True

        def cancel_check() -> bool:
            with self._sf() as s:
                return queue.is_cancel_requested(s, job.id)

        ctx = JobContext(
            job_id=job.id,
            job_type=job.job_type,
            payload=job.payload,
            attempt=job.attempts,
            session_factory=self._sf,
            is_cancel_requested=cancel_check,
        )
        try:
            result = handler(ctx)
        except JobCancelled:
            with self._sf() as session, session.begin():
                queue.mark_cancelled(session, job.id)
            _log.info("job cancelled", extra={"job_id": str(job.id)})
        except PermanentJobError as exc:
            with self._sf() as session, session.begin():
                queue.fail(session, job.id, f"{type(exc).__name__}: {exc}", permanent=True)
            _log.error("job failed permanently", extra={"job_id": str(job.id)})
        except Exception as exc:  # handlers are isolated: one failing job must not stop the worker
            with self._sf() as session, session.begin():
                status = queue.fail(session, job.id, f"{type(exc).__name__}: {exc}")
            _log.exception("job failed", extra={"job_id": str(job.id), "new_status": status})
        else:
            with self._sf() as session, session.begin():
                queue.complete(session, job.id, result)
            _log.info("job succeeded", extra={"job_id": str(job.id)})
        self.jobs_processed += 1
        return True

    # ----------------------------------------------------------------- lifecycle
    def _audit(self, action: str) -> None:
        try:
            with self._sf() as session, session.begin():
                audit.record(
                    session,
                    action=action,
                    outcome="success",
                    actor_type="worker",
                    actor_label=self.worker_id,
                    target_type="worker",
                    target_id=self.worker_id,
                    details={"version": __version__, "hostname": self.hostname, "pid": self.pid},
                )
        except SQLAlchemyError as exc:
            _log.warning("audit write failed", extra={"action": action, "error_type": type(exc).__name__})

    def _background_loop(self, interval: float, fn) -> None:
        while not self._stop.wait(interval):
            try:
                fn()
            except Exception:  # a background task must never kill the worker
                _log.exception("background task failed", extra={"task": getattr(fn, "__name__", "task")})

    def add_background_task(self, interval: float, fn) -> None:
        """Run fn every `interval` seconds on its own thread (e.g. the live event simulator)."""
        self._background.append((interval, fn))

    def start(self) -> None:
        self.beat("running")
        self._audit("worker.started")
        for interval, fn in getattr(self, "_background", []):
            threading.Thread(
                target=self._background_loop, args=(interval, fn), daemon=True, name=getattr(fn, "__name__", "task")
            ).start()
        self._hb_thread = threading.Thread(target=self._heartbeat_loop, name="heartbeat", daemon=True)
        self._hb_thread.start()
        _log.info(
            "worker started",
            extra={"worker_id": self.worker_id, "handlers": sorted(self._handlers)},
        )

    def run(self) -> None:
        """Run until stop() is called."""
        self.start()
        try:
            while not self._stop.is_set():
                try:
                    processed = self.run_once()
                except SQLAlchemyError as exc:
                    _log.warning("poll failed", extra={"error_type": type(exc).__name__})
                    processed = False
                if not processed:
                    self._stop.wait(self._poll_interval)
        finally:
            self.shutdown()

    def stop(self) -> None:
        self._stop.set()

    def shutdown(self) -> None:
        self._stop.set()
        if self._hb_thread is not None:
            self._hb_thread.join(timeout=self._hb_interval + 5)
            self._hb_thread = None
        self.beat("stopped")
        self._audit("worker.stopped")
        _log.info("worker stopped", extra={"worker_id": self.worker_id})
