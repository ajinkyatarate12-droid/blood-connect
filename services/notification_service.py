from extensions import db
from models import AuditLog, Notification, utcnow


def log_audit(
    user_id,
    action: str,
    entity_type: str,
    entity_id=None,
    details: str = "",
    commit: bool = False,
) -> AuditLog:
    """Create an audit log record for traceability."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=(details or "")[:500],
        created_at=utcnow(),
    )
    db.session.add(entry)
    if commit:
        db.session.commit()
    return entry


def create_notification(
    user_id: int,
    title: str,
    message: str,
    category: str = "system",
    link: str = None,
    commit: bool = False,
) -> Notification:
    """Create an in-app notification for a specific user."""
    notif = Notification(
        user_id=user_id,
        title=title[:140],
        message=message[:500],
        category=category,
        link=link,
        is_read=False,
        created_at=utcnow(),
    )
    db.session.add(notif)
    if commit:
        db.session.commit()
    return notif


def get_unread_count(user_id: int) -> int:
    return Notification.query.filter_by(user_id=user_id, is_read=False).count()


def mark_notification_read(notification_id: int, user_id: int) -> bool:
    notif = Notification.query.filter_by(id=notification_id, user_id=user_id).first()
    if not notif:
        return False
    notif.is_read = True
    db.session.commit()
    return True


def mark_all_read(user_id: int) -> int:
    updated = Notification.query.filter_by(user_id=user_id, is_read=False).update(
        {"is_read": True}
    )
    db.session.commit()
    return updated
