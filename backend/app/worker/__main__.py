"""Worker entry point: `python -m app.worker`."""

from __future__ import annotations

import logging
import signal
import sys

import numpy as np

from app.config import ConfigurationError, get_settings
from app.db.session import create_db_engine, create_session_factory
from app.jobs.handlers import HANDLERS
from app.observability.logging import configure_logging
from app.services import events, intelligence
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
    sf = create_session_factory(engine)
    worker = Worker(
        sf,
        handlers=HANDLERS,
        heartbeat_interval=settings.worker_heartbeat_interval_seconds,
        poll_interval=settings.worker_poll_interval_seconds,
        lock_timeout_seconds=settings.job_lock_timeout_seconds,
    )
    rng = np.random.default_rng()

    def simulator_tick() -> None:
        with sf() as s, s.begin():
            events.tick(s, rng)

    def restore_completion() -> None:
        with sf() as s, s.begin():
            intelligence.complete_due_restores(s)

    worker.add_background_task(1.0, simulator_tick)
    worker.add_background_task(5.0, restore_completion)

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
