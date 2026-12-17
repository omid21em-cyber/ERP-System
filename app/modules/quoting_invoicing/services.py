from datetime import datetime, date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from sqlalchemy import or_
from app.extensions import db
from app.modules.master_data.models import CatalogItem
from app.modules.site_survey.models import SiteSurvey, SiteSurveyItem
from app.modules.projects.models import Project
from app.modules.projects.services import recompute_project_state
from app.modules.quoting_invoicing.models import Quote, QuoteItem, Invoice, InvoiceItem, InvoicePayment
from app.modules.core.services import log_audit

QUOTE_STATUS_LABELS = {
    "draft": "پیش‌نویس",
    "pending_approval": "در انتظار تایید",
    "approved": "تاییدشده",
    "rejected": "ردشده / نیازمند اصلاح",
    "converted": "تبدیل‌شده به فاکتور",
    "expired": "منقضی‌شده",
    "cancelled": "لغوشده",
}

INVOICE_STATUS_LABELS = {
    "draft": "پیش‌نویس",
    "issued": "صادرشده / پرداخت‌نشده",
    "partially_paid": "تسویه جزئی",
    "paid": "تسویه کامل",
    "cancelled": "ابطال‌شده",
}

PAYMENT_METHOD_LABELS = {
    "bank_transfer": "حواله / کارت‌به‌کارت بانکی",
    "cash": "نقدی",
    "pos": "کارت‌خوان (POS)",
    "cheque": "چک",
    "online": "درگاه اینترنتی",
}

TWO_PLACES = Decimal("0.01")


def q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def parse_decimal(raw_value, default: str = "0.00", min_val: Decimal = None) -> Decimal:
    if raw_value is None:
        return Decimal(default)
    cleaned = str(raw_value).replace(",", "").replace("٬", "").strip()
    if not cleaned:
        return Decimal(default)
    try:
        d = Decimal(cleaned)
        if min_val is not None and d < min_val:
            return min_val
        return d
    except InvalidOperation:
        return Decimal(default)


def parse_date_iso(raw_str: str):
    cleaned = (raw_str or "").strip()
    if not cleaned:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def parse_datetime_local(raw_str: str):
    cleaned = (raw_str or "").strip()
    if not cleaned:
        return datetime.utcnow()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return datetime.utcnow()


def generate_quote_number() -> str:
    last = Quote.query.order_by(Quote.id.desc()).first()
    next_num = (last.id + 1) if last else 1
    year_prefix = datetime.utcnow().strftime("%y")
    candidate = f"QT-{year_prefix}-{next_num:04d}"
    while Quote.query.filter_by(quote_number=candidate).first():
        next_num += 1
        candidate = f"QT-{year_prefix}-{next_num:04d}"
    return candidate


def generate_invoice_number() -> str:
    last = Invoice.query.order_by(Invoice.id.desc()).first()
    next_num = (last.id + 1) if last else 1
    year_prefix = datetime.utcnow().strftime("%y")
    candidate = f"INV-{year_prefix}-{next_num:04d}"
    while Invoice.query.filter_by(invoice_number=candidate).first():
        next_num += 1
        candidate = f"INV-{year_prefix}-{next_num:04d}"
    return candidate


def calculate_financial_breakdown(items_data, discount_type="amount", discount_value=Decimal("0.00"), tax_rate=Decimal("10.00")):
    subtotal = Decimal("0.00")
    line_totals = []

    for row in items_data:
        qty = parse_decimal(row.get("quantity"), "1.00", Decimal("0.00"))
        price = parse_decimal(row.get("unit_price"), "0.00", Decimal("0.00"))
        row_disc = parse_decimal(row.get("item_discount"), "0.00", Decimal("0.00"))
        gross = qty * price
        net_line = gross - row_disc
        if net_line < Decimal("0.00"):
            net_line = Decimal("0.00")
        net_line_q = q2(net_line)
        line_totals.append(net_line_q)
        subtotal += net_line_q

    subtotal = q2(subtotal)
    d_type = discount_type if discount_type in ("amount", "percent") else "amount"
    d_val = parse_decimal(discount_value, "0.00", Decimal("0.00"))
    t_rate = parse_decimal(tax_rate, "0.00", Decimal("0.00"))

    if d_type == "percent":
        if d_val > Decimal("100.00"):
            d_val = Decimal("100.00")
        discount_amount = q2((subtotal * d_val) / Decimal("100.00"))
    else:
        discount_amount = q2(d_val)

    if discount_amount > subtotal:
        discount_amount = subtotal

    taxable_amount = q2(subtotal - discount_amount)
    tax_amount = q2((taxable_amount * t_rate) / Decimal("100.00"))
    total_amount = q2(taxable_amount + tax_amount)

    return {
        "line_totals": line_totals,
        "subtotal_amount": subtotal,
        "discount_amount": discount_amount,
        "taxable_amount": taxable_amount,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
    }


def recalculate_quote_totals(quote: Quote, commit: bool = True):
    items = quote.items.all()
    rows = []
    for item in items:
        qty = parse_decimal(item.quantity, "1.00", Decimal("0.00"))
        price = parse_decimal(item.unit_price, "0.00", Decimal("0.00"))
        row_disc = parse_decimal(item.item_discount, "0.00", Decimal("0.00"))
        line_val = q2(max(Decimal("0.00"), (qty * price) - row_disc))
        item.line_total = line_val
        rows.append({
            "quantity": qty,
            "unit_price": price,
            "item_discount": row_disc,
        })

    breakdown = calculate_financial_breakdown(
        rows,
        discount_type=quote.discount_type,
        discount_value=quote.discount_value,
        tax_rate=quote.tax_rate,
    )
    quote.subtotal_amount = breakdown["subtotal_amount"]
    quote.discount_amount = breakdown["discount_amount"]
    quote.taxable_amount = breakdown["taxable_amount"]
    quote.tax_amount = breakdown["tax_amount"]
    quote.total_amount = breakdown["total_amount"]

    if commit:
        db.session.commit()
    return quote


def add_quote_item(
    quote: Quote,
    catalog_item_id=None,
    survey_item_id=None,
    item_name: str = "",
    description: str = "",
    qty_raw: str = "1",
    unit_label: str = "",
    unit_price_raw: str = "0",
    item_discount_raw: str = "0",
    actor=None,
    commit: bool = True,
):
    if quote.status not in ("draft", "rejected"):
        return False, "فقط در وضعیت «پیش‌نویس» یا «ردشده» امکان افزودن قلم به پیش‌فاکتور وجود دارد."

    cat_item = db.session.get(CatalogItem, int(catalog_item_id)) if catalog_item_id and str(catalog_item_id).isdigit() else None
    srv_item = db.session.get(SiteSurveyItem, int(survey_item_id)) if survey_item_id and str(survey_item_id).isdigit() else None

    final_name = (item_name or "").strip()
    final_unit = (unit_label or "").strip()
    qty = parse_decimal(qty_raw, "1.00", Decimal("0.01"))
    unit_price = parse_decimal(unit_price_raw, None, Decimal("0.00")) if (unit_price_raw is not None and str(unit_price_raw).strip() != "") else None
    item_discount = parse_decimal(item_discount_raw, "0.00", Decimal("0.00"))

    if srv_item and not final_name:
        final_name = srv_item.item_name
    if srv_item and not final_unit:
        final_unit = srv_item.unit_label
    if srv_item and (qty_raw is None or str(qty_raw).strip() == ""):
        qty = parse_decimal(srv_item.quantity, "1.00", Decimal("0.01"))

    if cat_item:
        if not final_name:
            final_name = f"{cat_item.code} - {cat_item.name}"
        if not final_unit and cat_item.unit:
            final_unit = cat_item.unit.name
        if unit_price is None:
            unit_price = parse_decimal(cat_item.base_price, "0.00", Decimal("0.00"))
        if not (description or "").strip() and cat_item.description:
            description = cat_item.description

    if unit_price is None:
        unit_price = Decimal("0.00")

    if not final_name:
        return False, "نام قلم یا انتخاب آیتم از کاتالوگ الزامی است."

    max_order = db.session.query(db.func.max(QuoteItem.sort_order)).filter_by(quote_id=quote.id).scalar() or 0
    line_total = q2(max(Decimal("0.00"), (qty * unit_price) - item_discount))

    q_item = QuoteItem(
        quote_id=quote.id,
        catalog_item_id=cat_item.id if cat_item else (srv_item.catalog_item_id if srv_item else None),
        survey_item_id=srv_item.id if srv_item else None,
        sort_order=max_order + 1,
        item_name=final_name,
        description=(description or "").strip() or None,
        quantity=q2(qty),
        unit_label=final_unit or "عدد",
        unit_price=q2(unit_price),
        item_discount=q2(item_discount),
        line_total=line_total,
    )
    db.session.add(q_item)
    db.session.flush()
    recalculate_quote_totals(quote, commit=False)

    if commit:
        db.session.commit()
        log_audit(
            module="quoting_invoicing",
            action="QUOTE_ITEM_ADDED",
            description=f"افزودن قلم «{final_name}» ({q_item.quantity} {q_item.unit_label}) به پیش‌فاکتور {quote.quote_number}",
            entity_type="Quote",
            entity_id=quote.id,
            actor=actor,
        )
    return True, "قلم با موفقیت به پیش‌فاکتور اضافه شد."


def import_items_from_survey(quote: Quote, survey: SiteSurvey, actor=None):
    if quote.status not in ("draft", "rejected"):
        return False, "امکان وارد کردن اقلام بازدید تنها در وضعیت پیش‌نویس یا ردشده وجود دارد."
    if survey.project_id != quote.project_id:
        return False, "گزارش بازدید انتخاب‌شده متعلق به همین پروژه نیست."

    survey_items = survey.items.all()
    if not survey_items:
        return False, "این گزارش بازدید فاقد قلم ثبت‌شده است."

    added_count = 0
    for s_item in survey_items:
        price = s_item.catalog_item.base_price if (s_item.catalog_item and s_item.catalog_item.base_price is not None) else Decimal("0.00")
        ok, _ = add_quote_item(
            quote=quote,
            catalog_item_id=s_item.catalog_item_id,
            survey_item_id=s_item.id,
            item_name=s_item.item_name,
            description=s_item.notes or f"برگرفته از بازدید #{survey.id}",
            qty_raw=str(s_item.quantity),
            unit_label=s_item.unit_label,
            unit_price_raw=str(price),
            item_discount_raw="0",
            actor=actor,
            commit=False,
        )
        if ok:
            added_count += 1

    if not quote.survey_id:
        quote.survey_id = survey.id

    recalculate_quote_totals(quote, commit=True)
    log_audit(
        module="quoting_invoicing",
        action="QUOTE_ITEMS_IMPORTED_FROM_SURVEY",
        description=f"وارد کردن {added_count} قلم از بازدید #{survey.id} به پیش‌فاکتور {quote.quote_number}",
        entity_type="Quote",
        entity_id=quote.id,
        actor=actor,
    )
    return True, f"{added_count} قلم از گزارش بازدید #{survey.id} با موفقیت به پیش‌فاکتور منتقل شد."


def update_quote_financial_settings(quote: Quote, title: str, valid_until_raw: str, discount_type: str, discount_val_raw: str, tax_rate_raw: str, notes: str, terms: str, actor=None):
    if quote.status not in ("draft", "rejected"):
        return False, "پس از ارسال برای تایید یا تایید نهایی، ویرایش مالی پیش‌فاکتور مجاز نیست."

    if (title or "").strip():
        quote.title = title.strip()
    quote.valid_until = parse_date_iso(valid_until_raw)
    if discount_type in ("amount", "percent"):
        quote.discount_type = discount_type
    quote.discount_value = parse_decimal(discount_val_raw, "0.00", Decimal("0.00"))
    quote.tax_rate = parse_decimal(tax_rate_raw, "0.00", Decimal("0.00"))
    quote.notes = (notes or "").strip() or None
    quote.terms_and_conditions = (terms or "").strip() or None

    recalculate_quote_totals(quote, commit=True)
    log_audit(
        module="quoting_invoicing",
        action="QUOTE_UPDATED",
        description=f"به‌روزرسانی اطلاعات و تخفیف/مالیات پیش‌فاکتور {quote.quote_number}",
        entity_type="Quote",
        entity_id=quote.id,
        actor=actor,
    )
    return True, "اطلاعات پیش‌فاکتور و محاسبات تخفیف و مالیات به‌روزرسانی شد."


def transition_quote_status(quote: Quote, action: str, note: str = "", actor=None):
    now = datetime.utcnow()
    clean_note = (note or "").strip() or None

    if action == "submit":
        if quote.status not in ("draft", "rejected"):
            return False, "تنها پیش‌فاکتورهای پیش‌نویس یا ردشده قابل ارسال برای تایید هستند."
        if quote.items.count() == 0:
            return False, "افزودن حداقل یک قلم به پیش‌فاکتور پیش از ارسال برای تایید الزامی است."
        recalculate_quote_totals(quote, commit=False)
        quote.status = "pending_approval"
        quote.submitted_by_id = actor.id if actor else None
        quote.submitted_at = now
        if clean_note:
            quote.approval_note = clean_note
        msg = "پیش‌فاکتور برای تایید ارسال شد."

    elif action == "approve":
        if quote.status not in ("pending_approval", "draft"):
            return False, "تنها پیش‌فاکتورهای در انتظار تایید یا پیش‌نویس قابل تایید هستند."
        recalculate_quote_totals(quote, commit=False)
        quote.status = "approved"
        quote.approved_by_id = actor.id if actor else None
        quote.approved_at = now
        if clean_note:
            quote.approval_note = clean_note
        msg = "پیش‌فاکتور با موفقیت تایید نهایی شد."

    elif action == "reject":
        if quote.status not in ("pending_approval", "draft"):
            return False, "امکان رد این پیش‌فاکتور در وضعیت فعلی وجود ندارد."
        if not clean_note:
            return False, "ثبت توضیح / دلیل رد پیش‌فاکتور الزامی است."
        quote.status = "rejected"
        quote.approved_by_id = actor.id if actor else None
        quote.approved_at = now
        quote.approval_note = clean_note
        msg = "پیش‌فاکتور رد شد و برای اصلاح بازگردانده شد."

    elif action == "cancel":
        if quote.status == "converted":
            return False, "پیش‌فاکتور تبدیل‌شده به فاکتور قابل لغو نیست."
        quote.status = "cancelled"
        if clean_note:
            quote.approval_note = clean_note
        msg = "پیش‌فاکتور لغو شد."

    elif action == "reopen_draft":
        if quote.status not in ("rejected", "cancelled"):
            return False, "بازگرداندن به پیش‌نویس تنها برای موارد ردشده یا لغوشده مجاز است."
        quote.status = "draft"
        msg = "پیش‌فاکتور به وضعیت پیش‌نویس بازگردانده شد."

    else:
        return False, "عملیات گردش کار معتبر نیست."

    db.session.commit()
    log_audit(
        module="quoting_invoicing",
        action=f"QUOTE_{action.upper()}",
        description=f"تغییر وضعیت پیش‌فاکتور {quote.quote_number} به {QUOTE_STATUS_LABELS.get(quote.status, quote.status)}",
        entity_type="Quote",
        entity_id=quote.id,
        actor=actor,
    )
    return True, msg


def recalculate_invoice_totals_and_payments(invoice: Invoice, commit: bool = True):
    items = invoice.items.all()
    rows = []
    for item in items:
        qty = parse_decimal(item.quantity, "1.00", Decimal("0.00"))
        price = parse_decimal(item.unit_price, "0.00", Decimal("0.00"))
        row_disc = parse_decimal(item.item_discount, "0.00", Decimal("0.00"))
        line_val = q2(max(Decimal("0.00"), (qty * price) - row_disc))
        item.line_total = line_val
        rows.append({
            "quantity": qty,
            "unit_price": price,
            "item_discount": row_disc,
        })

    breakdown = calculate_financial_breakdown(
        rows,
        discount_type=invoice.discount_type,
        discount_value=invoice.discount_value,
        tax_rate=invoice.tax_rate,
    )
    invoice.subtotal_amount = breakdown["subtotal_amount"]
    invoice.discount_amount = breakdown["discount_amount"]
    invoice.taxable_amount = breakdown["taxable_amount"]
    invoice.tax_amount = breakdown["tax_amount"]
    invoice.total_amount = breakdown["total_amount"]

    valid_payments = [p for p in invoice.payments.all() if not p.is_voided]
    paid = q2(sum((parse_decimal(p.amount, "0.00", Decimal("0.00")) for p in valid_payments), Decimal("0.00")))
    invoice.paid_amount = paid
    balance = q2(invoice.total_amount - paid)
    invoice.balance_due = balance if balance > Decimal("0.00") else Decimal("0.00")

    if invoice.status != "cancelled":
        if invoice.total_amount > Decimal("0.00") and paid >= invoice.total_amount:
            invoice.status = "paid"
        elif paid > Decimal("0.00"):
            invoice.status = "partially_paid"
        elif invoice.status == "draft":
            invoice.status = "draft"
        else:
            invoice.status = "issued"

    if commit:
        db.session.commit()
    return invoice


def create_invoice_from_quote(quote: Quote, due_date_raw: str = "", notes: str = "", issue_immediately: bool = True, actor=None):
    if quote.status not in ("approved", "converted"):
        return None, "صدور فاکتور تنها پس از تایید نهایی پیش‌فاکتور مجاز است."
    if quote.items.count() == 0:
        return None, "پیش‌فاکتور فاقد قلم برای صدور فاکتور است."

    recalculate_quote_totals(quote, commit=False)

    inv = Invoice(
        invoice_number=generate_invoice_number(),
        project_id=quote.project_id,
        quote_id=quote.id,
        issued_by_id=actor.id if actor else None,
        title=f"فاکتور {quote.title}",
        status="issued" if issue_immediately else "draft",
        issue_date=datetime.utcnow(),
        due_date=parse_date_iso(due_date_raw) or quote.valid_until,
        discount_type=quote.discount_type,
        discount_value=quote.discount_value,
        tax_rate=quote.tax_rate,
        notes=(notes or "").strip() or quote.notes,
    )
    db.session.add(inv)
    db.session.flush()

    for idx, q_item in enumerate(quote.items.all(), start=1):
        inv_item = InvoiceItem(
            invoice_id=inv.id,
            catalog_item_id=q_item.catalog_item_id,
            sort_order=idx,
            item_name=q_item.item_name,
            description=q_item.description,
            quantity=q_item.quantity,
            unit_label=q_item.unit_label,
            unit_price=q_item.unit_price,
            item_discount=q_item.item_discount,
            line_total=q_item.line_total,
        )
        db.session.add(inv_item)

    quote.status = "converted"
    project = db.session.get(Project, quote.project_id)
    if project and project.client_type == "lead":
        project.client_type = "customer"

    recalculate_invoice_totals_and_payments(inv, commit=False)
    if project:
        recompute_project_state(project, actor=actor, commit=False)

    db.session.commit()
    log_audit(
        module="quoting_invoicing",
        action="INVOICE_ISSUED_FROM_QUOTE",
        description=f"صدور فاکتور {inv.invoice_number} از پیش‌فاکتور {quote.quote_number} به مبلغ {inv.total_amount}",
        entity_type="Invoice",
        entity_id=inv.id,
        actor=actor,
    )
    return inv, f"فاکتور «{inv.invoice_number}» با موفقیت صادر شد."


def issue_invoice(invoice: Invoice, actor=None):
    if invoice.status != "draft":
        return False, "فقط فاکتور در وضعیت پیش‌نویس قابل صدور نهایی است."
    if invoice.items.count() == 0:
        return False, "فاکتور فاقد قلم است."
    invoice.status = "issued"
    recalculate_invoice_totals_and_payments(invoice, commit=True)
    log_audit(
        module="quoting_invoicing",
        action="INVOICE_ISSUED",
        description=f"صدور نهایی فاکتور {invoice.invoice_number}",
        entity_type="Invoice",
        entity_id=invoice.id,
        actor=actor,
    )
    return True, f"فاکتور «{invoice.invoice_number}» صادر شد."


def record_invoice_payment(
    invoice: Invoice,
    amount_raw: str,
    payment_method: str = "bank_transfer",
    reference_code: str = "",
    payment_date_raw: str = "",
    notes: str = "",
    actor=None,
):
    if invoice.status == "cancelled":
        return False, "ثبت پرداخت برای فاکتور ابطال‌شده امکان‌پذیر نیست."

    amount = parse_decimal(amount_raw, "0.00", Decimal("0.00"))
    if amount <= Decimal("0.00"):
        return False, "مبلغ پرداخت باید بزرگ‌تر از صفر باشد."

    recalculate_invoice_totals_and_payments(invoice, commit=False)
    if amount > invoice.balance_due + Decimal("0.01"):
        return False, f"مبلغ پرداخت ({q2(amount)}) از مانده بدهی فاکتور ({invoice.balance_due}) بیشتر است."

    if invoice.status == "draft":
        invoice.status = "issued"

    method = payment_method if payment_method in PAYMENT_METHOD_LABELS else "bank_transfer"
    payment = InvoicePayment(
        invoice_id=invoice.id,
        received_by_id=actor.id if actor else None,
        amount=q2(amount),
        payment_method=method,
        reference_code=(reference_code or "").strip() or None,
        payment_date=parse_datetime_local(payment_date_raw),
        notes=(notes or "").strip() or None,
        is_voided=False,
    )
    db.session.add(payment)
    db.session.flush()
    recalculate_invoice_totals_and_payments(invoice, commit=True)

    log_audit(
        module="quoting_invoicing",
        action="INVOICE_PAYMENT_RECORDED",
        description=f"ثبت پرداخت {payment.amount} ({PAYMENT_METHOD_LABELS[method]}) برای فاکتور {invoice.invoice_number}",
        entity_type="Invoice",
        entity_id=invoice.id,
        actor=actor,
    )
    return True, f"پرداخت به مبلغ {payment.amount} برای فاکتور «{invoice.invoice_number}» ثبت شد."


def void_invoice_payment(payment: InvoicePayment, actor=None):
    invoice = payment.invoice
    if payment.is_voided:
        return False, "این پرداخت پیش‌تر ابطال شده است."
    payment.is_voided = True
    recalculate_invoice_totals_and_payments(invoice, commit=True)
    log_audit(
        module="quoting_invoicing",
        action="INVOICE_PAYMENT_VOIDED",
        description=f"ابطال پرداخت #{payment.id} به مبلغ {payment.amount} در فاکتور {invoice.invoice_number}",
        entity_type="Invoice",
        entity_id=invoice.id,
        actor=actor,
    )
    return True, "پرداخت با موفقیت ابطال و مانده فاکتور بازمحاسبه شد."


def filter_quotes(search="", status="", project_id=""):
    query = Quote.query
    if search:
        s = f"%{search.strip()}%"
        query = query.join(Quote.project).filter(
            or_(
                Quote.quote_number.ilike(s),
                Quote.title.ilike(s),
                Project.code.ilike(s),
                Project.title.ilike(s),
                Project.contact_name.ilike(s),
            )
        )
    if status:
        query = query.filter(Quote.status == status)
    if project_id:
        try:
            query = query.filter(Quote.project_id == int(project_id))
        except ValueError:
            pass
    return query.order_by(Quote.id.desc()).all()


def filter_invoices(search="", status="", project_id=""):
    query = Invoice.query
    if search:
        s = f"%{search.strip()}%"
        query = query.join(Invoice.project).filter(
            or_(
                Invoice.invoice_number.ilike(s),
                Invoice.title.ilike(s),
                Project.code.ilike(s),
                Project.title.ilike(s),
                Project.contact_name.ilike(s),
            )
        )
    if status:
        query = query.filter(Invoice.status == status)
    if project_id:
        try:
            query = query.filter(Invoice.project_id == int(project_id))
        except ValueError:
            pass
    return query.order_by(Invoice.id.desc()).all()
