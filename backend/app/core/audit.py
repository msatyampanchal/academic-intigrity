import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(
    db: Session,
    action: str,
    *,
    actor_id: uuid.UUID | None = None,
    organisation_id: uuid.UUID | None = None,
    target: tuple[str, uuid.UUID] | None = None,
    ip: str | None = None,
    **details: Any,
) -> None:
    """Record an action in the caller's transaction, so the log and the change commit together.

    `details` must never carry manuscript titles or text.
    """
    db.add(
        AuditLog(
            action=action,
            actor_id=actor_id,
            organisation_id=organisation_id,
            target_type=target[0] if target else None,
            target_id=target[1] if target else None,
            ip_address=ip,
            details=details,
        )
    )
