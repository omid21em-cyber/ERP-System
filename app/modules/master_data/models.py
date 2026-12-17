from app.extensions import db
from app.modules.core.models import BaseModel


class Province(BaseModel):
    __tablename__ = "provinces"

    name = db.Column(db.String(80), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    districts = db.relationship("District", backref="province", lazy="dynamic", cascade="all, delete-orphan")


class District(BaseModel):
    __tablename__ = "districts"

    province_id = db.Column(db.Integer, db.ForeignKey("provinces.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    __table_args__ = (db.UniqueConstraint("province_id", "name", name="uq_province_district_name"),)


class ActivityType(BaseModel):
    __tablename__ = "activity_types"

    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class Guild(BaseModel):
    __tablename__ = "guilds"

    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class LeadSource(BaseModel):
    __tablename__ = "lead_sources"

    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class Referrer(BaseModel):
    __tablename__ = "referrers"

    full_name = db.Column(db.String(120), nullable=False)
    referrer_type = db.Column(db.String(30), default="referrer", nullable=False)
    mobile = db.Column(db.String(25), nullable=True, index=True)
    commission_note = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class UnitOfMeasure(BaseModel):
    __tablename__ = "units_of_measure"

    name = db.Column(db.String(50), unique=True, nullable=False)
    symbol = db.Column(db.String(20), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class Tag(BaseModel):
    __tablename__ = "tags"

    name = db.Column(db.String(60), unique=True, nullable=False)
    color = db.Column(db.String(20), default="#1e40af", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)


class ItemCategory(BaseModel):
    __tablename__ = "item_categories"

    name = db.Column(db.String(100), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey("item_categories.id", ondelete="SET NULL"), nullable=True, index=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    parent = db.relationship("ItemCategory", remote_side="ItemCategory.id", backref="children")


class CatalogItem(BaseModel):
    __tablename__ = "catalog_items"

    code = db.Column(db.String(60), unique=True, nullable=False, index=True)
    name = db.Column(db.String(160), nullable=False, index=True)
    item_type = db.Column(db.String(30), default="main_product", nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("item_categories.id", ondelete="SET NULL"), nullable=True)
    unit_id = db.Column(db.Integer, db.ForeignKey("units_of_measure.id", ondelete="SET NULL"), nullable=True)
    base_price = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    min_stock = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    track_serial = db.Column(db.Boolean, default=False, nullable=False)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    category = db.relationship("ItemCategory", backref="items")
    unit = db.relationship("UnitOfMeasure", backref="items")
