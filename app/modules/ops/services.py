import os
import shutil
import zipfile
from datetime import datetime
from flask import current_app
from sqlalchemy import text
from app.extensions import db
from app.modules.core.services import log_audit


def get_database_health():
    try:
        db.session.execute(text("SELECT 1"))
        db_url = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
        backend = db_url.split("://", 1)[0] if "://" in db_url else "unknown"
        return {"ok": True, "backend": backend, "message": "اتصال دیتابیس برقرار و سالم است."}
    except Exception as exc:
        return {"ok": False, "backend": "unknown", "message": f"خطا در اتصال دیتابیس: {exc}"}


def get_storage_health():
    upload_dir = current_app.config.get("UPLOAD_FOLDER")
    backup_dir = current_app.config.get("BACKUP_FOLDER")
    log_dir = current_app.config.get("LOG_FOLDER")

    for d in (upload_dir, backup_dir, log_dir):
        if d:
            os.makedirs(d, exist_ok=True)

    writable = os.access(upload_dir, os.W_OK) if upload_dir else False
    disk_usage = None
    try:
        usage = shutil.disk_usage(upload_dir or "/")
        disk_usage = {
            "total_gb": round(usage.total / (1024 ** 3), 2),
            "used_gb": round(usage.used / (1024 ** 3), 2),
            "free_gb": round(usage.free / (1024 ** 3), 2),
            "used_percent": round((usage.used / usage.total) * 100, 1) if usage.total else 0,
        }
    except Exception:
        disk_usage = None

    return {
        "ok": writable,
        "upload_dir": upload_dir,
        "backup_dir": backup_dir,
        "log_dir": log_dir,
        "writable": writable,
        "disk_usage": disk_usage,
    }


def collect_system_diagnostics():
    db_health = get_database_health()
    storage_health = get_storage_health()

    counts = {}
    if db_health["ok"]:
        from app.modules.auth.models import User
        from app.modules.roles.models import Role
        from app.modules.master_data.models import CatalogItem
        from app.modules.projects.models import Project
        from app.modules.tasks.models import Task
        from app.modules.site_survey.models import SiteSurvey
        from app.modules.quoting_invoicing.models import Quote, Invoice
        from app.modules.inventory.models import Warehouse, StockMovement

        counts = {
            "users": User.query.count(),
            "roles": Role.query.count(),
            "catalog_items": CatalogItem.query.count(),
            "projects": Project.query.count(),
            "tasks": Task.query.count(),
            "surveys": SiteSurvey.query.count(),
            "quotes": Quote.query.count(),
            "invoices": Invoice.query.count(),
            "warehouses": Warehouse.query.count(),
            "movements": StockMovement.query.count(),
        }

    env_checks = {
        "secret_key_customized": current_app.config.get("SECRET_KEY") != "dev-secret-key-erp-2026",
        "session_cookie_httponly": bool(current_app.config.get("SESSION_COOKIE_HTTPONLY")),
        "session_cookie_secure": bool(current_app.config.get("SESSION_COOKIE_SECURE")),
        "env_name": current_app.config.get("ENV_NAME", "development"),
        "app_version": current_app.config.get("APP_VERSION", "0.9.0-phase9"),
    }

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "db_health": db_health,
        "storage_health": storage_health,
        "counts": counts,
        "env_checks": env_checks,
    }


def create_storage_backup(actor=None):
    storage_dir = current_app.config.get("UPLOAD_FOLDER")
    backup_dir = current_app.config.get("BACKUP_FOLDER")
    os.makedirs(storage_dir, exist_ok=True)
    os.makedirs(backup_dir, exist_ok=True)

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    archive_name = f"storage_backup_{ts}.zip"
    archive_path = os.path.join(backup_dir, archive_name)

    file_count = 0
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(storage_dir):
            for fn in sorted(files):
                full_p = os.path.join(root, fn)
                rel_p = os.path.relpath(full_p, storage_dir)
                zf.write(full_p, rel_p)
                file_count += 1

    log_audit(
        module="ops",
        action="STORAGE_BACKUP_CREATED",
        description=f"ایجاد نسخه پشتیبان فایل‌های سیستم ({archive_name}) شامل {file_count} فایل",
        entity_type="BackupArchive",
        entity_id=None,
        actor=actor,
    )
    return archive_path, file_count


def list_backups():
    backup_dir = current_app.config.get("BACKUP_FOLDER")
    if not backup_dir or not os.path.exists(backup_dir):
        return []
    items = []
    for fn in sorted(os.listdir(backup_dir), reverse=True):
        if fn.endswith(".zip"):
            p = os.path.join(backup_dir, fn)
            st = os.stat(p)
            items.append({
                "filename": fn,
                "size_kb": round(st.st_size / 1024, 1),
                "modified_at": datetime.utcfromtimestamp(st.st_mtime),
            })
    return items
