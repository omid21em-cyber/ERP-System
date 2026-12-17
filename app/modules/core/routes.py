from datetime import timedelta
from flask import Blueprint, render_template, jsonify, session
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.auth.models import UserSession
from app.modules.core.services import get_setting, log_audit
from app.utils.jalali import utc_now

core_bp = Blueprint("core", __name__)


@core_bp.route("/")
@login_required
def dashboard():
    return render_template("core/dashboard.html")


@core_bp.route("/session/ping", methods=["POST"])
@login_required
def session_ping():
    """Called only on genuine user interaction (clicks/keypress) to reset Idle Timeout."""
    token = session.get("session_token")
    if not token:
        return jsonify({"valid": False}), 401

    user_session = UserSession.query.filter_by(session_token=token, is_active=True).first()
    if not user_session:
        return jsonify({"valid": False}), 401

    now = utc_now()
    user_session.last_activity_at = now
    db.session.commit()

    remaining_max_seconds = int((user_session.max_expires_at - now).total_seconds())
    return jsonify({
        "valid": True,
        "remaining_max_seconds": max(0, remaining_max_seconds),
        "can_extend": not user_session.extended_once
    })


@core_bp.route("/session/extend", methods=["POST"])
@login_required
def session_extend():
    """Extends Maximum Session Duration by configured minutes (default +10 min)."""
    token = session.get("session_token")
    user_session = UserSession.query.filter_by(session_token=token, is_active=True).first()
    if not user_session:
        return jsonify({"success": False, "message": "نشست معتبر نیست."}), 401

    now = utc_now()
    if now >= user_session.max_expires_at:
        return jsonify({"success": False, "message": "زمان نشست به پایان رسیده است."}), 401

    ext_minutes = get_setting("session_extension_minutes", 10)
    user_session.max_expires_at = user_session.max_expires_at + timedelta(minutes=ext_minutes)
    user_session.last_activity_at = now
    user_session.extended_once = True
    db.session.commit()

    log_audit(
        module="auth",
        action="SESSION_EXTENDED",
        description=f"تمدید نشست کاربری به مدت {ext_minutes} دقیقه",
        entity_type="UserSession",
        entity_id=user_session.id,
    )
    remaining_max_seconds = int((user_session.max_expires_at - now).total_seconds())
    return jsonify({"success": True, "remaining_max_seconds": remaining_max_seconds})
