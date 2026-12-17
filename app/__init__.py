import os
from datetime import timedelta
import click
from flask import Flask, session, redirect, url_for, request, flash
from flask_login import current_user, logout_user
from app.config import Config
from app.extensions import db, migrate, login_manager, csrf
from app.utils.jalali import to_jalali_str, utc_now


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app.modules.core import models as core_models  # noqa: F401
    from app.modules.auth import models as auth_models  # noqa: F401
    from app.modules.users import models as users_models  # noqa: F401
    from app.modules.roles import models as roles_models  # noqa: F401
    from app.modules.master_data import models as master_models  # noqa: F401
    from app.modules.projects import models as project_models  # noqa: F401
    from app.modules.tasks import models as task_models  # noqa: F401
    from app.modules.site_survey import models as survey_models  # noqa: F401
    from app.modules.quoting_invoicing import models as billing_models  # noqa: F401
    from app.modules.inventory import models as inventory_models  # noqa: F401

    from app.modules.auth.models import User, UserSession
    from app.modules.core.services import get_setting

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    app.jinja_env.filters["jalali"] = to_jalali_str

    @app.before_request
    def enforce_session_and_security_policies():
        if not current_user.is_authenticated:
            return

        if request.endpoint in ("static", "auth.logout"):
            return

        if not current_user.is_active:
            logout_user()
            session.clear()
            flash("حساب کاربری شما غیرفعال شده است.", "danger")
            return redirect(url_for("auth.login"))

        token = session.get("session_token")
        user_session = UserSession.query.filter_by(session_token=token, is_active=True).first() if token else None
        if not user_session:
            logout_user()
            session.clear()
            flash("نشست کاری شما معتبر نیست یا توسط مدیر لغو شده است.", "warning")
            return redirect(url_for("auth.login"))

        now = utc_now()
        idle_minutes = get_setting("session_idle_timeout_minutes", 15)
        if (now - user_session.last_activity_at) > timedelta(minutes=idle_minutes):
            user_session.is_active = False
            user_session.ended_at = now
            user_session.end_reason = "idle_timeout"
            db.session.commit()
            logout_user()
            session.clear()
            flash("به دلیل عدم فعالیت، نشست شما منقضی شد. مجدداً وارد شوید.", "warning")
            return redirect(url_for("auth.login"))

        if now >= user_session.max_expires_at:
            user_session.is_active = False
            user_session.ended_at = now
            user_session.end_reason = "max_duration"
            db.session.commit()
            logout_user()
            session.clear()
            flash("حداکثر زمان مجاز نشست به پایان رسید. لطفاً مجدداً وارد شوید.", "warning")
            return redirect(url_for("auth.login"))

        if current_user.must_change_password and request.endpoint not in ("auth.change_password", "core.session_ping"):
            return redirect(url_for("auth.change_password"))

    from app.modules.core.routes import core_bp
    from app.modules.auth.routes import auth_bp
    from app.modules.users.routes import users_bp
    from app.modules.roles.routes import roles_bp
    from app.modules.setup_wizard.routes import setup_bp
    from app.modules.master_data.routes import master_bp
    from app.modules.projects.routes import projects_bp
    from app.modules.tasks.routes import tasks_bp
    from app.modules.site_survey.routes import site_survey_bp
    from app.modules.quoting_invoicing.routes import quoting_bp
    from app.modules.inventory.routes import inventory_bp
    from app.modules.ops.routes import ops_bp
    from app.modules.reports.routes import reports_bp

    app.register_blueprint(core_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(roles_bp)
    app.register_blueprint(setup_bp)
    app.register_blueprint(master_bp)
    app.register_blueprint(projects_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(site_survey_bp)
    app.register_blueprint(quoting_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(ops_bp)
    app.register_blueprint(reports_bp)

    @app.cli.command("seed-init")
    def seed_init():
        from app.modules.auth.models import Role, User
        from app.modules.core.services import set_setting

        set_setting("max_failed_login_attempts", 5, "int", "security", "حداکثر تلاش ناموفق ورود پیش از قفل حساب")
        set_setting("account_lock_minutes", 15, "int", "security", "مدت زمان قفل موقت حساب (دقیقه)")
        set_setting("captcha_threshold", 3, "int", "security", "تعداد خطا برای نمایش کپچا")
        set_setting("session_idle_timeout_minutes", 15, "int", "security", "زمان انقضای نشست در صورت عدم فعالیت (دقیقه)")
        set_setting("session_max_duration_minutes", 60, "int", "security", "حداکثر مدت مجاز هر نشست (دقیقه)")
        set_setting("session_extension_minutes", 10, "int", "security", "مدت تمدید نشست هنگام هشدار انقضا (دقیقه)")
        set_setting("setup_state", "SETUP_REQUIRED", "string", "setup", "وضعیت راه‌اندازی اولیه سیستم")

        admin_role = Role.query.filter_by(slug="super_admin").first()
        if not admin_role:
            admin_role = Role(
                name="مدیر کل سیستم",
                slug="super_admin",
                description="نقش محافظت‌شده سیستم با دسترسی کامل",
                is_system_protected=True,
                is_active=True,
            )
            db.session.add(admin_role)
            db.session.commit()

        admin_user = User.query.filter_by(username="admin").first()
        if not admin_user:
            admin_user = User(
                username="admin",
                first_name="مدیر",
                last_name="سیستم",
                status="active",
                must_change_password=True,
            )
            admin_user.set_password("Admin@1234")
            admin_user.roles.append(admin_role)
            db.session.add(admin_user)
            db.session.commit()
            click.echo("کاربر مدیر پیش‌فرض ساخته شد -> username: admin | password: Admin@1234")
        else:
            click.echo("داده‌های اولیه از قبل وجود دارند.")

    @app.cli.command("seed-rbac")
    def seed_rbac():
        from app.modules.auth.models import Permission, Role

        base_permissions = [
            ("users.view", "users", "view", "مشاهده فهرست و پروفایل کاربران", 1),
            ("users.create", "users", "create", "ایجاد کاربر جدید", 2),
            ("users.edit", "users", "edit", "ویرایش اطلاعات، وضعیت و رمز کاربر", 2),
            ("users.delete", "users", "delete", "حذف فیزیکی کاربر بدون سابقه", 3),
            ("roles.manage", "roles", "manage", "مدیریت نقش‌ها، دسترسی‌ها و مجوزهای مستقیم", 3),
            ("setup.manage", "setup_wizard", "manage", "اجرای ویزارد راه‌اندازی اولیه سیستم", 3),
            ("master_data.view", "master_data", "view", "مشاهده اطلاعات پایه و کاتالوگ کالا و خدمات", 1),
            ("master_data.manage", "master_data", "manage", "ایجاد و ویرایش اطلاعات پایه و کاتالوگ", 2),
            ("projects.view", "projects", "view", "مشاهده فهرست و صفحه Overview پروژه‌ها", 1),
            ("projects.create", "projects", "create", "ایجاد پروژه جدید با ویزارد ۳ مرحله‌ای", 2),
            ("projects.edit", "projects", "edit", "ویرایش اطلاعات کارتی و وضعیت پروژه", 2),
            ("projects.transfer", "projects", "transfer", "انتقال مالکیت پروژه و ثبت دلیل", 3),
            ("tasks.view", "tasks", "view", "مشاهده وظایف و پیگیری‌ها", 1),
            ("tasks.create", "tasks", "create", "ایجاد وظیفه یا پیگیری جدید", 2),
            ("tasks.edit", "tasks", "edit", "تغییر وضعیت و تکمیل وظایف", 2),
            ("tasks.assign", "tasks", "assign", "ارجاع و تغییر مسئول انجام وظیفه", 2),
            ("site_survey.view", "site_survey", "view", "مشاهده گزارش‌های بازدید و کارشناسی محل", 1),
            ("site_survey.create", "site_survey", "create", "ثبت گزارش جدید بازدید و کارشناسی محل", 2),
            ("site_survey.edit", "site_survey", "edit", "ویرایش اقلام، پیوست‌ها و ارسال گزارش بازدید", 2),
            ("site_survey.approve", "site_survey", "approve", "تایید یا رد نهایی گزارش کارشناسی بازدید", 3),
            ("quoting.view", "quoting_invoicing", "view", "مشاهده پیش‌فاکتورها و فهرست مالی", 1),
            ("quoting.create", "quoting_invoicing", "create", "ایجاد پیش‌فاکتور جدید", 2),
            ("quoting.edit", "quoting_invoicing", "edit", "ویرایش اقلام، تخفیف/مالیات و گردش کار پیش‌فاکتور", 2),
            ("quoting.approve", "quoting_invoicing", "approve", "تایید یا رد نهایی پیش‌فاکتور", 3),
            ("invoices.view", "quoting_invoicing", "view", "مشاهده فاکتورها و وضعیت پرداخت", 1),
            ("invoices.issue", "quoting_invoicing", "issue", "صدور فاکتور از پیش‌فاکتور تاییدشده", 2),
            ("payments.record", "quoting_invoicing", "record", "ثبت یا ابطال پرداخت‌های فاکتور", 2),
            ("inventory.view", "inventory", "view", "مشاهده موجودی انبارها، حواله‌ها و رزروها", 1),
            ("inventory.manage", "inventory", "manage", "تعریف و مدیریت انبارها", 2),
            ("inventory.movement", "inventory", "movement", "ثبت حواله‌های ورود، خروج، انتقال و تعدیل موجودی", 2),
            ("inventory.reserve", "inventory", "reserve", "رزرو، تحویل قطعی یا آزادسازی موجودی پروژه‌ها", 2),
            ("ops.view", "ops", "view", "مشاهده وضعیت فنی و سلامت سیستم", 2),
            ("ops.manage", "ops", "manage", "ایجاد و دانلود نسخه‌های پشتیبان فنی", 3),
            ("reports.view", "reports", "view", "مشاهده گزارش‌های مدیریتی، مالی، انبار و ممیزی", 1),
            ("reports.export", "reports", "export", "دریافت خروجی CSV گزارش‌های سیستم", 2),
        ]

        created_perms = []
        for code, mod, act, lbl, lvl in base_permissions:
            p = Permission.query.filter_by(code=code).first()
            if not p:
                p = Permission(code=code, module=mod, action=act, label=lbl, level=lvl)
                db.session.add(p)
            created_perms.append(p)
        db.session.commit()

        admin_role = Role.query.filter_by(slug="super_admin").first()
        if admin_role:
            admin_role.permissions = created_perms
            db.session.commit()

        click.echo("مجوزها و نقش‌های پایه با موفقیت ثبت شدند.")

    @app.cli.command("seed-master")
    def seed_master():
        from app.modules.master_data.models import Province, District, UnitOfMeasure, Tag

        tehran = Province.query.filter_by(name="تهران").first()
        if not tehran:
            tehran = Province(name="تهران", is_active=True)
            db.session.add(tehran)
            db.session.flush()
            for d_name in ["منطقه ۱", "منطقه ۲", "منطقه ۳", "منطقه ۴", "منطقه ۵", "شهریار", "اسلام‌شهر"]:
                db.session.add(District(province_id=tehran.id, name=d_name, is_active=True))

        for u_name, sym in [("عدد", "عدد"), ("متر", "متر"), ("دستگاه", "دستگاه"), ("کیلوگرم", "kg"), ("خدمت", "سرویس")]:
            if not UnitOfMeasure.query.filter_by(name=u_name).first():
                db.session.add(UnitOfMeasure(name=u_name, symbol=sym, is_active=True))

        for t_name, col in [("فوری", "#dc2626"), ("VIP", "#7c3aed"), ("نیازمند کارشناسی", "#d97706"), ("گارانتی", "#059669")]:
            if not Tag.query.filter_by(name=t_name).first():
                db.session.add(Tag(name=t_name, color=col, is_active=True))

        db.session.commit()
        click.echo("داده‌های اولیه اطلاعات پایه (استان‌ها، واحدها و برچسب‌ها) ثبت شدند.")


    # Phase 9: Ensure runtime directories, structured file logging & CLI diagnostics
    import logging
    from logging.handlers import RotatingFileHandler
    from flask import render_template as _render_tpl

    for _d in (
        app.config.get("UPLOAD_FOLDER"),
        app.config.get("BACKUP_FOLDER"),
        app.config.get("LOG_FOLDER"),
    ):
        if _d:
            os.makedirs(_d, exist_ok=True)

    log_dir = app.config.get("LOG_FOLDER")
    if log_dir and not app.debug:
        file_handler = RotatingFileHandler(
            os.path.join(log_dir, "erp_app.log"),
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        ))
        file_handler.setLevel(logging.INFO)
        app.logger.addHandler(file_handler)
        app.logger.setLevel(logging.INFO)

    @app.errorhandler(404)
    def handle_404(err):
        return (
            '<div style="direction:rtl;font-family:tahoma,sans-serif;padding:40px;text-align:center;">'
            '<h2>۴۰۴ — صفحه یا مسیر مورد نظر یافت نشد</h2>'
            '<p><a href="/">بازگشت به داشبورد</a></p></div>',
            404,
        )

    @app.errorhandler(500)
    def handle_500(err):
        db.session.rollback()
        app.logger.exception("Unhandled 500 error: %s", err)
        return (
            '<div style="direction:rtl;font-family:tahoma,sans-serif;padding:40px;text-align:center;">'
            '<h2>۵۰۰ — خطای داخلی سرور</h2>'
            '<p>خطایی رخ داد و تراکنش دیتابیس بازگردانی شد. جزئیات در لاگ سیستم ثبت گردید.</p>'
            '<p><a href="/">بازگشت به داشبورد</a></p></div>',
            500,
        )

    @app.cli.command("check-system")
    def check_system_command():
        """Run technical health and database diagnostics."""
        from app.modules.ops.services import collect_system_diagnostics
        diag = collect_system_diagnostics()
        print("DB OK:", diag["db_health"]["ok"], "-", diag["db_health"]["message"])
        print("Storage Writable:", diag["storage_health"]["ok"], "| Dir:", diag["storage_health"]["upload_dir"])
        print("Counts:", diag["counts"])

    return app
