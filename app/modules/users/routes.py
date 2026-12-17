from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.auth.models import User, Role, Permission
from app.modules.users.models import Department, JobTitle
from app.modules.users.services import (
    get_filtered_users,
    user_has_historical_activity,
    set_user_status,
    admin_reset_password,
)
from app.modules.core.services import permission_required, log_audit
from app.utils.jalali import jalali_to_gregorian_date, calculate_age

users_bp = Blueprint("users", __name__, url_prefix="/users")


@users_bp.route("/")
@login_required
@permission_required("users.view")
def list_users():
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    department_id = request.args.get("department_id", "").strip()
    job_title_id = request.args.get("job_title_id", "").strip()

    users = get_filtered_users(search, status, department_id, job_title_id)
    departments = Department.query.order_by(Department.name).all()
    job_titles = JobTitle.query.order_by(JobTitle.title).all()

    return render_template(
        "users/list.html",
        users=users,
        departments=departments,
        job_titles=job_titles,
        filters={"q": search, "status": status, "department_id": department_id, "job_title_id": job_title_id},
        calculate_age=calculate_age,
    )


@users_bp.route("/create", methods=["GET", "POST"])
@login_required
@permission_required("users.create")
def create_user():
    roles = Role.query.filter_by(is_active=True).order_by(Role.name).all()
    departments = Department.query.filter_by(is_active=True).order_by(Department.name).all()
    job_titles = JobTitle.query.filter_by(is_active=True).order_by(JobTitle.title).all()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        initial_password = request.form.get("initial_password", "").strip()
        selected_role_ids = [int(x) for x in request.form.getlist("role_ids")]

        if not username or not first_name or not last_name or len(initial_password) < 8:
            flash("نام کاربری، نام، نام خانوادگی و رمز اولیه (حداقل ۸ کاراکتر) الزامی است.", "danger")
        elif User.query.filter_by(username=username).first():
            flash("این نام کاربری قبلاً ثبت شده است.", "danger")
        else:
            birth_date = jalali_to_gregorian_date(request.form.get("birth_date_jalali", ""))
            emp_date = jalali_to_gregorian_date(request.form.get("employment_start_jalali", ""))
            national_id = request.form.get("national_id", "").strip() or None
            emp_code = request.form.get("employee_code", "").strip() or None

            if national_id and User.query.filter_by(national_id=national_id).first():
                flash("کد ملی تکراری است.", "danger")
                return render_template("users/form.html", user=None, roles=roles, departments=departments, job_titles=job_titles)

            if emp_code and User.query.filter_by(employee_code=emp_code).first():
                flash("کد پرسنلی تکراری است.", "danger")
                return render_template("users/form.html", user=None, roles=roles, departments=departments, job_titles=job_titles)

            new_user = User(
                username=username,
                first_name=first_name,
                last_name=last_name,
                gender=request.form.get("gender") or None,
                birth_date=birth_date,
                national_id=national_id,
                mobile=request.form.get("mobile", "").strip() or None,
                email=request.form.get("email", "").strip() or None,
                address=request.form.get("address", "").strip() or None,
                department_id=int(request.form.get("department_id")) if request.form.get("department_id") else None,
                job_title_id=int(request.form.get("job_title_id")) if request.form.get("job_title_id") else None,
                employee_code=emp_code,
                employment_start_date=emp_date,
                status="active",
                must_change_password=True,
            )
            new_user.set_password(initial_password)
            if selected_role_ids:
                new_user.roles = Role.query.filter(Role.id.in_(selected_role_ids)).all()

            db.session.add(new_user)
            db.session.commit()

            log_audit(
                module="users",
                action="USER_CREATED",
                description=f"ایجاد کاربر جدید: {new_user.username} ({new_user.full_name})",
                entity_type="User",
                entity_id=new_user.id,
            )
            flash("کاربر جدید با موفقیت ایجاد شد. در اولین ورود ملزم به تغییر رمز عبور است.", "success")
            return redirect(url_for("users.view_profile", user_id=new_user.id))

    return render_template("users/form.html", user=None, roles=roles, departments=departments, job_titles=job_titles)


@users_bp.route("/<int:user_id>")
@login_required
@permission_required("users.view")
def view_profile(user_id):
    target_user = db.get_or_404(User, user_id)
    age = calculate_age(target_user.birth_date)
    return render_template("users/profile.html", target_user=target_user, age=age)


@users_bp.route("/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
@permission_required("users.edit")
def edit_user(user_id):
    target_user = db.get_or_404(User, user_id)
    roles = Role.query.filter_by(is_active=True).order_by(Role.name).all()
    departments = Department.query.filter_by(is_active=True).order_by(Department.name).all()
    job_titles = JobTitle.query.filter_by(is_active=True).order_by(JobTitle.title).all()

    if request.method == "POST":
        changes = {}
        new_first = request.form.get("first_name", "").strip()
        new_last = request.form.get("last_name", "").strip()
        if new_first and new_first != target_user.first_name:
            changes["first_name"] = {"old": target_user.first_name, "new": new_first}
            target_user.first_name = new_first
        if new_last and new_last != target_user.last_name:
            changes["last_name"] = {"old": target_user.last_name, "new": new_last}
            target_user.last_name = new_last

        target_user.gender = request.form.get("gender") or None
        birth_date = jalali_to_gregorian_date(request.form.get("birth_date_jalali", ""))
        if birth_date:
            target_user.birth_date = birth_date
        emp_date = jalali_to_gregorian_date(request.form.get("employment_start_jalali", ""))
        if emp_date:
            target_user.employment_start_date = emp_date

        target_user.mobile = request.form.get("mobile", "").strip() or None
        target_user.email = request.form.get("email", "").strip() or None
        target_user.address = request.form.get("address", "").strip() or None

        old_dept = target_user.department_id
        new_dept = int(request.form.get("department_id")) if request.form.get("department_id") else None
        if old_dept != new_dept:
            changes["department_id"] = {"old": old_dept, "new": new_dept}
            target_user.department_id = new_dept

        old_job = target_user.job_title_id
        new_job = int(request.form.get("job_title_id")) if request.form.get("job_title_id") else None
        if old_job != new_job:
            changes["job_title_id"] = {"old": old_job, "new": new_job}
            target_user.job_title_id = new_job

        if current_user.has_permission("roles.manage"):
            selected_role_ids = [int(x) for x in request.form.getlist("role_ids")]
            old_roles = [r.slug for r in target_user.roles]
            new_roles_objs = Role.query.filter(Role.id.in_(selected_role_ids)).all()
            new_roles = [r.slug for r in new_roles_objs]
            if old_roles != new_roles:
                changes["roles"] = {"old": old_roles, "new": new_roles}
                target_user.roles = new_roles_objs

        db.session.commit()
        log_audit(
            module="users",
            action="USER_UPDATED",
            description=f"ویرایش اطلاعات کاربر {target_user.username}",
            entity_type="User",
            entity_id=target_user.id,
            changes=changes or None,
        )
        flash("اطلاعات کاربر با موفقیت ذخیره شد.", "success")
        return redirect(url_for("users.view_profile", user_id=target_user.id))

    return render_template(
        "users/form.html",
        user=target_user,
        roles=roles,
        departments=departments,
        job_titles=job_titles,
    )


@users_bp.route("/<int:user_id>/toggle-status", methods=["POST"])
@login_required
@permission_required("users.edit")
def toggle_status(user_id):
    target_user = db.get_or_404(User, user_id)
    if target_user.id == current_user.id:
        flash("نمی‌توانید حساب کاربری خودتان را غیرفعال کنید.", "danger")
        return redirect(url_for("users.view_profile", user_id=user_id))

    new_status = "inactive" if target_user.status == "active" else "active"
    set_user_status(target_user, new_status, actor=current_user)
    flash(f"وضعیت کاربر به «{new_status}» تغییر یافت.", "success")
    return redirect(url_for("users.view_profile", user_id=user_id))


@users_bp.route("/<int:user_id>/reset-password", methods=["POST"])
@login_required
@permission_required("users.edit")
def reset_password(user_id):
    target_user = db.get_or_404(User, user_id)
    new_pw = request.form.get("new_password", "").strip()
    if len(new_pw) < 8:
        flash("رمز عبور جدید باید حداقل ۸ کاراکتر باشد.", "danger")
        return redirect(url_for("users.view_profile", user_id=user_id))

    admin_reset_password(target_user, new_pw, require_change_on_login=True, actor=current_user)
    flash("رمز عبور کاربر بازنشانی و نشست‌های فعال او لغو شد.", "success")
    return redirect(url_for("users.view_profile", user_id=user_id))


@users_bp.route("/<int:user_id>/delete", methods=["POST"])
@login_required
@permission_required("users.delete")
def delete_user(user_id):
    target_user = db.get_or_404(User, user_id)
    if target_user.id == current_user.id:
        flash("حذف حساب کاربری فعال خودتان مجاز نیست.", "danger")
        return redirect(url_for("users.list_users"))

    if user_has_historical_activity(target_user):
        flash(
            "این کاربر دارای سوابق عملیاتی یا لاگ در سیستم است و حذف فیزیکی آن مجاز نیست. از گزینه «غیرفعال کردن» استفاده کنید.",
            "danger",
        )
        return redirect(url_for("users.view_profile", user_id=user_id))

    username = target_user.username
    uid = target_user.id
    db.session.delete(target_user)
    db.session.commit()
    log_audit(
        module="users",
        action="USER_DELETED",
        description=f"حذف فیزیکی کاربر بدون سابقه: {username}",
        entity_type="User",
        entity_id=uid,
    )
    flash("کاربر با موفقیت حذف شد.", "success")
    return redirect(url_for("users.list_users"))
