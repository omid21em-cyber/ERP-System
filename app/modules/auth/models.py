from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app.extensions import db
from app.modules.core.models import BaseModel
from app.utils.jalali import utc_now

# Many-to-Many association between Users and Roles
user_roles = db.Table(
    "user_roles",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("role_id", db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)

# Many-to-Many association between Roles and Permissions
role_permissions = db.Table(
    "role_permissions",
    db.Column("role_id", db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    db.Column("permission_id", db.Integer, db.ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Permission(BaseModel):
    __tablename__ = "permissions"

    code = db.Column(db.String(100), unique=True, nullable=False, index=True)  # e.g., projects.view
    module = db.Column(db.String(50), nullable=False, index=True)
    action = db.Column(db.String(50), nullable=False)
    label = db.Column(db.String(120), nullable=False)
    level = db.Column(db.Integer, default=1, nullable=False)  # 1: Basic, 2: Operational, 3: Admin


class Role(BaseModel):
    __tablename__ = "roles"

    name = db.Column(db.String(80), unique=True, nullable=False)
    slug = db.Column(db.String(80), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), nullable=True)
    is_system_protected = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    permissions = db.relationship("Permission", secondary=role_permissions, lazy="subquery")


class UserDirectPermission(BaseModel):
    """Allow-only direct & optional temporary permissions per user (Part 10)."""
    __tablename__ = "user_direct_permissions"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    permission_id = db.Column(db.Integer, db.ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False)
    starts_at = db.Column(db.DateTime(timezone=True), nullable=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    granted_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    permission = db.relationship("Permission")


class User(BaseModel, UserMixin):
    __tablename__ = "users"

    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)

    # Personal Info
    first_name = db.Column(db.String(80), nullable=False)
    last_name = db.Column(db.String(80), nullable=False)
    gender = db.Column(db.String(20), nullable=True)
    birth_date = db.Column(db.Date, nullable=True)
    national_id = db.Column(db.String(20), unique=True, nullable=True)
    mobile = db.Column(db.String(20), nullable=True, index=True)
    email = db.Column(db.String(120), nullable=True)
    address = db.Column(db.Text, nullable=True)
    avatar_path = db.Column(db.String(255), nullable=True)

    # Employment Info (Prepared for Phase 2)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    job_title_id = db.Column(db.Integer, db.ForeignKey("job_titles.id", ondelete="SET NULL"), nullable=True)
    employee_code = db.Column(db.String(40), unique=True, nullable=True)
    employment_start_date = db.Column(db.Date, nullable=True)

    # Status & Security Controls
    status = db.Column(db.String(20), default="active", nullable=False, index=True)  # active, inactive, locked
    must_change_password = db.Column(db.Boolean, default=True, nullable=False)
    failed_login_attempts = db.Column(db.Integer, default=0, nullable=False)
    locked_until = db.Column(db.DateTime(timezone=True), nullable=True)
    force_password_change_after_unlock = db.Column(db.Boolean, default=False, nullable=False)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)

    roles = db.relationship("Role", secondary=user_roles, lazy="subquery", backref=db.backref("users", lazy="dynamic"))
    direct_permissions = db.relationship(
        "UserDirectPermission",
        foreign_keys=[UserDirectPermission.user_id],
        backref="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def is_active(self):
        return self.status == "active"

    @property
    def is_super_admin(self):
        return any(r.slug == "super_admin" and r.is_active for r in self.roles)

    def set_password(self, raw_password: str):
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def effective_permission_codes(self) -> set:
        if not self.is_active:
            return set()
        if self.is_super_admin:
            return {"*"}

        codes = set()
        for role in self.roles:
            if role.is_active:
                for perm in role.permissions:
                    codes.add(perm.code)

        now = utc_now()
        for dp in self.direct_permissions:
            if dp.starts_at and now < dp.starts_at:
                continue
            if dp.expires_at and now > dp.expires_at:
                continue
            codes.add(dp.permission.code)
        return codes

    def has_permission(self, permission_code: str) -> bool:
        codes = self.effective_permission_codes()
        return "*" in codes or permission_code in codes


class UserSession(BaseModel):
    """Tracks single active session per user, idle timeout, and max session duration."""
    __tablename__ = "user_sessions"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_token = db.Column(db.String(128), unique=True, nullable=False, index=True)
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    last_activity_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)
    max_expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    extended_once = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)
    ended_at = db.Column(db.DateTime(timezone=True), nullable=True)
    end_reason = db.Column(db.String(60), nullable=True)  # logout, idle_timeout, max_duration, revoked

    user = db.relationship("User", backref=db.backref("sessions", lazy="dynamic"))


class LoginHistory(db.Model):
    __tablename__ = "login_history"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    username_entered = db.Column(db.String(80), nullable=False)
    result = db.Column(db.String(30), nullable=False)  # SUCCESS, FAILED_PASSWORD, LOCKED, INACTIVE, ACTIVE_SESSION_EXISTS
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False, index=True)
