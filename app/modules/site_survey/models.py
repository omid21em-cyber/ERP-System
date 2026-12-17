from datetime import datetime
from app.extensions import db
from app.modules.core.models import BaseModel


class SiteSurvey(BaseModel):
    __tablename__ = "site_surveys"

    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    surveyor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    survey_date = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    status = db.Column(db.String(20), default="draft", nullable=False, index=True)  # draft, submitted, approved, rejected

    site_condition = db.Column(db.Text, nullable=True)
    estimated_capacity = db.Column(db.String(120), nullable=True)
    technical_notes = db.Column(db.Text, nullable=True)
    summary_findings = db.Column(db.Text, nullable=True)

    review_note = db.Column(db.Text, nullable=True)
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = db.Column(db.DateTime, nullable=True)

    project = db.relationship("Project", backref=db.backref("site_surveys", lazy="dynamic", order_by="SiteSurvey.id.desc()"))
    task = db.relationship("Task", backref="site_surveys")
    surveyor = db.relationship("User", foreign_keys=[surveyor_id], backref="conducted_surveys")
    reviewed_by = db.relationship("User", foreign_keys=[reviewed_by_id])

    items = db.relationship(
        "SiteSurveyItem",
        backref="survey",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="SiteSurveyItem.id.asc()",
    )
    attachments = db.relationship(
        "SiteSurveyAttachment",
        backref="survey",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="SiteSurveyAttachment.id.desc()",
    )


class SiteSurveyItem(BaseModel):
    __tablename__ = "site_survey_items"

    survey_id = db.Column(db.Integer, db.ForeignKey("site_surveys.id", ondelete="CASCADE"), nullable=False, index=True)
    catalog_item_id = db.Column(db.Integer, db.ForeignKey("catalog_items.id", ondelete="SET NULL"), nullable=True)
    item_name = db.Column(db.String(180), nullable=False)
    quantity = db.Column(db.Numeric(12, 2), default=1, nullable=False)
    unit_label = db.Column(db.String(40), default="عدد", nullable=False)
    notes = db.Column(db.String(255), nullable=True)

    catalog_item = db.relationship("CatalogItem")


class SiteSurveyAttachment(BaseModel):
    __tablename__ = "site_survey_attachments"

    survey_id = db.Column(db.Integer, db.ForeignKey("site_surveys.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    mime_type = db.Column(db.String(100), nullable=True)
    file_size = db.Column(db.Integer, default=0, nullable=False)
    caption = db.Column(db.String(255), nullable=True)
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    uploaded_by = db.relationship("User", foreign_keys=[uploaded_by_id])
