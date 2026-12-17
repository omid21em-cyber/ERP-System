from datetime import datetime
from app.extensions import db
from app.modules.core.models import BaseModel

project_tags = db.Table(
    "project_tags",
    db.Column("project_id", db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
    db.Column("tag_id", db.Integer, db.ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Project(BaseModel):
    __tablename__ = "projects"

    code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False, index=True)
    client_type = db.Column(db.String(20), default="lead", nullable=False)  # lead, customer
    contact_name = db.Column(db.String(140), nullable=False, index=True)
    mobile = db.Column(db.String(25), nullable=False, index=True)
    phone = db.Column(db.String(25), nullable=True)
    email = db.Column(db.String(120), nullable=True)

    # Unique electricity bill identifier across projects
    electricity_bill_id = db.Column(db.String(60), unique=True, nullable=True, index=True)

    province_id = db.Column(db.Integer, db.ForeignKey("provinces.id", ondelete="SET NULL"), nullable=True, index=True)
    district_id = db.Column(db.Integer, db.ForeignKey("districts.id", ondelete="SET NULL"), nullable=True, index=True)
    address = db.Column(db.Text, nullable=True)

    activity_type_id = db.Column(db.Integer, db.ForeignKey("activity_types.id", ondelete="SET NULL"), nullable=True)
    guild_id = db.Column(db.Integer, db.ForeignKey("guilds.id", ondelete="SET NULL"), nullable=True)
    lead_source_id = db.Column(db.Integer, db.ForeignKey("lead_sources.id", ondelete="SET NULL"), nullable=True)
    referrer_id = db.Column(db.Integer, db.ForeignKey("referrers.id", ondelete="SET NULL"), nullable=True)

    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    # Computed lifecycle fields
    status = db.Column(db.String(30), default="active", nullable=False, index=True)  # active, on_hold, completed, cancelled
    stage = db.Column(db.String(40), default="intake", nullable=False, index=True)  # intake, site_survey, quoting, execution, handover
    health = db.Column(db.String(15), default="yellow", nullable=False, index=True)  # green, yellow, red
    health_reasons_json = db.Column(db.Text, default="[]", nullable=False)
    last_state_evaluated_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    notes = db.Column(db.Text, nullable=True)
    is_archived = db.Column(db.Boolean, default=False, nullable=False)

    province = db.relationship("Province", backref="projects")
    district = db.relationship("District", backref="projects")
    activity_type = db.relationship("ActivityType", backref="projects")
    guild = db.relationship("Guild", backref="projects")
    lead_source = db.relationship("LeadSource", backref="projects")
    referrer = db.relationship("Referrer", backref="projects")
    owner = db.relationship("User", foreign_keys=[owner_id], backref="owned_projects")
    tags = db.relationship("Tag", secondary=project_tags, lazy="subquery", backref="projects")

    ownership_history = db.relationship(
        "ProjectOwnershipHistory",
        backref="project",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="ProjectOwnershipHistory.id.desc()",
    )


class ProjectOwnershipHistory(BaseModel):
    __tablename__ = "project_ownership_history"

    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    from_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    to_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reason = db.Column(db.String(300), nullable=False)

    from_user = db.relationship("User", foreign_keys=[from_user_id])
    to_user = db.relationship("User", foreign_keys=[to_user_id])
    changed_by = db.relationship("User", foreign_keys=[changed_by_id])
