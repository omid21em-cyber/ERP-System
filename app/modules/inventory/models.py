from datetime import datetime
from decimal import Decimal
from app.extensions import db
from app.modules.core.models import BaseModel


class Warehouse(BaseModel):
    """انبار فیزیکی یا پروژه‌ای."""
    __tablename__ = "warehouses"

    code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False, index=True)
    warehouse_type = db.Column(db.String(30), default="main", nullable=False)  # main, project, transit, scrap
    manager_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    location = db.Column(db.String(200), nullable=True)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    manager = db.relationship("User", foreign_keys=[manager_id], backref="managed_warehouses")
    stocks = db.relationship("StockItem", backref="warehouse", lazy="dynamic", cascade="all, delete-orphan")
    movements = db.relationship(
    "StockMovement",
    foreign_keys="StockMovement.warehouse_id",
    backref="warehouse",
    lazy="dynamic",
    cascade="all, delete-orphan",
)
    reservations = db.relationship("StockReservation", backref="warehouse", lazy="dynamic", cascade="all, delete-orphan")


class StockItem(BaseModel):
    """موجودی لحظه‌ای هر قلم کاتالوگ در هر انبار."""
    __tablename__ = "stock_items"
    __table_args__ = (db.UniqueConstraint("warehouse_id", "catalog_item_id", name="uq_warehouse_catalog_stock"),)

    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    catalog_item_id = db.Column(db.Integer, db.ForeignKey("catalog_items.id", ondelete="CASCADE"), nullable=False, index=True)

    quantity_on_hand = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    quantity_reserved = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    avg_unit_cost = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    bin_location = db.Column(db.String(80), nullable=True)
    last_movement_at = db.Column(db.DateTime, nullable=True)

    catalog_item = db.relationship("CatalogItem", backref=db.backref("stock_items", lazy="dynamic"))

    @property
    def available_quantity(self) -> Decimal:
        avail = (self.quantity_on_hand or Decimal("0.00")) - (self.quantity_reserved or Decimal("0.00"))
        return avail if avail > Decimal("0.00") else Decimal("0.00")


class StockMovement(BaseModel):
    """ثبت حواله ورود، خروج، انتقال بین انبارها و تعدیل موجودی."""
    __tablename__ = "stock_movements"

    movement_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    movement_type = db.Column(db.String(30), nullable=False, index=True)
    # receipt (ورود/خرید), issue (خروج/مصرف), transfer (انتقال), adjustment (تعدیل/انبارگردانی)
    status = db.Column(db.String(20), default="confirmed", nullable=False, index=True)  # confirmed, cancelled

    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    target_warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True, index=True)
    catalog_item_id = db.Column(db.Integer, db.ForeignKey("catalog_items.id", ondelete="CASCADE"), nullable=False, index=True)

    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    quantity = db.Column(db.Numeric(14, 2), nullable=False)
    unit_cost = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    total_cost = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    serial_numbers = db.Column(db.Text, nullable=True)
    reference_code = db.Column(db.String(100), nullable=True)
    movement_date = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    notes = db.Column(db.Text, nullable=True)

    target_warehouse = db.relationship("Warehouse", foreign_keys=[target_warehouse_id])
    catalog_item = db.relationship("CatalogItem", backref=db.backref("stock_movements", lazy="dynamic"))
    project = db.relationship("Project", backref=db.backref("stock_movements", lazy="dynamic", order_by="StockMovement.id.desc()"))
    invoice = db.relationship("Invoice", backref=db.backref("stock_movements", lazy="dynamic"))
    created_by = db.relationship("User", foreign_keys=[created_by_id], backref="stock_movements")


class StockReservation(BaseModel):
    """رزرو موجودی برای پروژه یا فاکتور مشخص پیش از خروج قطعی."""
    __tablename__ = "stock_reservations"

    reservation_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    catalog_item_id = db.Column(db.Integer, db.ForeignKey("catalog_items.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True)
    reserved_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    quantity = db.Column(db.Numeric(14, 2), nullable=False)
    status = db.Column(db.String(20), default="active", nullable=False, index=True)  # active, fulfilled, released
    notes = db.Column(db.String(255), nullable=True)

    catalog_item = db.relationship("CatalogItem", backref=db.backref("stock_reservations", lazy="dynamic"))
    project = db.relationship("Project", backref=db.backref("stock_reservations", lazy="dynamic", order_by="StockReservation.id.desc()"))
    invoice = db.relationship("Invoice", backref=db.backref("stock_reservations", lazy="dynamic"))
    reserved_by = db.relationship("User", foreign_keys=[reserved_by_id])
