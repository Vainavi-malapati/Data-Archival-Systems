"""Job handler contract and the production handler registry.

No job types are registered in spec 01. Later specs register real handlers here
(e.g. dataset import, object sync, recommendation generation, experiment runs).
A queued job whose type has no handler is marked `dead` with an explicit reason.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session, sessionmaker


@dataclass(frozen=True)
class JobContext:
    job_id: uuid.UUID
    job_type: str
    payload: dict[str, Any]
    attempt: int
    session_factory: sessionmaker[Session]
    is_cancel_requested: Callable[[], bool]


Handler = Callable[[JobContext], dict[str, Any] | None]


class PermanentJobError(Exception):
    """Raised by a handler when retrying cannot succeed (e.g. invalid payload)."""


class JobCancelled(Exception):  # noqa: N818  (control-flow signal, not an error)
    """Raised by a handler after observing cancel_requested, to stop cooperatively."""


HANDLERS: Mapping[str, Handler] = {}
