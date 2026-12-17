from functools import wraps
from flask import request, abort, current_app
from flask_login import current_user
from app.extensions import db
from app.modules.core.models import AuditLog, SystemSetting


def get_setting(key, default=None):
    setting = SystemSetting.query.filter_by(key=key).first()
    if not setting or setting.value is None:
        return default
    if setting.value_type == "int":
        try:
            return int(setting.value)
        except ValueError:
            return default
    if setting.value_type == "bool":
        return setting.value.lower() in ("true", "1", "yes")
    return setting.value


def set_setting(key, value, value_type="string", category="general", description=None):
    setting = SystemSetting.query.filter_by(key=key).first()
    if not setting:
        setting = SystemSetting(
            key=key,
            value=str(value),
            value_type=value_type,
            category=category,
            description=description,
        )
        db.session.add(setting)
    else:
        setting.value = str(value)
        setting.value_type = value_type
        if description:
            setting.description = description
    db.session.commit()
    return setting


def log_audit(
    module: str,
    action: str,
    description: str = "",
    entity_type: str = None,
    entity_id: str = None,
    changes: dict = None,
    status: str = "SUCCESS",
    actor=None,
):
    user = actor if actor is not None else (current_user if current_user and current_user.is_authenticated else None)
    ip = None
    try:
        ip = request.headers.get("X-Forwarded-For", request.remote_addr)
    except RuntimeError:
        ip = "system"

    entry = AuditLog(
        actor_id=user.id if user else None,
        actor_username=user.username if user else "system",
        module=module,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        status=status,
        description=description,
        changes=changes,
        ip_address=ip,
    )
    db.session.add(entry)
    db.session.commit()
    return entry


def permission_required(permission_code: str):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if not current_user.has_permission(permission_code):
                log_audit(
                    module="security",
                    action="PERMISSION_DENIED",
                    description=f"عدم دسترسی به مجوز {permission_code} در مسیر {request.path}",
                    status="FAILURE",
                )
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator
