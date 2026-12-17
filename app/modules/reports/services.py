import csv
import io
from decimal import Decimal, ROUND_HALF_UP
from app.extensions import db
from app.modules.projects.models import Project
from app.modules.tasks.models import Task
from app.modules.site_survey.models import SiteSurvey
from app.modules.quoting_invoicing.models import Quote, Invoice, InvoicePayment
from app.modules.inventory.models import Warehouse, StockItem, StockMovement, StockReservation
from app.modules.core.models import AuditLog

TWO_PLACES = Decimal("0.01")


def q2(val) -> Decimal:
    try:
        d = Decimal(str(val or "0.00"))
    except Exception:
        d = Decimal("0.00")
    return d.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def build_executive_summary():
    projects = Project.query.filter(Project.is_archived.is_(False)).all()
    total_projects = len(projects)
    active_projects = sum(1 for p in projects if p.status not in ("completed", "cancelled", "archived"))
    completed_projects = sum(1 for p in projects if p.status == "completed")

    tasks = Task.query.all()
    open_tasks = sum(1 for t in tasks if t.status not in ("done", "cancelled"))
    done_tasks = sum(1 for t in tasks if t.status == "done")

    surveys_count = SiteSurvey.query.count()
    quotes = Quote.query.all()
    approved_quotes_amount = q2(sum(q.total_amount for q in quotes if q.status in ("approved", "converted")))

    invoices = Invoice.query.filter(Invoice.status != "cancelled").all()
    total_invoiced = q2(sum(inv.total_amount for inv in invoices))
    total_paid = q2(sum(inv.paid_amount for inv in invoices))
    total_balance_due = q2(sum(inv.balance_due for inv in invoices))

    stocks = StockItem.query.all()
    inventory_valuation = q2(sum((st.quantity_on_hand or Decimal("0.00")) * (st.avg_unit_cost or Decimal("0.00")) for st in stocks))
    active_reservations_count = StockReservation.query.filter_by(status="active").count()

    return {
        "total_projects": total_projects,
        "active_projects": active_projects,
        "completed_projects": completed_projects,
        "open_tasks": open_tasks,
        "done_tasks": done_tasks,
        "surveys_count": surveys_count,
        "quotes_count": len(quotes),
        "approved_quotes_amount": approved_quotes_amount,
        "invoices_count": len(invoices),
        "total_invoiced": total_invoiced,
        "total_paid": total_paid,
        "total_balance_due": total_balance_due,
        "warehouses_count": Warehouse.query.filter_by(is_active=True).count(),
        "movements_count": StockMovement.query.count(),
        "inventory_valuation": inventory_valuation,
        "active_reservations_count": active_reservations_count,
    }


def build_project_financial_report():
    projects = Project.query.filter(Project.is_archived.is_(False)).order_by(Project.id.desc()).all()
    rows = []
    for p in projects:
        p_quotes = [q for q in p.quotes.all() if q.status != "cancelled"]
        p_invoices = [inv for inv in p.invoices.all() if inv.status != "cancelled"]

        quoted_total = q2(sum(q.total_amount for q in p_quotes))
        invoiced_total = q2(sum(inv.total_amount for inv in p_invoices))
        paid_total = q2(sum(inv.paid_amount for inv in p_invoices))
        balance_due = q2(sum(inv.balance_due for inv in p_invoices))

        p_tasks = p.tasks.all()
        tasks_total = len(p_tasks)
        tasks_done = sum(1 for t in p_tasks if t.status == "done")
        completion_pct = round((tasks_done / tasks_total) * 100, 1) if tasks_total else 0.0

        rows.append({
            "project": p,
            "quoted_total": quoted_total,
            "invoiced_total": invoiced_total,
            "paid_total": paid_total,
            "balance_due": balance_due,
            "tasks_total": tasks_total,
            "tasks_done": tasks_done,
            "completion_pct": completion_pct,
            "surveys_count": p.site_surveys.count(),
            "movements_count": p.stock_movements.count(),
        })
    return rows


def build_inventory_valuation_report():
    stocks = StockItem.query.join(StockItem.warehouse).join(StockItem.catalog_item).order_by(Warehouse.id.asc()).all()
    rows = []
    for st in stocks:
        on_hand = q2(st.quantity_on_hand or Decimal("0.00"))
        reserved = q2(st.quantity_reserved or Decimal("0.00"))
        available = q2(st.available_quantity)
        unit_cost = q2(st.avg_unit_cost or Decimal("0.00"))
        total_val = q2(on_hand * unit_cost)
        min_stock = q2(st.catalog_item.min_stock if (st.catalog_item and st.catalog_item.min_stock is not None) else Decimal("0.00"))
        is_low = min_stock > Decimal("0.00") and on_hand <= min_stock
        rows.append({
            "stock": st,
            "on_hand": on_hand,
            "reserved": reserved,
            "available": available,
            "unit_cost": unit_cost,
            "total_val": total_val,
            "min_stock": min_stock,
            "is_low": is_low,
        })
    return rows


def get_recent_audit_logs(limit: int = 30):
    return AuditLog.query.order_by(AuditLog.id.desc()).limit(limit).all()


def export_projects_financial_csv() -> str:
    rows = build_project_financial_report()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Project Code",
        "Project Title",
        "Contact Name",
        "Status",
        "Quoted Total",
        "Invoiced Total",
        "Paid Total",
        "Balance Due",
        "Tasks Done",
        "Tasks Total",
        "Completion %",
    ])
    for r in rows:
        p = r["project"]
        writer.writerow([
            p.code,
            p.title,
            p.contact_name or "",
            p.status,
            str(r["quoted_total"]),
            str(r["invoiced_total"]),
            str(r["paid_total"]),
            str(r["balance_due"]),
            r["tasks_done"],
            r["tasks_total"],
            r["completion_pct"],
        ])
    return buf.getvalue()


def export_inventory_csv() -> str:
    rows = build_inventory_valuation_report()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Warehouse Code",
        "Warehouse Name",
        "Item Code",
        "Item Name",
        "Quantity On Hand",
        "Quantity Reserved",
        "Available Quantity",
        "Min Stock",
        "Avg Unit Cost",
        "Total Valuation",
    ])
    for r in rows:
        st = r["stock"]
        writer.writerow([
            st.warehouse.code if st.warehouse else "",
            st.warehouse.name if st.warehouse else "",
            st.catalog_item.code if st.catalog_item else "",
            st.catalog_item.name if st.catalog_item else "",
            str(r["on_hand"]),
            str(r["reserved"]),
            str(r["available"]),
            str(r["min_stock"]),
            str(r["unit_cost"]),
            str(r["total_val"]),
        ])
    return buf.getvalue()
