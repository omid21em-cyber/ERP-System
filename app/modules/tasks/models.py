from datetime import datetime
from app.extensions import db
from app.modules.core.models import BaseModel


class Task(BaseModel):
    __tablename__ = "tasks"

    title = db.Column(db.String(200), nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)

    task_type = db.Column(db.String(30), default="follow_up", nullable=False, index=True)  # call, visit, follow_up, approval, general
    priority = db.Column(db.String(20), default="medium", nullable=False, index=True)  # low, medium, high, urgent
    status = db.Column(db.String(20), default="todo", nullable=False, index=True)  # todo, in_progress, done, cancelled

    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    project_stage = db.Column(db.String(40), nullable=True)

    assignee_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    creator_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    due_at = db.Column(db.DateTime, nullable=True, index=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    completion_note = db.Column(db.Text, nullable=True)

    project = db.relationship("Project", backref=db.backref("tasks", lazy="dynamic", order_by="Task.id.desc()"))
    assignee = db.relationship("User", foreign_keys=[assignee_id], backref="assigned_tasks")
    creator = db.relationship("User", foreign_keys=[creator_id], backref="created_tasks")

    history = db.relationship(
        "TaskHistory",
        backref="task",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="TaskHistory.id.desc()",
    )


class TaskHistory(BaseModel):
    __tablename__ = "task_history"

    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    action = db.Column(db.String(40), nullable=False)  # created, status_changed, reassigned, completed, cancelled
    from_value = db.Column(db.String(160), nullable=True)
    to_value = db.Column(db.String(160), nullable=True)
    note = db.Column(db.String(300), nullable=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    actor = db.relationship("User", foreign_keys=[actor_id])
