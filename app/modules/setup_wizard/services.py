from app.extensions import db
from app.modules.auth.models import User, Role
from app.modules.users.models import Department, JobTitle
from app.modules.core.services import get_setting, set_setting, log_audit


def get_setup_state() -> str:
    return get_setting("setup_state", "SETUP_REQUIRED")


def complete_initial_setup(company_info: dict, departments_list: list, job_titles_list: list, actor=None):
    """Transaction-safe activation of Initial System Setup Wizard (Part 31)."""
    try:
        set_setting("company_name", company_info.get("company_name", ""), "string", "company", "نام شرکت")
        set_setting("company_trade_name", company_info.get("trade_name", ""), "string", "company", "نام تجاری")
        set_setting("company_phone", company_info.get("phone", ""), "string", "company", "تلفن شرکت")
        set_setting("company_address", company_info.get("address", ""), "string", "company", "نشانی شرکت")
        set_setting("company_email", company_info.get("email", ""), "string", "company", "ایمیل شرکت")
        set_setting("company_website", company_info.get("website", ""), "string", "company", "وب‌سایت شرکت")

        for dept_name in departments_list:
            dept_name = dept_name.strip()
            if dept_name and not Department.query.filter_by(name=dept_name).first():
                db.session.add(Department(name=dept_name, is_active=True))

        for title_name in job_titles_list:
            title_name = title_name.strip()
            if title_name and not JobTitle.query.filter_by(title=title_name).first():
                db.session.add(JobTitle(title=title_name, is_active=True))

        default_roles = [
            ("مدیر کل سیستم", "super_admin", "نقش محافظت‌شده سیستم", True),
            ("مدیریت", "management", "دسترسی مدیریتی و گزارش‌ها", False),
            ("مدیر فروش", "sales_manager", "مدیریت فروش و پیش‌فاکتور", False),
            ("کارشناس فروش", "sales_user", "عملیات فروش و پروژه‌ها", False),
            ("مدیر فنی", "technical_manager", "مدیریت فنی و نصب", False),
            ("کارشناس فنی", "technical_user", "عملیات کارشناسی و نصب", False),
            ("انباردار", "warehouse_user", "عملیات انبار و موجودی", False),
            ("کاربر اداری", "admin_user", "عملیات اداری و پشتیبانی", False),
        ]
        for r_name, r_slug, r_desc, is_prot in default_roles:
            if not Role.query.filter_by(slug=r_slug).first():
                db.session.add(Role(name=r_name, slug=r_slug, description=r_desc, is_system_protected=is_prot, is_active=True))

        set_setting("setup_state", "SETUP_COMPLETED", "string", "setup", "وضعیت راه‌اندازی اولیه سیستم")
        db.session.commit()

        log_audit(
            module="setup_wizard",
            action="SETUP_COMPLETED",
            description="تکمیل و فعال‌سازی ویزارد راه‌اندازی اولیه ERP",
            entity_type="SystemSetting",
            entity_id="setup_state",
            actor=actor,
        )
        return True, "راه‌اندازی اولیه سامانه با موفقیت تکمیل و فعال شد."
    except Exception as exc:
        db.session.rollback()
        return False, f"خطا در تکمیل راه‌اندازی اولیه: {exc}"
