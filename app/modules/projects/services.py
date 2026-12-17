import json
from datetime import datetime
from sqlalchemy import or_
from app.extensions import db
from app.modules.projects.models import Project, ProjectOwnershipHistory
from app.modules.core.services import log_audit

STATUS_LABELS = {
    "active": "فعال",
    "on_hold": "متوقف / در انتظار",
    "completed": "تکمیل‌شده",
    "cancelled": "لغوشده",
}

STAGE_LABELS = {
    "intake": "ثبت و ارزیابی اولیه",
    "site_survey": "بازدید و کارشناسی محل",
    "quoting": "پیش‌فاکتور و توافق مالی",
    "execution": "تامین، انبار و اجرا",
    "handover": "تحویل و پشتیبانی",
}

HEALTH_LABELS = {
    "green": "سالم (Green)",
    "yellow": "نیازمند توجه (Yellow)",
    "red": "بحرانی / پرریسک (Red)",
}


def generate_project_code() -> str:
    last = Project.query.order_by(Project.id.desc()).first()
    next_num = (last.id + 1) if last else 1
    year_prefix = datetime.utcnow().strftime("%y")
    candidate = f"PRJ-{year_prefix}-{next_num:04d}"
    while Project.query.filter_by(code=candidate).first():
        next_num += 1
        candidate = f"PRJ-{year_prefix}-{next_num:04d}"
    return candidate


def check_electricity_bill_unique(bill_id: str, exclude_project_id=None):
    cleaned = (bill_id or "").strip()
    if not cleaned:
        return True, None
    q = Project.query.filter(Project.electricity_bill_id == cleaned)
    if exclude_project_id:
        q = q.filter(Project.id != exclude_project_id)
    existing = q.first()
    if existing:
        return False, f"شناسه قبض برق «{cleaned}» قبلاً در پروژه «{existing.code} - {existing.title}» ثبت شده است."
    return True, cleaned


def recompute_project_state(project: Project, actor=None, commit: bool = True):
    """Automatically computes status, stage, health, and human-readable health reasons."""
    reasons = []
    red_flags = 0
    yellow_flags = 0

    # Determine status
    if project.status not in ("on_hold", "completed", "cancelled"):
        project.status = "active"

    # Determine stage heuristically from completeness
    if project.status == "completed":
        project.stage = "handover"
    elif project.client_type == "customer" and project.electricity_bill_id:
        project.stage = "execution"
    elif project.electricity_bill_id or (project.province_id and project.address):
        project.stage = "site_survey"
    else:
        project.stage = "intake"

    # Evaluate health & reasons
    if project.status == "cancelled":
        reasons.append("پروژه در وضعیت لغوشده قرار دارد.")
        red_flags += 1
    elif project.status == "on_hold":
        reasons.append("پروژه در وضعیت متوقف / در انتظار است.")
        yellow_flags += 1

    if not project.owner_id:
        reasons.append("مسئول / مالک پروژه تعیین نشده است.")
        red_flags += 1

    if not project.electricity_bill_id:
        reasons.append("شناسه قبض برق هنوز ثبت نشده است.")
        yellow_flags += 1

    if not project.province_id or not project.district_id:
        reasons.append("موقعیت جغرافیایی (استان و منطقه) کامل نیست.")
        yellow_flags += 1

    if not project.mobile:
        reasons.append("شماره موبایل تماس اصلی ثبت نشده است.")
        red_flags += 1

    if project.status == "active" and not reasons:
        reasons.append("اطلاعات پایه، موقعیت، شناسه قبض و مسئول پروژه کامل و در مسیر نرمال است.")

    if red_flags > 0:
        project.health = "red"
    elif yellow_flags > 0:
        project.health = "yellow"
    else:
        project.health = "green"

    project.health_reasons_json = json.dumps(reasons, ensure_ascii=False)
    project.last_state_evaluated_at = datetime.utcnow()

    if commit:
        db.session.commit()
        if actor:
            log_audit(
                module="projects",
                action="PROJECT_STATE_EVALUATED",
                description=f"محاسبه وضعیت پروژه {project.code}: status={project.status}, stage={project.stage}, health={project.health}",
                entity_type="Project",
                entity_id=project.id,
                actor=actor,
            )
    return project


def get_health_reasons(project: Project) -> list:
    try:
        data = json.loads(project.health_reasons_json or "[]")
        return data if isinstance(data, list) else []
    except Exception:
        return []


def transfer_project_ownership(project: Project, to_user_id: int, reason: str, actor):
    reason = (reason or "").strip()
    if not to_user_id:
        return False, "انتخاب مسئول جدید الزامی است."
    if not reason:
        return False, "ذکر دلیل انتقال مالکیت پروژه الزامی است."

    prev_owner_id = project.owner_id
    if prev_owner_id == to_user_id:
        return False, "مسئول انتخاب‌شده هم‌اکنون مالک فعلی این پروژه است."

    history = ProjectOwnershipHistory(
        project_id=project.id,
        from_user_id=prev_owner_id,
        to_user_id=to_user_id,
        changed_by_id=actor.id if actor else None,
        reason=reason,
    )
    project.owner_id = to_user_id
    db.session.add(history)
    recompute_project_state(project, actor=actor, commit=True)

    log_audit(
        module="projects",
        action="PROJECT_OWNERSHIP_TRANSFERRED",
        description=f"انتقال مالکیت پروژه {project.code} از کاربر #{prev_owner_id} به کاربر #{to_user_id} | دلیل: {reason}",
        entity_type="Project",
        entity_id=project.id,
        actor=actor,
    )
    return True, "مالکیت پروژه با موفقیت منتقل و در تاریخچه ثبت شد."

def filter_projects(q="", search="", status="", stage="", health="", owner_id=""):
    """
    فیلتر پروژه‌ها بر اساس پارامترهای جستجو.
    
    پارامترها:
    - q: عبارت جستجو (از request.args.get("q"))
    - search: نام جایگزین برای q (سازگاری عقب‌رو)
    - status: وضعیت پروژه (active, on_hold, completed, cancelled)
    - stage: مرحله پروژه (intake, site_survey, quoting, execution, handover)
    - health: وضعیت سلامت (green, yellow, red)
    - owner_id: شناسه مالک پروژه
    """
    # پشتیبانی از هر دو نام پارامتر (q و search)
    search = q or search

    query = Project.query.filter(Project.is_archived.is_(False))

    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Project.code.ilike(s),
                Project.title.ilike(s),
                Project.contact_name.ilike(s),
                Project.mobile.ilike(s),
                Project.electricity_bill_id.ilike(s),
            )
        )

    if status:
        query = query.filter(Project.status == status)

    if stage:
        query = query.filter(Project.stage == stage)

    if health:
        query = query.filter(Project.health == health)

    if owner_id:
        try:
            query = query.filter(Project.owner_id == int(owner_id))
        except ValueError:
            pass

    return query.order_by(Project.id.desc()).all()