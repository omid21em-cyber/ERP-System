from sqlalchemy.dialects.postgresql import JSONB
from app.extensions import db
from app.utils.jalali import utc_now


class BaseModel(db.Model):
    __abstract__ = True

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class SystemSetting(BaseModel):
    __tablename__ = "system_settings"

    key = db.Column(db.String(100), unique=True, nullable=False, index=True)
    value = db.Column(db.Text, nullable=True)
    value_type = db.Column(db.String(20), default="string", nullable=False)  # string, int, bool, json
    category = db.Column(db.String(50), default="general", nullable=False)
    description = db.Column(db.String(255), nullable=True)


class AuditLog(db.Model):
    """Immutable Audit Log (Part 25): Cannot be edited or deleted through the application."""
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_username = db.Column(db.String(80), nullable=True)
    module = db.Column(db.String(60), nullable=False, index=True)
    action = db.Column(db.String(80), nullable=False, index=True)
    entity_type = db.Column(db.String(60), nullable=True, index=True)
    entity_id = db.Column(db.String(60), nullable=True, index=True)
    status = db.Column(db.String(20), default="SUCCESS", nullable=False)  # SUCCESS, FAILURE
    description = db.Column(db.Text, nullable=True)
    changes = db.Column(JSONB, nullable=True)  # {"field": {"old": ..., "new": ...}}
    ip_address = db.Column(db.String(45), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False, index=True)
