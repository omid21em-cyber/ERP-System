from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.auth.models import Role, Permission, User, UserDirectPermission
from app.modules.roles.services import (
    group_permissions_by_module,
    sanitize_permission_dependencies,
    delete_custom_role,
    grant_direct_permission,
)
from app.modules.core.services import permission_required, log_audit
from app.utils.jalali import jalali_to_gregorian_date
from datetime import datetime, timezone

roles_bp = Blueprint("roles", __name__, url_prefix="/roles")


@roles_bp.route("/")
@login_required
@permission_required("roles.manage")
def index():
    roles = Role.query.order_by(Role.is_system_protected.desc(), Role.id.asc()).all()
    grouped_perms = group_permissions_by_module()
    return render_template("roles/index.html", roles=roles, grouped_perms=grouped_perms)


@roles_bp.route("/create", methods=["GET", "POST"])
@login_required
@permission_required("roles.manage")
def create_role():
    grouped_perms = group_permissions_by_module()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        slug = request.form.get("slug", "").strip().lower().replace(" ", "_")
        description = request.form.get("description", "").strip()
        perm_ids = [int(x) for x in request.form.getlist("permission_ids")]

        if not name or not slug:
            flash("نام نقش و شناسه انگلیسی (Slug) الزامی است.", "danger")
        elif Role.query.filter((Role.name == name) | (Role.slug == slug)).first():
            flash("نقشی با این نام یا شناسه قبلاً ثبت شده است.", "danger")
        else:
            raw_perms = Permission.query.filter(Permission.id.in_(perm_ids)).all() if perm_ids else []
            final_perms = sanitize_permission_dependencies(raw_perms)

            role = Role(name=name, slug=slug, description=description, is_system_protected=False, is_active=True)
            role.permissions = final_perms
            db.session.add(role)
            db.session.commit()
            log_audit(
                module="roles",
                action="ROLE_CREATED",
                description=f"ایجاد نقش جدید: {role.name}",
                entity_type="Role",
                entity_id=role.id,
                changes={"permissions": [p.code for p in final_perms]},
            )
            flash("نقش جدید با موفقیت ایجاد شد.", "success")
            return redirect(url_for("roles.index"))

    return render_template("roles/form.html", role=None, grouped_perms=grouped_perms)


@roles_bp.route("/<int:role_id>/edit", methods=["GET", "POST"])
@login_required
@permission_required("roles.manage")
def edit_role(role_id):
    role = db.get_or_404(Role, role_id)
    if role.is_system_protected or role.slug == "super_admin":
        flash("نقش محافظت‌شده مدیر کل سیستم قابل ویرایش نیست.", "warning")
        return redirect(url_for("roles.index"))

    grouped_perms = group_permissions_by_module()
    if request.method == "POST":
        old_perms = [p.code for p in role.permissions]
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        perm_ids = [int(x) for x in request.form.getlist("permission_ids")]

        if name:
            role.name = name
        role.description = description
        raw_perms = Permission.query.filter(Permission.id.in_(perm_ids)).all() if perm_ids else []
        final_perms = sanitize_permission_dependencies(raw_perms)
        role.permissions = final_perms
        db.session.commit()

        log_audit(
            module="roles",
            action="ROLE_UPDATED",
            description=f"به‌روزرسانی نقش: {role.name}",
            entity_type="Role",
            entity_id=role.id,
            changes={"permissions": {"old": old_perms, "new": [p.code for p in final_perms]}},
        )
        flash("تغییرات نقش ذخیره شد.", "success")
        return redirect(url_for("roles.index"))

    return render_template("roles/form.html", role=role, grouped_perms=grouped_perms)


@roles_bp.route("/<int:role_id>/delete", methods=["POST"])
@login_required
@permission_required("roles.manage")
def delete_role_route(role_id):
    role = db.get_or_404(Role, role_id)
    ok, msg = delete_custom_role(role)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("roles.index"))


@roles_bp.route("/users/<int:user_id>/direct-permissions", methods=["GET", "POST"])
@login_required
@permission_required("roles.manage")
def user_direct_permissions(user_id):
    target_user = db.get_or_404(User, user_id)
    permissions = Permission.query.order_by(Permission.module, Permission.code).all()

    if request.method == "POST":
        action_type = request.form.get("action_type", "grant")
        if action_type == "revoke":
            dp_id = int(request.form.get("dp_id"))
            dp = UserDirectPermission.query.filter_by(id=dp_id, user_id=target_user.id).first()
            if dp:
                code = dp.permission.code
                db.session.delete(dp)
                db.session.commit()
                log_audit("roles", "DIRECT_PERMISSION_REVOKED", f"لغو مجوز مستقیم {code} از {target_user.username}", entity_type="User", entity_id=target_user.id)
                flash("مجوز مستقیم لغو شد.", "success")
        else:
            perm_id = int(request.form.get("permission_id"))
            perm = db.get_or_404(Permission, perm_id)
            exp_date = jalali_to_gregorian_date(request.form.get("expires_at_jalali", ""))
            expires_at = datetime(exp_date.year, exp_date.month, exp_date.day, 23, 59, 59, tzinfo=timezone.utc) if exp_date else None
            grant_direct_permission(target_user, perm, expires_at=expires_at, granted_by=current_user)
            flash("مجوز مستقیم برای کاربر ثبت شد.", "success")
        return redirect(url_for("roles.user_direct_permissions", user_id=target_user.id))

    return render_template(
        "roles/user_permissions.html",
        target_user=target_user,
        permissions=permissions,
        effective_codes=sorted(target_user.effective_permission_codes()),
    )
