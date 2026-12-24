from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models import Notification
from services.notification_service import (
    get_unread_count,
    mark_all_read,
    mark_notification_read,
)

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@notifications_bp.route("/")
@login_required
def list_notifications():
    items = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    unread_count = get_unread_count(current_user.id)
    return render_template(
        "notifications.html",
        notifications=items,
        unread_count=unread_count,
    )


@notifications_bp.route("/api/summary")
@login_required
def api_summary():
    unread_count = get_unread_count(current_user.id)
    recent = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(6)
        .all()
    )
    return jsonify(
        {
            "unread_count": unread_count,
            "items": [
                {
                    "id": n.id,
                    "title": n.title,
                    "message": n.message,
                    "category": n.category,
                    "link": n.link,
                    "is_read": n.is_read,
                    "created_at": n.created_at.strftime("%d %b %Y, %I:%M %p") if n.created_at else "",
                }
                for n in recent
            ],
        }
    )


@notifications_bp.route("/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_read(notification_id: int):
    ok = mark_notification_read(notification_id, current_user.id)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
        return jsonify({"ok": ok, "unread_count": get_unread_count(current_user.id)})
    if ok:
        flash("Notification marked as read.", "success")
    return redirect(request.referrer or url_for("notifications.list_notifications"))


@notifications_bp.route("/read-all", methods=["POST"])
@login_required
def read_all():
    count = mark_all_read(current_user.id)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
        return jsonify({"ok": True, "marked": count, "unread_count": 0})
    flash(f"Marked {count} notification(s) as read.", "success")
    return redirect(request.referrer or url_for("notifications.list_notifications"))
