from flask import Blueprint, render_template, request, Response
from flask_login import login_required
from app.modules.core.services import permission_required
from app.modules.reports.services import (
    build_executive_summary,
    build_project_financial_report,
    build_inventory_valuation_report,
    get_recent_audit_logs,
    export_projects_financial_csv,
    export_inventory_csv,
)

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


@reports_bp.route("/")
@login_required
@permission_required("reports.view")
def index():
    tab = request.args.get("tab", "executive").strip()
    summary = build_executive_summary()
    project_rows = build_project_financial_report()
    inventory_rows = build_inventory_valuation_report()
    audit_logs = get_recent_audit_logs(limit=30)

    return render_template(
        "reports/index.html",
        active_tab=tab if tab in ("executive", "projects", "inventory", "audit") else "executive",
        summary=summary,
        project_rows=project_rows,
        inventory_rows=inventory_rows,
        audit_logs=audit_logs,
    )


@reports_bp.route("/export/projects.csv")
@login_required
@permission_required("reports.export")
def export_projects_csv():
    csv_data = export_projects_financial_csv()
    bom = "\ufeff"
    return Response(
        bom + csv_data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=projects_financial_report.csv"},
    )


@reports_bp.route("/export/inventory.csv")
@login_required
@permission_required("reports.export")
def export_inventory_csv_route():
    csv_data = export_inventory_csv()
    bom = "\ufeff"
    return Response(
        bom + csv_data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=inventory_valuation_report.csv"},
    )
