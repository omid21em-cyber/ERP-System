import secrets
import random
from datetime import timedelta
from flask import request, session
from flask_login import login_user, logout_user
from app.extensions import db
from app.modules.auth.models import User, UserSession, LoginHistory
from app.modules.core.services import get_setting, log_audit
from app.utils.jalali import utc_now


def generate_captcha_challenge():
    a = random.randint(2, 9)
    b = random.randint(1, 9)
    session["captcha_answer"] = str(a + b)
    return f"حاصل {a} + {b} چند می‌شود؟"


def is_captcha_required(username: str = None) -> bool:
    if session.get("force_captcha"):
        return True
    if not username:
        return False
    user = User.query.filter_by(username=username.strip()).first()
    threshold = get_setting("captcha_threshold", 3)
    if user and user.failed_login_attempts >= threshold:
        return True
    return False


def record_login_history(username: str, result: str, user_id: int = None):
    entry = LoginHistory(
        user_id=user_id,
        username_entered=username,
        result=result,
        ip_address=request.headers.get("X-Forwarded-For", request.remote_addr),
        user_agent=(request.user_agent.string or "")[:255],
    )
    db.session.add(entry)
    db.session.commit()


def revoke_active_sessions(user: User, reason: str = "revoked"):
    now = utc_now()
    active_sessions = UserSession.query.filter_by(user_id=user.id, is_active=True).all()
    for s in active_sessions:
        s.is_active = False
        s.ended_at = now
        s.end_reason = reason
    db.session.commit()


def get_valid_active_session(user: User):
    """Checks if user already has a valid (non-expired) active session."""
    now = utc_now()
    idle_minutes = get_setting("session_idle_timeout_minutes", 15)
    active_sessions = UserSession.query.filter_by(user_id=user.id, is_active=True).all()
    valid_session = None
    for s in active_sessions:
        idle_expired = (now - s.last_activity_at) > timedelta(minutes=idle_minutes)
        max_expired = now >= s.max_expires_at
        if idle_expired or max_expired:
            s.is_active = False
            s.ended_at = now
            s.end_reason = "idle_timeout" if idle_expired else "max_duration"
        else:
            valid_session = s
    db.session.commit()
    return valid_session


def authenticate_user(username: str, password: str, captcha_input: str = None):
    username = (username or "").strip()
    user = User.query.filter_by(username=username).first()

    # Check adaptive CAPTCHA
    if is_captcha_required(username):
        expected = session.get("captcha_answer")
        if not expected or (captcha_input or "").strip() != expected:
            session["force_captcha"] = True
            record_login_history(username, "FAILED_CAPTCHA", user.id if user else None)
            return False, "کد امنیتی (حاصل جمع) اشتباه است."

    if not user:
        session["force_captcha"] = True
        record_login_history(username, "FAILED_USER_NOT_FOUND", None)
        log_audit("auth", "LOGIN_FAILED", f"تلاش ناموفق با نام کاربری نامعتبر: {username}", status="FAILURE")
        return False, "نام کاربری یا رمز عبور اشتباه است."

    if user.status == "inactive":
        record_login_history(username, "INACTIVE", user.id)
        log_audit("auth", "LOGIN_BLOCKED_INACTIVE", "تلاش برای ورود با حساب غیرفعال", actor=user, status="FAILURE")
        return False, "حساب کاربری شما غیرفعال است. با مدیر سیستم تماس بگیرید."

    now = utc_now()
    # Check temporary lock (5 failed attempts)
    if user.locked_until and now < user.locked_until:
        remaining_min = int((user.locked_until - now).total_seconds() // 60) + 1
        record_login_history(username, "LOCKED", user.id)
        return False, f"حساب شما به دلیل تلاش‌های ناموفق متعدد قفل شده است. لطفاً {remaining_min} دقیقه دیگر تلاش کنید."

    # If lock expired, clear lock timestamp and enforce password change upon next successful login
    if user.locked_until and now >= user.locked_until:
        user.locked_until = None
        if user.status == "locked":
            user.status = "active"
        user.force_password_change_after_unlock = True
        db.session.commit()

    if not user.check_password(password):
        max_attempts = get_setting("max_failed_login_attempts", 5)
        lock_minutes = get_setting("account_lock_minutes", 15)
        user.failed_login_attempts += 1

        if user.failed_login_attempts >= max_attempts:
            user.status = "locked"
            user.locked_until = now + timedelta(minutes=lock_minutes)
            db.session.commit()
            record_login_history(username, "ACCOUNT_LOCKED", user.id)
            log_audit(
                "auth",
                "ACCOUNT_LOCKED",
                f"قفل شدن حساب پس از {user.failed_login_attempts} تلاش ناموفق",
                entity_type="User",
                entity_id=user.id,
                actor=user,
                status="FAILURE",
            )
            return False, f"به دلیل {max_attempts} بار ورود اشتباه، حساب شما به مدت {lock_minutes} دقیقه قفل شد."

        db.session.commit()
        record_login_history(username, "FAILED_PASSWORD", user.id)
        log_audit("auth", "LOGIN_FAILED", "رمز عبور اشتباه وارد شد", actor=user, status="FAILURE")
        return False, "نام کاربری یا رمز عبور اشتباه است."

    # Check Single Active Session rule (Part 11.24)
    existing_session = get_valid_active_session(user)
    if existing_session:
        record_login_history(username, "ACTIVE_SESSION_EXISTS", user.id)
        return False, "شما هم‌اکنون یک نشست فعال در مرورگر یا دستگاه دیگری دارید. ابتدا از آن خارج شوید."

    # Successful login
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    if user.force_password_change_after_unlock:
        user.must_change_password = True
        user.force_password_change_after_unlock = False

    max_duration = get_setting("session_max_duration_minutes", 60)
    token = secrets.token_urlsafe(48)
    new_session = UserSession(
        user_id=user.id,
        session_token=token,
        ip_address=request.headers.get("X-Forwarded-For", request.remote_addr),
        user_agent=(request.user_agent.string or "")[:255],
        last_activity_at=now,
        max_expires_at=now + timedelta(minutes=max_duration),
        is_active=True,
    )
    db.session.add(new_session)
    db.session.commit()

    session.clear()
    session["session_token"] = token
    session.permanent = True
    login_user(user)

    record_login_history(username, "SUCCESS", user.id)
    log_audit("auth", "LOGIN_SUCCESS", "ورود موفق به سامانه", entity_type="User", entity_id=user.id, actor=user)
    return True, "ورود با موفقیت انجام شد."


def perform_logout(user: User, reason: str = "logout"):
    token = session.get("session_token")
    if token:
        user_session = UserSession.query.filter_by(session_token=token, is_active=True).first()
        if user_session:
            user_session.is_active = False
            user_session.ended_at = utc_now()
            user_session.end_reason = reason
            db.session.commit()
    if user and user.is_authenticated:
        log_audit("auth", "LOGOUT", f"خروج از سامانه ({reason})", entity_type="User", entity_id=user.id, actor=user)
    session.clear()
    logout_user()
