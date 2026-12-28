"""Operator commands: python -m app.cli <command>"""

import argparse
import getpass
import json
import os
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import new_session
from app.core.permissions import DESCRIPTIONS, ROLES, SUPER_ADMIN
from app.core.security import utcnow
from app.models import Permission, Role
from app.services.auth import active_user_by_email, create_user, roles_by_key


def sync_rbac(db: Session) -> None:
    """Make the database match the catalogue in app/core/permissions.py."""
    existing = {p.key: p for p in db.scalars(select(Permission))}
    for key, description in DESCRIPTIONS.items():
        row = existing.setdefault(key.value, Permission(key=key.value))
        row.description = description
        db.add(row)
    roles = {r.key: r for r in db.scalars(select(Role))}
    for key, (name, scope, permissions) in ROLES.items():
        role = roles.get(key) or Role(key=key)
        role.name, role.scope = name, scope
        role.permissions = [existing[p.value] for p in permissions]
        db.add(role)
    db.flush()
    for key in existing.keys() - {p.value for p in DESCRIPTIONS}:
        db.delete(existing[key])
    db.commit()


def create_admin(db: Session, email: str, name: str, password: str) -> None:
    if len(password) < 12:
        sys.exit("The password must be at least 12 characters.")
    if active_user_by_email(db, email):
        sys.exit("An account with that email already exists.")
    user = create_user(db, email=email, password=password, full_name=name, affiliation=None)
    user.email_verified_at = utcnow()
    user.platform_role = roles_by_key(db, SUPER_ADMIN)[0]
    audit(db, "user.super_admin_created", target=("user", user.id))
    db.commit()
    print(f"Created super administrator {email}. Turn on two-step verification after signing in.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sync-rbac", help="write roles and permissions to the database")
    admin = commands.add_parser("create-admin", help="create a super administrator")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    commands.add_parser("openapi", help="print the OpenAPI document")
    pmc = commands.add_parser("ingest-pmc", help="Add openly licensed PubMed Central articles to the library")
    pmc.add_argument("--ids", nargs="*", default=[], help="Article versions, such as PMC10100000.1")
    pmc.add_argument("--start-after", default="PMC", help="Walk the archive from this id")
    pmc.add_argument("--limit", type=int, default=0, help="How many archive entries to look at")
    index = commands.add_parser("index-meaning", help="Prepare library sources for paraphrase detection")
    index.add_argument("--limit", type=int, default=0, help="Stop after this many sources")
    args = parser.parse_args()

    if args.command == "openapi":
        from app.main import app

        print(json.dumps(app.openapi(), indent=2))
        return
    with new_session() as db:
        if args.command == "sync-rbac":
            sync_rbac(db)
        elif args.command == "ingest-pmc":
            from app.integrations import pmc
            from app.services import sources

            ids = args.ids + (pmc.list_ids(args.start_after, args.limit) if args.limit else [])
            print(json.dumps(sources.ingest_pmc(db, ids)))
        elif args.command == "index-meaning":
            from app.services import meaning

            embed = meaning.embedder()
            if embed is None:
                raise SystemExit("Install the model first: python -m app.integrations.model var/models")
            done = 0
            while (not args.limit or done < args.limit) and meaning.index_next(db, embed):
                done += 1
                if done % 100 == 0:
                    print(f"{done} sources indexed", flush=True)
            print(f"{done} sources indexed. Paraphrase detection covers {meaning.searchable(db)}.")
        else:
            create_admin(db, args.email, args.name, os.environ.get("ADMIN_PASSWORD") or getpass.getpass())


if __name__ == "__main__":
    main()
