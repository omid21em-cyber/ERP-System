from datetime import datetime
from decimal import Decimal
from app.extensions import db
from app.modules.core.models import BaseModel


class Quote(BaseModel):
    """پیش‌فاکتور مرتبط با پروژه و (اختیاری) گزارش بازدید محل."""
    __tablename__ = "quotes"

    quote_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    survey_id = db.Column(db.Integer, db.ForeignKey("site_surveys.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    title = db.Column(db.String(180), nullable=False)
    status = db.Column(db.String(30), default="draft", nullable=False, index=True)
    # draft, pending_approval, approved, rejected, converted, expired, cancelled

    issue_date = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    valid_until = db.Column(db.Date, nullable=True)

    # Discount & Tax configuration
    discount_type = db.Column(db.String(20), default="amount", nullable=False)  # amount, percent
    discount_value = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    tax_rate = db.Column(db.Numeric(6, 2), default=Decimal("10.00"), nullable=False)  # percentage e.g. 10.00

    # Cached / persisted calculated totals
    subtotal_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    discount_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    taxable_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    tax_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    total_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)

    notes = db.Column(db.Text, nullable=True)
    terms_and_conditions = db.Column(db.Text, nullable=True)

    # Approval workflow metadata
    submitted_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    submitted_at = db.Column(db.DateTime, nullable=True)
    approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at = db.Column(db.DateTime, nullable=True)
    approval_note = db.Column(db.Text, nullable=True)

    project = db.relationship("Project", backref=db.backref("quotes", lazy="dynamic", order_by="Quote.id.desc()"))
    survey = db.relationship("SiteSurvey", backref=db.backref("quotes", lazy="dynamic"))
    created_by = db.relationship("User", foreign_keys=[created_by_id], backref="created_quotes")
    submitted_by = db.relationship("User", foreign_keys=[submitted_by_id])
    approved_by = db.relationship("User", foreign_keys=[approved_by_id])

    items = db.relationship(
        "QuoteItem",
        backref="quote",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="QuoteItem.sort_order.asc(), QuoteItem.id.asc()",
    )
    invoices = db.relationship(
        "Invoice",
        backref="quote",
        lazy="dynamic",
        order_by="Invoice.id.desc()",
    )


class QuoteItem(BaseModel):
    """ردیف اقلام پیش‌فاکتور."""
    __tablename__ = "quote_items"

    quote_id = db.Column(db.Integer, db.ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False, index=True)
    catalog_item_id = db.Column(db.Integer, db.ForeignKey("catalog_items.id", ondelete="SET NULL"), nullable=True)
    survey_item_id = db.Column(db.Integer, db.ForeignKey("site_survey_items.id", ondelete="SET NULL"), nullable=True)

    sort_order = db.Column(db.Integer, default=1, nullable=False)
    item_name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    quantity = db.Column(db.Numeric(12, 2), default=Decimal("1.00"), nullable=False)
    unit_label = db.Column(db.String(40), default="عدد", nullable=False)
    unit_price = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    item_discount = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    line_total = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)

    catalog_item = db.relationship("CatalogItem")
    survey_item = db.relationship("SiteSurveyItem")


class Invoice(BaseModel):
    """فاکتور صادرشده از پیش‌فاکتور یا مستقیم برای پروژه."""
    __tablename__ = "invoices"

    invoice_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    quote_id = db.Column(db.Integer, db.ForeignKey("quotes.id", ondelete="SET NULL"), nullable=True, index=True)
    issued_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    title = db.Column(db.String(180), nullable=False)
    status = db.Column(db.String(30), default="draft", nullable=False, index=True)
    # draft, issued, partially_paid, paid, cancelled

    issue_date = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    due_date = db.Column(db.Date, nullable=True)

    discount_type = db.Column(db.String(20), default="amount", nullable=False)  # amount, percent
    discount_value = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    tax_rate = db.Column(db.Numeric(6, 2), default=Decimal("10.00"), nullable=False)

    subtotal_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    discount_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    taxable_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    tax_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    total_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)

    paid_amount = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)
    balance_due = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)

    notes = db.Column(db.Text, nullable=True)

    project = db.relationship("Project", backref=db.backref("invoices", lazy="dynamic", order_by="Invoice.id.desc()"))
    issued_by = db.relationship("User", foreign_keys=[issued_by_id], backref="issued_invoices")

    items = db.relationship(
        "InvoiceItem",
        backref="invoice",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="InvoiceItem.sort_order.asc(), InvoiceItem.id.asc()",
    )
    payments = db.relationship(
        "InvoicePayment",
        backref="invoice",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="InvoicePayment.payment_date.desc(), InvoicePayment.id.desc()",
    )


class InvoiceItem(BaseModel):
    """ردیف اقلام فاکتور."""
    __tablename__ = "invoice_items"

    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    catalog_item_id = db.Column(db.Integer, db.ForeignKey("catalog_items.id", ondelete="SET NULL"), nullable=True)

    sort_order = db.Column(db.Integer, default=1, nullable=False)
    item_name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    quantity = db.Column(db.Numeric(12, 2), default=Decimal("1.00"), nullable=False)
    unit_label = db.Column(db.String(40), default="عدد", nullable=False)
    unit_price = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    item_discount = db.Column(db.Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    line_total = db.Column(db.Numeric(16, 2), default=Decimal("0.00"), nullable=False)

    catalog_item = db.relationship("CatalogItem")


class InvoicePayment(BaseModel):
    """ثبت پرداخت‌های انجام‌شده برای فاکتور."""
    __tablename__ = "invoice_payments"

    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    received_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    amount = db.Column(db.Numeric(16, 2), nullable=False)
    payment_method = db.Column(db.String(30), default="bank_transfer", nullable=False)
    # cash, bank_transfer, pos, cheque, online
    reference_code = db.Column(db.String(100), nullable=True)
    payment_date = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    notes = db.Column(db.String(255), nullable=True)
    is_voided = db.Column(db.Boolean, default=False, nullable=False)

    received_by = db.relationship("User", foreign_keys=[received_by_id], backref="recorded_payments")
