from sqlalchemy import or_
from app.extensions import db
from app.modules.auth.models import User, Role
from app.modules.auth.services import revoke_active_sessions
from app.modules.core.models import AuditLog
from app.modules.core.services import log_audit


def get_filtered_users(search="", status="", department_id="", job_title_id=""):
    query = User.query
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            or_(
                User.username.ilike(s),
                User.first_name.ilike(s),
                User.last_name.ilike(s),
                User.mobile.ilike(s),
                User.national_id.ilike(s),
                User.employee_code.ilike(s),
            )
        )
    if status:
        query = query.filter(User.status == status)
    if department_id:
        try:
            query = query.filter(User.department_id == int(department_id))
        except ValueError:
            pass
    if job_title_id:
        try:
            query = query.filter(User.job_title_id == int(job_title_id))
        except ValueError:
            pass
    return query.order_by(User.id.desc()).all()


def user_has_historical_activity(user: User) -> bool:
    """Part 11.16: Physical delete allowed only when user has no operational/historical activity."""
    has_audit = AuditLog.query.filter_by(actor_id=user.id).first() is not None
    has_sessions = user.sessions.count() > 0
    # Future phases will also check project_members, tasks, messages, etc.
    return has_audit or has_sessions


def set_user_status(user: User, new_status: str, actor=None):
    old_status = user.status
    if old_status == new_status:
        return
    user.status = new_status
    if new_status in ("inactive", "locked"):
        revoke_active_sessions(user, reason=f"user_{new_status}")
    db.session.commit()
    log_audit(
        module="users",
        action="USER_STATUS_CHANGED",
        description=f"تغییر وضعیت کاربر {user.username} از {old_status} به {new_status}",
        entity_type="User",
        entity_id=user.id,
        changes={"status": {"old": old_status, "new": new_status}},
        actor=actor,
    )


def admin_reset_password(user: User, new_password: str, require_change_on_login: bool = True, actor=None):
    user.set_password(new_password)
    user.must_change_password = require_change_on_login
    user.failed_login_attempts = 0
    user.locked_until = None
    if user.status == "locked":
        user.status = "active"
    revoke_active_sessions(user, reason="admin_password_reset")
    db.session.commit()
    log_audit(
        module="users",
        action="ADMIN_PASSWORD_RESET",
        description=f"بازنشانی رمز عبور کاربر {user.username} توسط مدیر",
        entity_type="User",
        entity_id=user.id,
        actor=actor,
    )
