from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.auth.models import User
from app.modules.projects.models import Project
from app.modules.tasks.models import Task
from app.modules.tasks.services import (
    TASK_TYPE_LABELS,
    TASK_PRIORITY_LABELS,
    TASK_STATUS_LABELS,
    is_task_overdue,
    is_task_due_soon,
    add_task_history,
    parse_due_datetime,
    update_task_status,
    reassign_task,
    filter_tasks,
)
from app.modules.core.services import permission_required, log_audit

tasks_bp = Blueprint("tasks", __name__, url_prefix="/tasks")


@tasks_bp.route("/")
@login_required
@permission_required("tasks.view")
def list_tasks():
    filters = {
        "q": request.args.get("q", "").strip(),
        "status": request.args.get("status", "").strip(),
        "priority": request.args.get("priority", "").strip(),
        "assignee_id": request.args.get("assignee_id", "").strip(),
        "project_id": request.args.get("project_id", "").strip(),
        "scope": request.args.get("scope", "").strip(),
    }
    tasks = filter_tasks(**filters, current_user_id=current_user.id)
    users = User.query.filter_by(status="active").order_by(User.first_name, User.last_name).all()
    projects = Project.query.filter(Project.is_archived.is_(False)).order_by(Project.id.desc()).all()

    meta_map = {
        t.id: {"overdue": is_task_overdue(t), "due_soon": is_task_due_soon(t)}
        for t in tasks
    }

    return render_template(
        "tasks/list.html",
        tasks=tasks,
        meta_map=meta_map,
        users=users,
        projects=projects,
        filters=filters,
        type_labels=TASK_TYPE_LABELS,
        priority_labels=TASK_PRIORITY_LABELS,
        status_labels=TASK_STATUS_LABELS,
    )


@tasks_bp.route("/create", methods=["POST"])
@login_required
@permission_required("tasks.create")
def create_task():
    title = request.form.get("title", "").strip()
    if not title:
        flash("عنوان وظیفه / پیگیری الزامی است.", "danger")
        return redirect(request.referrer or url_for("tasks.list_tasks"))

    project_id = int(request.form["project_id"]) if request.form.get("project_id") else None
    project = db.session.get(Project, project_id) if project_id else None
    assignee_id = int(request.form["assignee_id"]) if request.form.get("assignee_id") else current_user.id
    due_at = parse_due_datetime(request.form.get("due_at", ""))

    task = Task(
        title=title,
        description=request.form.get("description", "").strip() or None,
        task_type=request.form.get("task_type", "follow_up"),
        priority=request.form.get("priority", "medium"),
        status="todo",
        project_id=project.id if project else None,
        project_stage=project.stage if project else None,
        assignee_id=assignee_id,
        creator_id=current_user.id,
        due_at=due_at,
    )
    db.session.add(task)
    db.session.flush()

    add_task_history(
        task=task,
        action="created",
        to_val=TASK_STATUS_LABELS[task.status],
        note=f"ایجاد وظیفه از نوع {TASK_TYPE_LABELS.get(task.task_type, task.task_type)}",
        actor=current_user,
    )
    db.session.commit()

    log_audit(
        module="tasks",
        action="TASK_CREATED",
        description=f"ایجاد وظیفه #{task.id}: {task.title}",
        entity_type="Task",
        entity_id=task.id,
        actor=current_user,
    )
    flash("وظیفه / پیگیری جدید با موفقیت ثبت شد.", "success")

    if project and request.form.get("return_to_project") == "1":
        return redirect(url_for("projects.overview", project_id=project.id))
    return redirect(url_for("tasks.list_tasks"))


@tasks_bp.route("/<int:task_id>")
@login_required
@permission_required("tasks.view")
def detail(task_id):
    task = db.get_or_404(Task, task_id)
    users = User.query.filter_by(status="active").order_by(User.first_name, User.last_name).all()
    return render_template(
        "tasks/detail.html",
        task=task,
        overdue=is_task_overdue(task),
        due_soon=is_task_due_soon(task),
        users=users,
        type_labels=TASK_TYPE_LABELS,
        priority_labels=TASK_PRIORITY_LABELS,
        status_labels=TASK_STATUS_LABELS,
    )


@tasks_bp.route("/<int:task_id>/status", methods=["POST"])
@login_required
@permission_required("tasks.edit")
def change_status(task_id):
    task = db.get_or_404(Task, task_id)
    new_status = request.form.get("status", "").strip()
    note = request.form.get("note", "").strip()
    ok, msg = update_task_status(task, new_status, note, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("tasks.detail", task_id=task.id))


@tasks_bp.route("/<int:task_id>/reassign", methods=["POST"])
@login_required
@permission_required("tasks.assign")
def reassign(task_id):
    task = db.get_or_404(Task, task_id)
    new_assignee_id = int(request.form["assignee_id"]) if request.form.get("assignee_id") else None
    note = request.form.get("note", "").strip()
    ok, msg = reassign_task(task, new_assignee_id, note, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("tasks.detail", task_id=task.id))
