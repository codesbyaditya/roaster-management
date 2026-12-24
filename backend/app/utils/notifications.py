from sqlalchemy.orm import Session

from app.models import AppNotification


def create_notification(
    db: Session,
    title: str,
    message: str,
    category: str = "roster",
    severity: str = "info",
    entity_type: str | None = None,
    entity_id: int | None = None,
) -> AppNotification:
    notif = AppNotification(
        title=title,
        message=message,
        category=category,
        severity=severity,
        entity_type=entity_type,
        entity_id=entity_id,
        is_read=False,
    )
    db.add(notif)
    return notif
