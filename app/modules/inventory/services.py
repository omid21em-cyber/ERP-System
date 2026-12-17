from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from sqlalchemy import or_
from app.extensions import db
from app.modules.master_data.models import CatalogItem
from app.modules.projects.models import Project
from app.modules.quoting_invoicing.models import Invoice
from app.modules.inventory.models import Warehouse, StockItem, StockMovement, StockReservation
from app.modules.core.services import log_audit

WAREHOUSE_TYPE_LABELS = {
    "main": "انبار مرکزی",
    "project": "انبار پروژه / سایت",
    "transit": "انبار گذر / ترانزیت",
    "scrap": "انبار ضایعات / برگشتی",
}

MOVEMENT_TYPE_LABELS = {
    "receipt": "حواله ورود کالا",
    "issue": "حواله خروج / مصرف",
    "transfer": "انتقال بین انبارها",
    "adjustment": "تعدیل موجودی",
}

MOVEMENT_STATUS_LABELS = {
    "confirmed": "ثبت‌شده و تاییدشده",
    "cancelled": "ابطال‌شده",
}

RESERVATION_STATUS_LABELS = {
    "active": "رزرو فعال",
    "fulfilled": "تحویل / خروج‌شده",
    "released": "آزادشده / لغو رزرو",
}

TWO_PLACES = Decimal("0.01")


def q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def parse_qty_decimal(raw_value, default: str = "0.00") -> Decimal:
    if raw_value is None:
        return Decimal(default)
    cleaned = str(raw_value).replace(",", "").replace("٬", "").strip()
    if not cleaned:
        return Decimal(default)
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return Decimal(default)


def parse_movement_datetime(raw_str: str):
    cleaned = (raw_str or "").strip()
    if not cleaned:
        return datetime.utcnow()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return datetime.utcnow()


def generate_warehouse_code() -> str:
    last = Warehouse.query.order_by(Warehouse.id.desc()).first()
    next_num = (last.id + 1) if last else 1
    candidate = f"WH-{next_num:03d}"
    while Warehouse.query.filter_by(code=candidate).first():
        next_num += 1
        candidate = f"WH-{next_num:03d}"
    return candidate


def generate_movement_number() -> str:
    last = StockMovement.query.order_by(StockMovement.id.desc()).first()
    next_num = (last.id + 1) if last else 1
    year_prefix = datetime.utcnow().strftime("%y")
    candidate = f"MV-{year_prefix}-{next_num:04d}"
    while StockMovement.query.filter_by(movement_number=candidate).first():
        next_num += 1
        candidate = f"MV-{year_prefix}-{next_num:04d}"
    return candidate


def generate_reservation_number() -> str:
    last = StockReservation.query.order_by(StockReservation.id.desc()).first()
    next_num = (last.id + 1) if last else 1
    year_prefix = datetime.utcnow().strftime("%y")
    candidate = f"RSV-{year_prefix}-{next_num:04d}"
    while StockReservation.query.filter_by(reservation_number=candidate).first():
        next_num += 1
        candidate = f"RSV-{year_prefix}-{next_num:04d}"
    return candidate


def get_or_create_stock_item(warehouse_id: int, catalog_item_id: int, commit: bool = False) -> StockItem:
    stock = StockItem.query.filter_by(warehouse_id=warehouse_id, catalog_item_id=catalog_item_id).first()
    if not stock:
        cat_item = db.session.get(CatalogItem, catalog_item_id)
        stock = StockItem(
            warehouse_id=warehouse_id,
            catalog_item_id=catalog_item_id,
            quantity_on_hand=Decimal("0.00"),
            quantity_reserved=Decimal("0.00"),
            avg_unit_cost=q2(parse_qty_decimal(cat_item.base_price if cat_item else "0.00", "0.00")),
        )
        db.session.add(stock)
        db.session.flush()
        if commit:
            db.session.commit()
    return stock


def create_warehouse(code: str, name: str, warehouse_type: str = "main", manager_id=None, location: str = "", description: str = "", actor=None):
    clean_name = (name or "").strip()
    if not clean_name:
        return None, "نام انبار الزامی است."

    clean_code = (code or "").strip().upper() or generate_warehouse_code()
    if Warehouse.query.filter_by(code=clean_code).first():
        return None, f"کد انبار «{clean_code}» تکراری است."

    w_type = warehouse_type if warehouse_type in WAREHOUSE_TYPE_LABELS else "main"
    wh = Warehouse(
        code=clean_code,
        name=clean_name,
        warehouse_type=w_type,
        manager_id=int(manager_id) if manager_id and str(manager_id).isdigit() else None,
        location=(location or "").strip() or None,
        description=(description or "").strip() or None,
        is_active=True,
    )
    db.session.add(wh)
    db.session.commit()
    log_audit(
        module="inventory",
        action="WAREHOUSE_CREATED",
        description=f"ایجاد انبار {wh.code} - {wh.name}",
        entity_type="Warehouse",
        entity_id=wh.id,
        actor=actor,
    )
    return wh, f"انبار «{wh.code} - {wh.name}» با موفقیت ایجاد شد."


def record_stock_movement(
    movement_type: str,
    warehouse_id: int,
    catalog_item_id: int,
    quantity_raw: str,
    unit_cost_raw: str = "",
    target_warehouse_id=None,
    project_id=None,
    invoice_id=None,
    serial_numbers: str = "",
    reference_code: str = "",
    movement_date_raw: str = "",
    notes: str = "",
    actor=None,
):
    if movement_type not in MOVEMENT_TYPE_LABELS:
        return None, "نوع عملیات انبار معتبر نیست."

    wh = db.session.get(Warehouse, int(warehouse_id)) if warehouse_id and str(warehouse_id).isdigit() else None
    cat_item = db.session.get(CatalogItem, int(catalog_item_id)) if catalog_item_id and str(catalog_item_id).isdigit() else None

    if not wh:
        return None, "انتخاب انبار مبدا / اصلی الزامی است."
    if not cat_item:
        return None, "انتخاب قلم کاتالوگ الزامی است."

    qty = q2(parse_qty_decimal(quantity_raw, "0.00"))
    if movement_type == "adjustment":
        if qty == Decimal("0.00"):
            return None, "مقدار تعدیل موجودی نمی‌تواند صفر باشد (مثبت برای افزایش، منفی برای کاهش)."
    else:
        if qty <= Decimal("0.00"):
            return None, "مقدار کالا باید بزرگ‌تر از صفر باشد."

    target_wh = None
    if movement_type == "transfer":
        target_wh = db.session.get(Warehouse, int(target_warehouse_id)) if target_warehouse_id and str(target_warehouse_id).isdigit() else None
        if not target_wh:
            return None, "در انتقال بین انبارها، انتخاب انبار مقصد الزامی است."
        if target_wh.id == wh.id:
            return None, "انبار مبدا و مقصد نمی‌توانند یکسان باشند."

    proj = db.session.get(Project, int(project_id)) if project_id and str(project_id).isdigit() else None
    inv = db.session.get(Invoice, int(invoice_id)) if invoice_id and str(invoice_id).isdigit() else None

    src_stock = get_or_create_stock_item(wh.id, cat_item.id, commit=False)
    raw_cost_str = str(unit_cost_raw or "").strip()
    if raw_cost_str != "":
        unit_cost = q2(max(Decimal("0.00"), parse_qty_decimal(raw_cost_str, "0.00")))
    else:
        unit_cost = q2(src_stock.avg_unit_cost if src_stock.avg_unit_cost > Decimal("0.00") else parse_qty_decimal(cat_item.base_price, "0.00"))

    now_dt = parse_movement_datetime(movement_date_raw)

    if movement_type == "receipt":
        prev_qty = src_stock.quantity_on_hand or Decimal("0.00")
        new_qty = q2(prev_qty + qty)
        if new_qty > Decimal("0.00"):
            prev_val = prev_qty * (src_stock.avg_unit_cost or Decimal("0.00"))
            add_val = qty * unit_cost
            src_stock.avg_unit_cost = q2((prev_val + add_val) / new_qty)
        src_stock.quantity_on_hand = new_qty
        src_stock.last_movement_at = now_dt

    elif movement_type == "issue":
        if src_stock.available_quantity < qty:
            return None, f"موجودی آزاد کافی در انبار «{wh.name}» وجود ندارد. (موجودی آزاد: {src_stock.available_quantity} | درخواستی: {qty})"
        src_stock.quantity_on_hand = q2((src_stock.quantity_on_hand or Decimal("0.00")) - qty)
        src_stock.last_movement_at = now_dt
        unit_cost = q2(src_stock.avg_unit_cost or unit_cost)

    elif movement_type == "transfer":
        if src_stock.available_quantity < qty:
            return None, f"موجودی آزاد کافی در انبار مبدا «{wh.name}» برای انتقال وجود ندارد. (موجودی آزاد: {src_stock.available_quantity})"
        unit_cost = q2(src_stock.avg_unit_cost or unit_cost)
        src_stock.quantity_on_hand = q2((src_stock.quantity_on_hand or Decimal("0.00")) - qty)
        src_stock.last_movement_at = now_dt

        dst_stock = get_or_create_stock_item(target_wh.id, cat_item.id, commit=False)
        dst_prev_qty = dst_stock.quantity_on_hand or Decimal("0.00")
        dst_new_qty = q2(dst_prev_qty + qty)
        if dst_new_qty > Decimal("0.00"):
            dst_stock.avg_unit_cost = q2(
                ((dst_prev_qty * (dst_stock.avg_unit_cost or Decimal("0.00"))) + (qty * unit_cost)) / dst_new_qty
            )
        dst_stock.quantity_on_hand = dst_new_qty
        dst_stock.last_movement_at = now_dt

    elif movement_type == "adjustment":
        new_qty = q2((src_stock.quantity_on_hand or Decimal("0.00")) + qty)
        if new_qty < Decimal("0.00"):
            return None, f"تعدیل کاهشی بیش از موجودی فعلی انبار ({src_stock.quantity_on_hand}) مجاز نیست."
        src_stock.quantity_on_hand = new_qty
        src_stock.last_movement_at = now_dt

    abs_qty = abs(qty)
    total_cost = q2(abs_qty * unit_cost)

    mv = StockMovement(
        movement_number=generate_movement_number(),
        movement_type=movement_type,
        status="confirmed",
        warehouse_id=wh.id,
        target_warehouse_id=target_wh.id if target_wh else None,
        catalog_item_id=cat_item.id,
        project_id=proj.id if proj else None,
        invoice_id=inv.id if inv else None,
        created_by_id=actor.id if actor else None,
        quantity=qty,
        unit_cost=unit_cost,
        total_cost=total_cost,
        serial_numbers=(serial_numbers or "").strip() or None,
        reference_code=(reference_code or "").strip() or None,
        movement_date=now_dt,
        notes=(notes or "").strip() or None,
    )
    db.session.add(mv)
    db.session.commit()

    log_audit(
        module="inventory",
        action=f"STOCK_MOVEMENT_{movement_type.upper()}",
        description=f"ثبت {MOVEMENT_TYPE_LABELS[movement_type]} {mv.movement_number}: {qty} × «{cat_item.name}» در انبار {wh.code}",
        entity_type="StockMovement",
        entity_id=mv.id,
        actor=actor,
    )
    return mv, f"{MOVEMENT_TYPE_LABELS[movement_type]} «{mv.movement_number}» با موفقیت ثبت شد."


def create_stock_reservation(
    warehouse_id: int,
    catalog_item_id: int,
    project_id: int,
    quantity_raw: str,
    invoice_id=None,
    notes: str = "",
    actor=None,
):
    wh = db.session.get(Warehouse, int(warehouse_id)) if warehouse_id and str(warehouse_id).isdigit() else None
    cat_item = db.session.get(CatalogItem, int(catalog_item_id)) if catalog_item_id and str(catalog_item_id).isdigit() else None
    proj = db.session.get(Project, int(project_id)) if project_id and str(project_id).isdigit() else None
    inv = db.session.get(Invoice, int(invoice_id)) if invoice_id and str(invoice_id).isdigit() else None

    if not wh or not cat_item or not proj:
        return None, "انتخاب انبار، قلم کاتالوگ و پروژه برای رزرو موجودی الزامی است."

    qty = q2(parse_qty_decimal(quantity_raw, "0.00"))
    if qty <= Decimal("0.00"):
        return None, "مقدار رزرو باید بزرگ‌تر از صفر باشد."

    stock = get_or_create_stock_item(wh.id, cat_item.id, commit=False)
    if stock.available_quantity < qty:
        return None, f"موجودی آزاد برای رزرو کافی نیست. (موجودی آزاد: {stock.available_quantity} | درخواستی: {qty})"

    stock.quantity_reserved = q2((stock.quantity_reserved or Decimal("0.00")) + qty)

    rsv = StockReservation(
        reservation_number=generate_reservation_number(),
        warehouse_id=wh.id,
        catalog_item_id=cat_item.id,
        project_id=proj.id,
        invoice_id=inv.id if inv else None,
        reserved_by_id=actor.id if actor else None,
        quantity=qty,
        status="active",
        notes=(notes or "").strip() or None,
    )
    db.session.add(rsv)
    db.session.commit()

    log_audit(
        module="inventory",
        action="STOCK_RESERVED",
        description=f"رزرو {qty} «{cat_item.name}» از انبار {wh.code} برای پروژه {proj.code}",
        entity_type="StockReservation",
        entity_id=rsv.id,
        actor=actor,
    )
    return rsv, f"رزرو موجودی «{rsv.reservation_number}» برای پروژه «{proj.code}» ثبت شد."


def transition_reservation_status(reservation: StockReservation, action: str, actor=None):
    if reservation.status != "active":
        return False, "این رزرو قبلاً تعیین تکلیف شده است."

    stock = get_or_create_stock_item(reservation.warehouse_id, reservation.catalog_item_id, commit=False)
    qty = q2(reservation.quantity or Decimal("0.00"))

    if action == "release":
        stock.quantity_reserved = q2(max(Decimal("0.00"), (stock.quantity_reserved or Decimal("0.00")) - qty))
        reservation.status = "released"
        msg = f"رزرو «{reservation.reservation_number}» آزاد شد و موجودی به حالت آزاد بازگشت."
        audit_act = "STOCK_RESERVATION_RELEASED"

    elif action == "fulfill":
        if (stock.quantity_on_hand or Decimal("0.00")) < qty:
            return False, "موجودی واقعی انبار برای خروج قطعی رزرو کافی نیست."
        stock.quantity_reserved = q2(max(Decimal("0.00"), (stock.quantity_reserved or Decimal("0.00")) - qty))
        stock.quantity_on_hand = q2((stock.quantity_on_hand or Decimal("0.00")) - qty)
        stock.last_movement_at = datetime.utcnow()
        reservation.status = "fulfilled"

        mv = StockMovement(
            movement_number=generate_movement_number(),
            movement_type="issue",
            status="confirmed",
            warehouse_id=reservation.warehouse_id,
            catalog_item_id=reservation.catalog_item_id,
            project_id=reservation.project_id,
            invoice_id=reservation.invoice_id,
            created_by_id=actor.id if actor else None,
            quantity=qty,
            unit_cost=q2(stock.avg_unit_cost or Decimal("0.00")),
            total_cost=q2(qty * (stock.avg_unit_cost or Decimal("0.00"))),
            reference_code=reservation.reservation_number,
            movement_date=datetime.utcnow(),
            notes=f"خروج قطعی بابت رزرو {reservation.reservation_number}",
        )
        db.session.add(mv)
        msg = f"رزرو «{reservation.reservation_number}» تحویل/خروج قطعی شد و حواله خروج {mv.movement_number} ثبت گردید."
        audit_act = "STOCK_RESERVATION_FULFILLED"
    else:
        return False, "عملیات رزرو معتبر نیست."

    db.session.commit()
    log_audit(
        module="inventory",
        action=audit_act,
        description=msg,
        entity_type="StockReservation",
        entity_id=reservation.id,
        actor=actor,
    )
    return True, msg


def filter_stock_items(search="", warehouse_id="", low_stock_only=False):
    query = StockItem.query.join(StockItem.catalog_item).join(StockItem.warehouse)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            or_(
                CatalogItem.code.ilike(s),
                CatalogItem.name.ilike(s),
                Warehouse.code.ilike(s),
                Warehouse.name.ilike(s),
                StockItem.bin_location.ilike(s),
            )
        )
    if warehouse_id:
        try:
            query = query.filter(StockItem.warehouse_id == int(warehouse_id))
        except ValueError:
            pass
    items = query.order_by(Warehouse.id.asc(), CatalogItem.name.asc()).all()
    if low_stock_only:
        items = [
            st for st in items
            if (st.catalog_item and (st.quantity_on_hand or Decimal("0.00")) <= parse_qty_decimal(st.catalog_item.min_stock, "0.00"))
        ]
    return items


def filter_movements(search="", movement_type="", warehouse_id="", project_id=""):
    query = StockMovement.query.join(StockMovement.catalog_item).join(StockMovement.warehouse)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            or_(
                StockMovement.movement_number.ilike(s),
                StockMovement.reference_code.ilike(s),
                StockMovement.serial_numbers.ilike(s),
                CatalogItem.code.ilike(s),
                CatalogItem.name.ilike(s),
            )
        )
    if movement_type:
        query = query.filter(StockMovement.movement_type == movement_type)
    if warehouse_id:
        try:
            query = query.filter(StockMovement.warehouse_id == int(warehouse_id))
        except ValueError:
            pass
    if project_id:
        try:
            query = query.filter(StockMovement.project_id == int(project_id))
        except ValueError:
            pass
    return query.order_by(StockMovement.id.desc()).all()
