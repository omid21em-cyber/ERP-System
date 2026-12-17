from app.extensions import db
from app.modules.core.models import BaseModel


class Department(BaseModel):
    __tablename__ = "departments"

    name = db.Column(db.String(100), unique=True, nullable=False)
    code = db.Column(db.String(40), unique=True, nullable=True)
    description = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    users = db.relationship("User", backref="department", lazy="dynamic", foreign_keys="User.department_id")


class JobTitle(BaseModel):
    __tablename__ = "job_titles"

    title = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    users = db.relationship("User", backref="job_title", lazy="dynamic", foreign_keys="User.job_title_id")
