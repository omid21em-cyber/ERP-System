from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.modules.users.models import Department, JobTitle
from app.modules.auth.models import Role, User
from app.modules.core.services import get_setting, set_setting, permission_required
from app.modules.setup_wizard.services import get_setup_state, complete_initial_setup

setup_bp = Blueprint("setup_wizard", __name__, url_prefix="/setup")


@setup_bp.route("/", methods=["GET", "POST"])
@login_required
@permission_required("setup.manage")
def wizard():
    state = get_setup_state()
    if state == "SETUP_REQUIRED":
        set_setting("setup_state", "SETUP_IN_PROGRESS", "string", "setup", "وضعیت راه‌اندازی اولیه سیستم")
        state = "SETUP_IN_PROGRESS"

    if request.method == "POST":
        company_info = {
            "company_name": request.form.get("company_name", "").strip(),
            "trade_name": request.form.get("trade_name", "").strip(),
            "phone": request.form.get("phone", "").strip(),
            "address": request.form.get("address", "").strip(),
            "email": request.form.get("email", "").strip(),
            "website": request.form.get("website", "").strip(),
        }
        if not company_info["company_name"]:
            flash("نام شرکت برای فعال‌سازی سامانه الزامی است.", "danger")
        else:
            raw_depts = request.form.get(
    "departments",
    """مدیریت
فروش
فنی
انبار
اداری
خدمات پس از فروش"""
).splitlines()
            raw_titles = request.form.get(
    "job_titles",
    """مدیرعامل
مدیر فروش
کارشناس فروش
مدیر فنی
کارشناس فنی
انباردار
کارشناس اداری"""
).splitlines()

            ok, msg = complete_initial_setup(company_info, raw_depts, raw_titles, actor=current_user)
            flash(msg, "success" if ok else "danger")
            if ok:
                return redirect(url_for("core.dashboard"))

    company_data = {
        "company_name": get_setting("company_name", ""),
        "trade_name": get_setting("company_trade_name", ""),
        "phone": get_setting("company_phone", ""),
        "address": get_setting("company_address", ""),
        "email": get_setting("company_email", ""),
        "website": get_setting("company_website", ""),
    }
    return render_template(
        "setup_wizard/wizard.html",
        setup_state=state,
        company_data=company_data,
        departments_count=Department.query.count(),
        job_titles_count=JobTitle.query.count(),
        roles_count=Role.query.count(),
        users_count=User.query.count(),
    )
