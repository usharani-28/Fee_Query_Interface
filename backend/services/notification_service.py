"""In-app notifications (database backed; no external push/email service)."""
from __future__ import annotations

from typing import Any

from sqlalchemy import func

from backend.database.db_connection import db
from backend.database.models import Notification
from backend.services.serializers import serialize_notification
from backend.utils.errors import ApiError


def create_notification(user_id: int, title: str, message: str, *, category: str = "general",
                        severity: str = "info", related_student_id: int | None = None,
                        commit: bool = True) -> Notification:
    notification = Notification(
        user_id=user_id, title=str(title)[:200], message=str(message), category=str(category)[:30],
        severity=str(severity)[:20], related_student_id=related_student_id, is_read=False,
    )
    db.session.add(notification)
    if commit:
        db.session.commit()
    return notification


def list_notifications(user_id: int, *, unread_only: bool = False, limit: int = 100) -> list[dict[str, Any]]:
    query = db.session.query(Notification).filter(Notification.user_id == user_id)
    if unread_only:
        query = query.filter(Notification.is_read.is_(False))
    rows = query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(max(1, min(limit, 200))).all()
    return [serialize_notification(n) for n in rows]


def unread_count(user_id: int) -> int:
    return int(db.session.query(func.count(Notification.id)).filter(
        Notification.user_id == user_id, Notification.is_read.is_(False)
    ).scalar() or 0)


def mark_read(user_id: int, notification_id: int) -> dict[str, Any]:
    notification = db.session.get(Notification, notification_id)
    if notification is None or notification.user_id != user_id:
        raise ApiError(404, "Notification not found.", "NOTIFICATION_NOT_FOUND")
    notification.is_read = True
    db.session.commit()
    db.session.refresh(notification)
    return serialize_notification(notification)


def mark_all_read(user_id: int) -> int:
    updated = (
        db.session.query(Notification)
        .filter(Notification.user_id == user_id, Notification.is_read.is_(False))
        .update({Notification.is_read: True}, synchronize_session=False)
    )
    db.session.commit()
    return int(updated or 0)


def notifications_payload(user_id: int) -> dict[str, Any]:
    return {
        "notifications": list_notifications(user_id),
        "unread_count": unread_count(user_id),
        "note": "In-app notifications only. No email or SMS delivery is configured.",
    }


__all__ = [
    "create_notification", "list_notifications", "unread_count", "mark_read", "mark_all_read",
    "notifications_payload",
]
