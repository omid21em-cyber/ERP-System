from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.auth.models import User
from app.modules.master_data.models import CatalogItem
from app.modules.projects.models import Project
from app.modules.quoting_invoicing.models import Invoice
from app.modules.inventory.models import Warehouse, StockReservation
from app.modules.inventory.services import (
    WAREHOUSE_TYPE_LABELS,
    MOVEMENT_TYPE_LABELS,
    MOVEMENT_STATUS_LABELS,
    RESERVATION_STATUS_LABELS,
    generate_warehouse_code,
    create_warehouse,
    record_stock_movement,
    create_stock_reservation,
    transition_reservation_status,
    filter_stock_items,
    filter_movements,
)
from app.modules.core.services import permission_required, log_audit

inventory_bp = Blueprint("inventory", __name__, url_prefix="/inventory")


def _load_inventory_lookups():
    return {
        "warehouses": Warehouse.query.filter_by(is_active=True).order_by(Warehouse.id.asc()).all(),
        "all_warehouses": Warehouse.query.order_by(Warehouse.id.asc()).all(),
        "catalog_items": CatalogItem.query.filter_by(is_active=True).order_by(CatalogItem.name.asc()).all(),
        "projects": Project.query.filter(Project.is_archived.is_(False)).order_by(Project.id.desc()).all(),
        "invoices": Invoice.query.order_by(Invoice.id.desc()).limit(100).all(),
        "users": User.query.filter_by(status="active").order_by(User.first_name, User.last_name).all(),
    }


@inventory_bp.route("/")
@login_required
@permission_required("inventory.view")
def index():
    tab = request.args.get("tab", "stocks").strip()
    filters = {
        "q": request.args.get("q", "").strip(),
        "warehouse_id": request.args.get("warehouse_id", "").strip(),
        "movement_type": request.args.get("movement_type", "").strip(),
        "project_id": request.args.get("project_id", "").strip(),
        "low_stock": request.args.get("low_stock") == "1",
    }

    lookups = _load_inventory_lookups()
    stock_items = filter_stock_items(
        search=filters["q"],
        warehouse_id=filters["warehouse_id"],
        low_stock_only=filters["low_stock"],
    )
    movements = filter_movements(
        search=filters["q"],
        movement_type=filters["movement_type"],
        warehouse_id=filters["warehouse_id"],
        project_id=filters["project_id"],
    )

    rsv_query = StockReservation.query
    if filters["project_id"] and filters["project_id"].isdigit():
        rsv_query = rsv_query.filter(StockReservation.project_id == int(filters["project_id"]))
    if filters["warehouse_id"] and filters["warehouse_id"].isdigit():
        rsv_query = rsv_query.filter(StockReservation.warehouse_id == int(filters["warehouse_id"]))
    reservations = rsv_query.order_by(StockReservation.id.desc()).all()

    return render_template(
        "inventory/index.html",
        active_tab=tab if tab in ("stocks", "movements", "reservations", "warehouses") else "stocks",
        stock_items=stock_items,
        movements=movements,
        reservations=reservations,
        filters=filters,
        suggested_wh_code=generate_warehouse_code(),
        warehouse_type_labels=WAREHOUSE_TYPE_LABELS,
        movement_type_labels=MOVEMENT_TYPE_LABELS,
        movement_status_labels=MOVEMENT_STATUS_LABELS,
        reservation_status_labels=RESERVATION_STATUS_LABELS,
        **lookups,
    )


@inventory_bp.route("/warehouses/create", methods=["POST"])
@login_required
@permission_required("inventory.manage")
def add_warehouse():
    wh, msg = create_warehouse(
        code=request.form.get("code", ""),
        name=request.form.get("name", ""),
        warehouse_type=request.form.get("warehouse_type", "main"),
        manager_id=request.form.get("manager_id"),
        location=request.form.get("location", ""),
        description=request.form.get("description", ""),
        actor=current_user,
    )
    flash(msg, "success" if wh else "danger")
    return redirect(url_for("inventory.index", tab="warehouses"))


@inventory_bp.route("/movements/create", methods=["POST"])
@login_required
@permission_required("inventory.movement")
def create_movement():
    mv, msg = record_stock_movement(
        movement_type=request.form.get("movement_type", "receipt"),
        warehouse_id=request.form.get("warehouse_id"),
        catalog_item_id=request.form.get("catalog_item_id"),
        quantity_raw=request.form.get("quantity", "0"),
        unit_cost_raw=request.form.get("unit_cost", ""),
        target_warehouse_id=request.form.get("target_warehouse_id"),
        project_id=request.form.get("project_id"),
        invoice_id=request.form.get("invoice_id"),
        serial_numbers=request.form.get("serial_numbers", ""),
        reference_code=request.form.get("reference_code", ""),
        movement_date_raw=request.form.get("movement_date", ""),
        notes=request.form.get("notes", ""),
        actor=current_user,
    )
    flash(msg, "success" if mv else "danger")
    return redirect(url_for("inventory.index", tab="movements"))


@inventory_bp.route("/reservations/create", methods=["POST"])
@login_required
@permission_required("inventory.reserve")
def create_reservation():
    rsv, msg = create_stock_reservation(
        warehouse_id=request.form.get("warehouse_id"),
        catalog_item_id=request.form.get("catalog_item_id"),
        project_id=request.form.get("project_id"),
        quantity_raw=request.form.get("quantity", "0"),
        invoice_id=request.form.get("invoice_id"),
        notes=request.form.get("notes", ""),
        actor=current_user,
    )
    flash(msg, "success" if rsv else "danger")
    return redirect(url_for("inventory.index", tab="reservations"))


@inventory_bp.route("/reservations/<int:reservation_id>/<string:action>", methods=["POST"])
@login_required
@permission_required("inventory.reserve")
def reservation_action(reservation_id, action):
    rsv = db.get_or_404(StockReservation, reservation_id)
    ok, msg = transition_reservation_status(rsv, action=action, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("inventory.index", tab="reservations"))
