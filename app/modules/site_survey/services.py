import os
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from flask import current_app
from werkzeug.utils import secure_filename
from sqlalchemy import or_
from app.extensions import db
from app.modules.master_data.models import CatalogItem
from app.modules.site_survey.models import SiteSurvey, SiteSurveyItem, SiteSurveyAttachment
from app.modules.core.services import log_audit

SURVEY_STATUS_LABELS = {
    "draft": "پیش‌نویس",
    "submitted": "ارسال‌شده برای بررسی",
    "approved": "تاییدشده",
    "rejected": "ردشده / نیازمند اصلاح",
}

ALLOWED_SURVEY_EXTENSIONS = {
    "png", "jpg", "jpeg", "webp", "gif",
    "pdf", "doc", "docx", "xls", "xlsx", "txt", "zip",
}


def allowed_survey_file(filename: str) -> bool:
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_SURVEY_EXTENSIONS


def parse_survey_datetime(raw_value: str):
    cleaned = (raw_value or "").strip()
    if not cleaned:
        return datetime.utcnow()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return datetime.utcnow()


def parse_decimal_qty(raw_qty: str, default: str = "1") -> Decimal:
    cleaned = (raw_qty or "").strip()
    if not cleaned:
        return Decimal(default)
    try:
        val = Decimal(cleaned)
        return val if val > 0 else Decimal(default)
    except InvalidOperation:
        return Decimal(default)


def add_survey_item(survey: SiteSurvey, catalog_item_id=None, item_name="", qty_raw="1", unit_label="عدد", notes="", actor=None):
    cat_item = db.session.get(CatalogItem, int(catalog_item_id)) if catalog_item_id else None
    final_name = (item_name or "").strip()
    final_unit = (unit_label or "").strip()

    if cat_item:
        if not final_name:
            final_name = f"{cat_item.code} - {cat_item.name}"
        if not final_unit and cat_item.unit:
            final_unit = cat_item.unit.name

    if not final_name:
        return False, "نام قلم یا انتخاب آیتم از کاتالوگ الزامی است."

    qty = parse_decimal_qty(qty_raw)
    item = SiteSurveyItem(
        survey_id=survey.id,
        catalog_item_id=cat_item.id if cat_item else None,
        item_name=final_name,
        quantity=qty,
        unit_label=final_unit or "عدد",
        notes=(notes or "").strip() or None,
    )
    db.session.add(item)
    db.session.commit()
    log_audit(
        module="site_survey",
        action="SURVEY_ITEM_ADDED",
        description=f"افزودن قلم «{final_name}» ({qty} {item.unit_label}) به بازدید #{survey.id}",
        entity_type="SiteSurvey",
        entity_id=survey.id,
        actor=actor,
    )
    return True, "قلم پیشنهادی / مورد نیاز با موفقیت به گزارش بازدید اضافه شد."


def save_survey_attachment(survey: SiteSurvey, file_storage, caption: str = "", actor=None):
    if not file_storage or not file_storage.filename:
        return False, "انتخاب فایل پیوست الزامی است."

    original_name = file_storage.filename.strip()
    if not allowed_survey_file(original_name):
        return False, "فرمت فایل مجاز نیست. فرمت‌های مجاز: تصویر (jpg, png, webp)، pdf، office، zip."

    safe_base = secure_filename(original_name) or "attachment"
    ext = safe_base.rsplit(".", 1)[1].lower() if "." in safe_base else ""
    unique_name = f"{uuid.uuid4().hex[:12]}_{safe_base}" if ext else f"{uuid.uuid4().hex[:12]}_{safe_base}"

    target_dir = os.path.join(current_app.config["UPLOAD_FOLDER"], "site_surveys", str(survey.project_id))
    os.makedirs(target_dir, exist_ok=True)
    full_path = os.path.join(target_dir, unique_name)
    file_storage.save(full_path)

    file_size = os.path.getsize(full_path) if os.path.exists(full_path) else 0
    att = SiteSurveyAttachment(
        survey_id=survey.id,
        original_filename=original_name,
        stored_filename=os.path.join("site_surveys", str(survey.project_id), unique_name),
        mime_type=file_storage.mimetype,
        file_size=file_size,
        caption=(caption or "").strip() or None,
        uploaded_by_id=actor.id if actor else None,
    )
    db.session.add(att)
    db.session.commit()
    log_audit(
        module="site_survey",
        action="SURVEY_ATTACHMENT_UPLOADED",
        description=f"پیوست فایل «{original_name}» به گزارش بازدید #{survey.id}",
        entity_type="SiteSurvey",
        entity_id=survey.id,
        actor=actor,
    )
    return True, "فایل پیوست با موفقیت بارگذاری شد."


def review_survey(survey: SiteSurvey, decision: str, review_note: str, actor):
    if decision not in ("submitted", "approved", "rejected"):
        return False, "وضعیت بررسی انتخاب‌شده معتبر نیست."

    survey.status = decision
    survey.review_note = (review_note or "").strip() or None
    survey.reviewed_by_id = actor.id if actor else None
    survey.reviewed_at = datetime.utcnow()
    db.session.commit()

    log_audit(
        module="site_survey",
        action="SURVEY_STATUS_CHANGED",
        description=f"تغییر وضعیت گزارش بازدید #{survey.id} به {SURVEY_STATUS_LABELS[decision]}",
        entity_type="SiteSurvey",
        entity_id=survey.id,
        actor=actor,
    )
    return True, f"وضعیت گزارش بازدید به «{SURVEY_STATUS_LABELS[decision]}» تغییر یافت."


def filter_surveys(q="", search="", status="", surveyor_id="", project_id=""):
    """
    فیلتر گزارش‌های بازدید و کارشناسی.
    
    پارامترها:
    - q: عبارت جستجو (از request.args.get("q") در routes)
    - search: نام جایگزین برای q (سازگاری عقب‌رو)
    - status: وضعیت گزارش (draft, submitted, approved, rejected)
    - surveyor_id: شناسه بازدیدکننده
    - project_id: شناسه پروژه
    """
    # پشتیبانی از هر دو نام پارامتر (q و search)
    search = q or search

    query = SiteSurvey.query

    if search:
        s = f"%{search.strip()}%"
        query = query.join(SiteSurvey.project).filter(
            or_(
                SiteSurvey.site_condition.ilike(s),
                SiteSurvey.technical_notes.ilike(s),
                SiteSurvey.summary_findings.ilike(s),
                SiteSurvey.estimated_capacity.ilike(s),
            )
        )

    if status:
        query = query.filter(SiteSurvey.status == status)

    if surveyor_id:
        try:
            query = query.filter(SiteSurvey.surveyor_id == int(surveyor_id))
        except ValueError:
            pass

    if project_id:
        try:
            query = query.filter(SiteSurvey.project_id == int(project_id))
        except ValueError:
            pass

    return query.order_by(SiteSurvey.id.desc()).all()