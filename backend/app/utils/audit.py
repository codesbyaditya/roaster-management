import json
from typing import Any
from sqlalchemy.orm import Session

from app.models import AuditLog


def record_audit(
    db: Session,
    entity_type: str,
    action: str,
    summary: str,
    entity_id: int | None = None,
    actor: str = "Operations Manager",
    previous_value: str | None = None,
    new_value: str | None = None,
    reason: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    log = AuditLog(
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        actor=actor,
        summary=summary,
        previous_value=previous_value,
        new_value=new_value,
        reason=reason,
        details=json.dumps(details) if details else None,
    )
    db.add(log)
    return log
