"""Worker entry point: `python -m app.worker`."""

from __future__ import annotations

import logging
import signal
import sys

from app.config import ConfigurationError, get_settings
from app.db.session import create_db_engine, create_session_factory
from app.jobs.registry import HANDLERS
from app.observability.logging import configure_logging
from app.worker.runner import Worker

_log = logging.getLogger("archivaliq.worker")


def main() -> int:
    try:
        settings = get_settings()
    except ConfigurationError as exc:
        configure_logging("INFO")
        _log.critical("configuration rejected: %s", exc)
        return 2
    configure_logging(settings.log_level)
    engine = create_db_engine(
        settings.database_url.get_secret_value(),
        connect_timeout=settings.db_connect_timeout_seconds,
    )
    worker = Worker(
        create_session_factory(engine),
        handlers=HANDLERS,
        heartbeat_interval=settings.worker_heartbeat_interval_seconds,
        poll_interval=settings.worker_poll_interval_seconds,
        lock_timeout_seconds=settings.job_lock_timeout_seconds,
    )

    def _handle_signal(_signum: int, _frame: object) -> None:
        worker.stop()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    try:
        worker.run()
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
