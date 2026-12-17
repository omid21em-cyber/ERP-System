from app.extensions import db
from app.modules.auth.models import Role, Permission, User, UserDirectPermission
from app.modules.core.services import log_audit
from app.utils.jalali import utc_now


def group_permissions_by_module():
    perms = Permission.query.order_by(Permission.module, Permission.level, Permission.id).all()
    grouped = {}
    for p in perms:
        grouped.setdefault(p.module, []).append(p)
    return grouped


def sanitize_permission_dependencies(selected_perms):
    """Part 10.176 & 11.11: Prevents contradictory selections (e.g. delete/edit without view)."""
    selected_map = {p.code: p for p in selected_perms}
    all_perms = {p.code: p for p in Permission.query.all()}

    for code, perm in list(selected_map.items()):
        if perm.level >= 2:
            view_code = f"{perm.module}.view"
            if view_code in all_perms and view_code not in selected_map:
                selected_map[view_code] = all_perms[view_code]
    return list(selected_map.values())


def delete_custom_role(role: Role):
    if role.is_system_protected or role.slug == "super_admin":
        return False, "نقش مدیر کل سیستم محافظت‌شده است و قابل حذف نیست."

    assigned_count = role.users.count()
    if assigned_count > 0:
        return False, f"این نقش هم‌اکنون به {assigned_count} کاربر اختصاص دارد. ابتدا نقش کاربران را تغییر دهید."

    r_id = role.id
    r_name = role.name
    db.session.delete(role)
    db.session.commit()
    log_audit("roles", "ROLE_DELETED", f"حذف نقش سفارشی: {r_name}", entity_type="Role", entity_id=r_id)
    return True, "نقش با موفقیت حذف شد."


def grant_direct_permission(user: User, permission: Permission, starts_at=None, expires_at=None, granted_by=None):
    dp = UserDirectPermission(
        user_id=user.id,
        permission_id=permission.id,
        starts_at=starts_at,
        expires_at=expires_at,
        granted_by_id=granted_by.id if granted_by else None,
    )
    db.session.add(dp)
    db.session.commit()
    log_audit(
        module="roles",
        action="DIRECT_PERMISSION_GRANTED",
        description=f"اعطای مجوز مستقیم {permission.code} به کاربر {user.username}",
        entity_type="User",
        entity_id=user.id,
        changes={"permission": permission.code, "expires_at": str(expires_at) if expires_at else None},
    )
    return dp
