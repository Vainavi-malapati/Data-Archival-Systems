"""Administration CLI.

    python -m app.cli ensure-user --email you@example.com --role administrator [--reset-password]

Creates the user if missing (or resets the password with --reset-password) and prints a newly
generated random password ONCE. Passwords are stored only as Argon2id hashes.
"""

from __future__ import annotations

import argparse
import secrets
import sys
import time

from sqlalchemy import select

from app.auth import hash_password, user_by_email
from app.config import get_settings
from app.db.domain import Dataset
from app.db.models import Job, Role, User
from app.db.session import create_db_engine, create_session_factory
from app.jobs import queue
from app.services import audit, datasets


def _ensure_demo(sf) -> int:
    with sf() as s, s.begin():
        ds = s.execute(select(Dataset).where(Dataset.is_demo.is_(True))).scalar_one_or_none()
        if ds is not None:
            print(f"Demo dataset already loaded: {ds.name}. Not modified.")
            return 0
        job_id = queue.enqueue(
            s, "dataset.generate_demo", {"seed": 20261212, "num_objects": 300, "days": 180, "train": True}, priority=5
        )
    print("Generating synthetic demo dataset, training the model and generating recommendations (worker)...")
    for _ in range(300):
        time.sleep(2)
        with sf() as s:
            job = s.get(Job, job_id)
            if job.status in ("succeeded", "dead", "cancelled"):
                break
    if job.status != "succeeded":
        print(f"Demo generation {job.status}: {job.last_error}")
        return 1
    r = job.result
    print(f"Generated {r['objects']} objects, {r['events']} events; model {r['model']['version']}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("ensure-user")
    e.add_argument("--email", required=True)
    e.add_argument("--role", choices=["administrator", "viewer"], default="viewer")
    e.add_argument("--name", default=None)
    e.add_argument("--reset-password", action="store_true")
    sub.add_parser("ensure-demo-data", help="queue demo generation for the worker if no demo dataset exists")
    sub.add_parser("reset-demo-data", help="delete only demonstration datasets")
    args = p.parse_args(argv)

    settings = get_settings()
    engine = create_db_engine(settings.database_url.get_secret_value())
    sf = create_session_factory(engine)
    if args.cmd == "ensure-demo-data":
        return _ensure_demo(sf)
    if args.cmd == "reset-demo-data":
        with sf() as s, s.begin():
            print(datasets.reset_demo_data(s, actor="app.cli"))
        return 0
    email = args.email.strip().lower()
    with sf() as s, s.begin():
        role_id = s.execute(select(Role.id).where(Role.name == args.role)).scalar_one()
        user = user_by_email(s, email)
        password = None
        if user is None:
            password = secrets.token_urlsafe(12)
            user = User(
                email=email,
                display_name=args.name or email.split("@")[0],
                role_id=role_id,
                auth_provider="local",
                password_hash=hash_password(password),
                approved=True,
            )
            s.add(user)
            action = "user.created"
        else:
            user.role_id = role_id
            user.is_active = True
            user.approved = True
            action = "user.updated"
            if args.reset_password:
                password = secrets.token_urlsafe(12)
                user.password_hash = hash_password(password)
                action = "user.password_reset"
        s.flush()
        audit.record(
            s,
            action=action,
            outcome="success",
            actor_type="system",
            actor_label="app.cli",
            target_type="user",
            target_id=str(user.id),
            details={"email": email, "role": args.role},
        )
    engine.dispose()
    if password:
        print(f"{email} ({args.role}) password: {password}")
        print("Store it safely; it is shown only once. Re-run with --reset-password to replace it.")
    else:
        print(f"{email} ({args.role}) already exists; password unchanged (use --reset-password).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
