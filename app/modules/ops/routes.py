import os
from flask import Blueprint, render_template, jsonify, redirect, url_for, flash, send_from_directory, current_app
from flask_login import login_required, current_user
from app.modules.core.services import permission_required
from app.modules.ops.services import (
    get_database_health,
    get_storage_health,
    collect_system_diagnostics,
    create_storage_backup,
    list_backups,
)

ops_bp = Blueprint("ops", __name__, url_prefix="/ops")


@ops_bp.route("/health")
def health_check():
    db_h = get_database_health()
    st_h = get_storage_health()
    overall_ok = db_h["ok"] and st_h["ok"]
    status_code = 200 if overall_ok else 503
    return jsonify({
        "status": "ok" if overall_ok else "degraded",
        "version": current_app.config.get("APP_VERSION", "0.9.0-phase9"),
        "database": db_h,
        "storage": {"ok": st_h["ok"], "writable": st_h["writable"]},
    }), status_code


@ops_bp.route("/")
@login_required
@permission_required("ops.view")
def index():
    diag = collect_system_diagnostics()
    backups = list_backups()
    return render_template("ops/index.html", diag=diag, backups=backups)


@ops_bp.route("/backups/create", methods=["POST"])
@login_required
@permission_required("ops.manage")
def make_backup():
    try:
        archive_path, file_count = create_storage_backup(actor=current_user)
        flash(f"نسخه پشتیبان «{os.path.basename(archive_path)}» با {file_count} فایل ایجاد شد.", "success")
    except Exception as exc:
        flash(f"خطا در ایجاد نسخه پشتیبان: {exc}", "danger")
    return redirect(url_for("ops.index"))


@ops_bp.route("/backups/download/<path:filename>")
@login_required
@permission_required("ops.manage")
def download_backup(filename):
    safe_name = os.path.basename(filename)
    backup_dir = current_app.config.get("BACKUP_FOLDER")
    full_path = os.path.join(backup_dir, safe_name)
    if not os.path.isfile(full_path):
        flash("فایل پشتیبان یافت نشد.", "danger")
        return redirect(url_for("ops.index"))
    return send_from_directory(backup_dir, safe_name, as_attachment=True)
