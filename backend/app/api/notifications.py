from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AppNotification
from app.schemas import MessageResponse, NotificationOut

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(unread_only: bool = False, limit: int = 40, db: Session = Depends(get_db)):
    query = db.query(AppNotification)
    if unread_only:
        query = query.filter(AppNotification.is_read.is_(False))
    return query.order_by(AppNotification.id.desc()).limit(limit).all()


@router.put("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, db: Session = Depends(get_db)):
    n = db.query(AppNotification).filter(AppNotification.id == notification_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    db.refresh(n)
    return n


@router.put("/read-all", response_model=MessageResponse)
def mark_all_read(db: Session = Depends(get_db)):
    db.query(AppNotification).filter(AppNotification.is_read.is_(False)).update(
        {"is_read": True}
    )
    db.commit()
    return MessageResponse(message="All notifications marked as read")
