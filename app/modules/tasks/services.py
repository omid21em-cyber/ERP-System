from datetime import datetime, timedelta
from sqlalchemy import or_
from app.extensions import db
from app.modules.auth.models import User
from app.modules.tasks.models import Task, TaskHistory
from app.modules.core.services import log_audit

TASK_TYPE_LABELS = {
    "call": "تماس تلفنی",
    "visit": "بازدید حضوری",
    "follow_up": "پیگیری",
    "approval": "تاییدیه / بررسی",
    "general": "عمومی",
}

TASK_PRIORITY_LABELS = {
    "low": "کم",
    "medium": "متوسط",
    "high": "بالا",
    "urgent": "فوری",
}

TASK_STATUS_LABELS = {
    "todo": "در انتظار شروع",
    "in_progress": "در حال انجام",
    "done": "تکمیل‌شده",
    "cancelled": "لغوشده",
}


def is_task_overdue(task: Task, now=None) -> bool:
    if not task.due_at or task.status in ("done", "cancelled"):
        return False
    ref_now = now or datetime.utcnow()
    return task.due_at < ref_now


def is_task_due_soon(task: Task, hours: int = 24, now=None) -> bool:
    if not task.due_at or task.status in ("done", "cancelled"):
        return False
    ref_now = now or datetime.utcnow()
    if task.due_at < ref_now:
        return False
    return task.due_at <= (ref_now + timedelta(hours=hours))


def add_task_history(task: Task, action: str, from_val=None, to_val=None, note=None, actor=None):
    entry = TaskHistory(
        task_id=task.id,
        action=action,
        from_value=str(from_val) if from_val is not None else None,
        to_value=str(to_val) if to_val is not None else None,
        note=(note or "").strip() or None,
        actor_id=actor.id if actor else None,
    )
    db.session.add(entry)
    return entry


def parse_due_datetime(raw_value: str):
    cleaned = (raw_value or "").strip()
    if not cleaned:
        return None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return None


def update_task_status(task: Task, new_status: str, note: str, actor):
    if new_status not in TASK_STATUS_LABELS:
        return False, "وضعیت انتخاب‌شده معتبر نیست."

    old_status = task.status
    if old_status == new_status and not note:
        return False, "وضعیت وظیفه تغییری نکرده است."

    task.status = new_status
    if new_status == "done":
        task.completed_at = datetime.utcnow()
        if (note or "").strip():
            task.completion_note = note.strip()
    elif old_status == "done" and new_status != "done":
        task.completed_at = None

    add_task_history(
        task=task,
        action="completed" if new_status == "done" else ("cancelled" if new_status == "cancelled" else "status_changed"),
        from_val=TASK_STATUS_LABELS.get(old_status, old_status),
        to_val=TASK_STATUS_LABELS.get(new_status, new_status),
        note=note,
        actor=actor,
    )
    db.session.commit()
    log_audit(
        module="tasks",
        action="TASK_STATUS_UPDATED",
        description=f"تغییر وضعیت وظیفه #{task.id} ({task.title}) از {old_status} به {new_status}",
        entity_type="Task",
        entity_id=task.id,
        actor=actor,
    )
    return True, "وضعیت وظیفه با موفقیت به‌روزرسانی شد."


def reassign_task(task: Task, new_assignee_id: int, note: str, actor):
    note = (note or "").strip()
    if not new_assignee_id:
        return False, "انتخاب مسئول جدید الزامی است."
    new_user = db.session.get(User, new_assignee_id)
    if not new_user:
        return False, "کاربر مسئول انتخاب‌شده یافت نشد."
    if task.assignee_id == new_assignee_id:
        return False, "این کاربر هم‌اکنون مسئول انجام وظیفه است."

    old_user_label = task.assignee.full_name if task.assignee else "تعیین‌نشده"
    task.assignee_id = new_user.id
    add_task_history(
        task=task,
        action="reassigned",
        from_val=old_user_label,
        to_val=new_user.full_name,
        note=note or "ارجاع وظیفه به مسئول جدید",
        actor=actor,
    )
    db.session.commit()
    log_audit(
        module="tasks",
        action="TASK_REASSIGNED",
        description=f"ارجاع وظیفه #{task.id} از «{old_user_label}» به «{new_user.full_name}»",
        entity_type="Task",
        entity_id=task.id,
        actor=actor,
    )
    return True, f"وظیفه با موفقیت به «{new_user.full_name}» ارجاع شد."


def filter_tasks(search="", status="", priority="", assignee_id="", project_id="", scope="", current_user_id=None):
    now = datetime.utcnow()
    query = Task.query

    if search:
        s = f"%{search.strip()}%"
        query = query.filter(or_(Task.title.ilike(s), Task.description.ilike(s)))
    if status:
        query = query.filter(Task.status == status)
    if priority:
        query = query.filter(Task.priority == priority)
    if assignee_id:
        try:
            query = query.filter(Task.assignee_id == int(assignee_id))
        except ValueError:
            pass
    if project_id:
        try:
            query = query.filter(Task.project_id == int(project_id))
        except ValueError:
            pass

    if scope == "mine" and current_user_id:
        query = query.filter(Task.assignee_id == current_user_id)
    elif scope == "overdue":
        query = query.filter(
            Task.due_at.isnot(None),
            Task.due_at < now,
            Task.status.notin_(["done", "cancelled"]),
        )
    elif scope == "due_soon":
        query = query.filter(
            Task.due_at.isnot(None),
            Task.due_at >= now,
            Task.due_at <= (now + timedelta(hours=24)),
            Task.status.notin_(["done", "cancelled"]),
        )

    return query.order_by(Task.id.desc()).all()
