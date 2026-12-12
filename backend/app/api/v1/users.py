"""Administrator user management: list users, approve, change role, deactivate (FR-AUTH-005)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.api.v1.deps import row
from app.auth import require_admin
from app.db.models import Role, User
from app.services import accounts, audit

router = APIRouter(prefix="/users", tags=["users"])
Admin = Annotated[dict, Depends(require_admin)]
FIELDS = (
    "id",
    "email",
    "display_name",
    "auth_provider",
    "is_active",
    "approved",
    "is_guest",
    "created_at",
    "last_login_at",
    "reset_requested_at",
)


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str | None = None
    approved: bool | None = None
    is_active: bool | None = None


@router.get("")
def list_users(request: Request, admin: Admin, status: str = "all") -> dict[str, Any]:
    with request.app.state.session_factory() as s:
        roles = {r.id: r.name for r in s.execute(select(Role)).scalars()}
        q = select(User).order_by(User.approved, User.created_at.desc())
        users = list(s.execute(q).scalars())
    items = [row(u, FIELDS) | {"role": roles[u.role_id]} for u in users]
    if status == "pending":
        items = [u for u in items if not u["approved"] and u["role"] != "administrator"]
    pending = sum(1 for u in items if not u["approved"] and u["role"] != "administrator")
    return {"items": items, "pending": pending}


@router.patch("/{user_id}")
def update_user(user_id: uuid.UUID, body: UserUpdate, request: Request, admin: Admin) -> dict[str, Any]:
    if body.role is not None and body.role not in ("administrator", "viewer"):
        raise HTTPException(status_code=422, detail="role must be administrator or viewer")
    if str(user_id) == admin["id"] and (body.role == "viewer" or body.is_active is False or body.approved is False):
        raise HTTPException(status_code=409, detail="You cannot remove your own administrator access")
    with request.app.state.session_factory() as s, s.begin():
        user = s.get(User, user_id, with_for_update=True)
        if user is None:
            raise HTTPException(status_code=404, detail="user not found")
        roles = {r.name: r.id for r in s.execute(select(Role)).scalars()}
        before = {
            "role": next(k for k, v in roles.items() if v == user.role_id),
            "approved": user.approved,
            "is_active": user.is_active,
        }
        if body.role is not None:
            user.role_id = roles[body.role]
            if body.role == "administrator":
                user.approved = True
        if body.approved is not None:
            user.approved = body.approved
        if body.is_active is not None:
            user.is_active = body.is_active
        after = {
            "role": next(k for k, v in roles.items() if v == user.role_id),
            "approved": user.approved,
            "is_active": user.is_active,
        }
        audit.record(
            s,
            action="user.updated",
            outcome="success",
            actor_type="user",
            actor_label=admin["email"],
            target_type="user",
            target_id=str(user.id),
            details={"email": user.email, "before": before, "after": after},
        )
        return row(user, FIELDS) | {"role": after["role"]}


@router.post("/{user_id}/reset-link")
def create_reset_link(user_id: uuid.UUID, request: Request, admin: Admin) -> dict[str, Any]:
    """Administrator-assisted recovery: a one-time link (30 min) to hand to the user over a trusted channel."""
    with request.app.state.session_factory() as s, s.begin():
        user = s.get(User, user_id)
        if user is None or user.is_guest:
            raise HTTPException(status_code=404, detail="user not found")
        token = accounts.issue_reset_token(s, user, issued_by=admin["email"])
        audit.record(
            s,
            action="user.reset_link_issued",
            outcome="success",
            actor_type="user",
            actor_label=admin["email"],
            target_type="user",
            target_id=str(user.id),
            details={"email": user.email, "expires_minutes": 30},
        )
    return {"path": f"/app/reset.html?token={token}", "expires_minutes": 30, "email": user.email}
