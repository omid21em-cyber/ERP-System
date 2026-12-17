from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.projects.models import Project
from app.modules.site_survey.models import SiteSurvey
from app.modules.master_data.models import CatalogItem
from app.modules.quoting_invoicing.models import Quote, QuoteItem, Invoice, InvoicePayment
from app.modules.quoting_invoicing.services import (
    QUOTE_STATUS_LABELS,
    INVOICE_STATUS_LABELS,
    PAYMENT_METHOD_LABELS,
    generate_quote_number,
    parse_date_iso,
    parse_decimal,
    add_quote_item,
    import_items_from_survey,
    update_quote_financial_settings,
    transition_quote_status,
    recalculate_quote_totals,
    create_invoice_from_quote,
    issue_invoice,
    record_invoice_payment,
    void_invoice_payment,
    filter_quotes,
    filter_invoices,
)
from app.modules.core.services import permission_required, log_audit

quoting_bp = Blueprint("quoting_invoicing", __name__, url_prefix="/billing")


@quoting_bp.route("/")
@login_required
@permission_required("quoting.view")
def index():
    tab = request.args.get("tab", "quotes").strip()
    filters = {
        "q": request.args.get("q", "").strip(),
        "status": request.args.get("status", "").strip(),
        "project_id": request.args.get("project_id", "").strip(),
    }
    quotes = filter_quotes(
        search=filters["q"],
        status=filters["status"] if tab == "quotes" else "",
        project_id=filters["project_id"],
    )
    invoices = filter_invoices(
        search=filters["q"],
        status=filters["status"] if tab == "invoices" else "",
        project_id=filters["project_id"],
    )
    projects = Project.query.filter(Project.is_archived.is_(False)).order_by(Project.id.desc()).all()

    return render_template(
        "quoting_invoicing/list.html",
        active_tab=tab if tab in ("quotes", "invoices") else "quotes",
        quotes=quotes,
        invoices=invoices,
        projects=projects,
        filters=filters,
        quote_status_labels=QUOTE_STATUS_LABELS,
        invoice_status_labels=INVOICE_STATUS_LABELS,
    )


@quoting_bp.route("/quotes/create", methods=["GET", "POST"])
@login_required
@permission_required("quoting.create")
def create_quote():
    projects = Project.query.filter(Project.is_archived.is_(False)).order_by(Project.id.desc()).all()
    surveys = SiteSurvey.query.order_by(SiteSurvey.id.desc()).all()
    catalog_items = CatalogItem.query.filter_by(is_active=True).order_by(CatalogItem.name).all()

    preselected_project_id = request.args.get("project_id", "").strip()
    preselected_survey_id = request.args.get("survey_id", "").strip()

    if request.method == "POST":
        project_id = int(request.form["project_id"]) if request.form.get("project_id") else None
        project = db.session.get(Project, project_id) if project_id else None
        if not project:
            flash("انتخاب پروژه مرتبط برای ایجاد پیش‌فاکتور الزامی است.", "danger")
            return render_template(
                "quoting_invoicing/quote_form.html",
                projects=projects,
                surveys=surveys,
                catalog_items=catalog_items,
                suggested_number=generate_quote_number(),
                preselected_project_id=preselected_project_id,
                preselected_survey_id=preselected_survey_id,
            )

        survey_id = int(request.form["survey_id"]) if request.form.get("survey_id") else None
        title = (request.form.get("title") or "").strip() or f"پیش‌فاکتور پروژه {project.code} - {project.title}"
        disc_type = request.form.get("discount_type", "amount")
        disc_val = parse_decimal(request.form.get("discount_value"), "0.00")
        tax_rate = parse_decimal(request.form.get("tax_rate"), "10.00")

        quote = Quote(
            quote_number=generate_quote_number(),
            project_id=project.id,
            survey_id=survey_id,
            created_by_id=current_user.id,
            title=title,
            status="draft",
            valid_until=parse_date_iso(request.form.get("valid_until", "")),
            discount_type=disc_type if disc_type in ("amount", "percent") else "amount",
            discount_value=disc_val,
            tax_rate=tax_rate,
            notes=(request.form.get("notes") or "").strip() or None,
            terms_and_conditions=(request.form.get("terms_and_conditions") or "").strip() or None,
        )
        db.session.add(quote)
        db.session.flush()

        if request.form.get("import_from_survey") == "1" and survey_id:
            srv = db.session.get(SiteSurvey, survey_id)
            if srv:
                ok_imp, msg_imp = import_items_from_survey(quote, srv, actor=current_user)
                flash(msg_imp, "info" if ok_imp else "warning")

        if request.form.get("initial_item_name", "").strip() or request.form.get("initial_catalog_item_id"):
            add_quote_item(
                quote=quote,
                catalog_item_id=request.form.get("initial_catalog_item_id"),
                item_name=request.form.get("initial_item_name", ""),
                description=request.form.get("initial_item_desc", ""),
                qty_raw=request.form.get("initial_qty", "1"),
                unit_label=request.form.get("initial_unit", ""),
                unit_price_raw=request.form.get("initial_unit_price", ""),
                item_discount_raw=request.form.get("initial_item_discount", "0"),
                actor=current_user,
                commit=False,
            )

        recalculate_quote_totals(quote, commit=True)
        log_audit(
            module="quoting_invoicing",
            action="QUOTE_CREATED",
            description=f"ایجاد پیش‌فاکتور {quote.quote_number} برای پروژه {project.code}",
            entity_type="Quote",
            entity_id=quote.id,
            actor=current_user,
        )
        flash(f"پیش‌فاکتور «{quote.quote_number}» با موفقیت ایجاد شد.", "success")
        return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))

    return render_template(
        "quoting_invoicing/quote_form.html",
        projects=projects,
        surveys=surveys,
        catalog_items=catalog_items,
        suggested_number=generate_quote_number(),
        preselected_project_id=preselected_project_id,
        preselected_survey_id=preselected_survey_id,
    )


@quoting_bp.route("/quotes/<int:quote_id>")
@login_required
@permission_required("quoting.view")
def quote_detail(quote_id):
    quote = db.get_or_404(Quote, quote_id)
    recalculate_quote_totals(quote, commit=True)
    catalog_items = CatalogItem.query.filter_by(is_active=True).order_by(CatalogItem.name).all()
    project_surveys = SiteSurvey.query.filter_by(project_id=quote.project_id).order_by(SiteSurvey.id.desc()).all()
    return render_template(
        "quoting_invoicing/quote_detail.html",
        quote=quote,
        items=quote.items.all(),
        invoices=quote.invoices.all(),
        catalog_items=catalog_items,
        project_surveys=project_surveys,
        status_labels=QUOTE_STATUS_LABELS,
        invoice_status_labels=INVOICE_STATUS_LABELS,
    )


@quoting_bp.route("/quotes/<int:quote_id>/items/add", methods=["POST"])
@login_required
@permission_required("quoting.edit")
def add_item(quote_id):
    quote = db.get_or_404(Quote, quote_id)
    ok, msg = add_quote_item(
        quote=quote,
        catalog_item_id=request.form.get("catalog_item_id"),
        survey_item_id=request.form.get("survey_item_id"),
        item_name=request.form.get("item_name", ""),
        description=request.form.get("description", ""),
        qty_raw=request.form.get("quantity", "1"),
        unit_label=request.form.get("unit_label", ""),
        unit_price_raw=request.form.get("unit_price", ""),
        item_discount_raw=request.form.get("item_discount", "0"),
        actor=current_user,
    )
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))


@quoting_bp.route("/quotes/<int:quote_id>/items/<int:item_id>/delete", methods=["POST"])
@login_required
@permission_required("quoting.edit")
def delete_item(quote_id, item_id):
    quote = db.get_or_404(Quote, quote_id)
    if quote.status not in ("draft", "rejected"):
        flash("امکان حذف قلم در این وضعیت پیش‌فاکتور وجود ندارد.", "danger")
        return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))

    item = db.get_or_404(QuoteItem, item_id)
    if item.quote_id != quote.id:
        abort(400)

    item_name = item.item_name
    db.session.delete(item)
    db.session.flush()
    recalculate_quote_totals(quote, commit=True)
    log_audit(
        module="quoting_invoicing",
        action="QUOTE_ITEM_DELETED",
        description=f"حذف قلم «{item_name}» از پیش‌فاکتور {quote.quote_number}",
        entity_type="Quote",
        entity_id=quote.id,
        actor=current_user,
    )
    flash("قلم مورد نظر حذف و جمع‌های پیش‌فاکتور بازمحاسبه شد.", "info")
    return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))


@quoting_bp.route("/quotes/<int:quote_id>/import-survey", methods=["POST"])
@login_required
@permission_required("quoting.edit")
def import_survey(quote_id):
    quote = db.get_or_404(Quote, quote_id)
    survey_id = request.form.get("survey_id")
    survey = db.session.get(SiteSurvey, int(survey_id)) if survey_id and survey_id.isdigit() else None
    if not survey:
        flash("گزارش بازدید معتبر انتخاب نشده است.", "danger")
        return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))

    ok, msg = import_items_from_survey(quote, survey, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))


@quoting_bp.route("/quotes/<int:quote_id>/update-financials", methods=["POST"])
@login_required
@permission_required("quoting.edit")
def update_financials(quote_id):
    quote = db.get_or_404(Quote, quote_id)
    ok, msg = update_quote_financial_settings(
        quote=quote,
        title=request.form.get("title", quote.title),
        valid_until_raw=request.form.get("valid_until", ""),
        discount_type=request.form.get("discount_type", "amount"),
        discount_val_raw=request.form.get("discount_value", "0"),
        tax_rate_raw=request.form.get("tax_rate", "10"),
        notes=request.form.get("notes", ""),
        terms=request.form.get("terms_and_conditions", ""),
        actor=current_user,
    )
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))


@quoting_bp.route("/quotes/<int:quote_id>/workflow", methods=["POST"])
@login_required
@permission_required("quoting.edit")
def workflow_action(quote_id):
    quote = db.get_or_404(Quote, quote_id)
    action = (request.form.get("action") or "").strip()
    note = (request.form.get("note") or "").strip()

    if action in ("approve", "reject") and not current_user.has_permission("quoting.approve"):
        flash("برای تایید یا رد پیش‌فاکتور نیازمند دسترسی quoting.approve هستید.", "danger")
        return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))

    ok, msg = transition_quote_status(quote, action=action, note=note, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))


@quoting_bp.route("/quotes/<int:quote_id>/issue-invoice", methods=["POST"])
@login_required
@permission_required("invoices.issue")
def issue_from_quote(quote_id):
    quote = db.get_or_404(Quote, quote_id)
    inv, msg = create_invoice_from_quote(
        quote=quote,
        due_date_raw=request.form.get("due_date", ""),
        notes=request.form.get("notes", ""),
        issue_immediately=True,
        actor=current_user,
    )
    if not inv:
        flash(msg, "danger")
        return redirect(url_for("quoting_invoicing.quote_detail", quote_id=quote.id))

    flash(msg, "success")
    return redirect(url_for("quoting_invoicing.invoice_detail", invoice_id=inv.id))


@quoting_bp.route("/invoices/<int:invoice_id>")
@login_required
@permission_required("invoices.view")
def invoice_detail(invoice_id):
    invoice = db.get_or_404(Invoice, invoice_id)
    recalculate_invoice_totals_and_payments(invoice, commit=True)
    return render_template(
        "quoting_invoicing/invoice_detail.html",
        invoice=invoice,
        items=invoice.items.all(),
        payments=invoice.payments.all(),
        status_labels=INVOICE_STATUS_LABELS,
        payment_method_labels=PAYMENT_METHOD_LABELS,
    )


@quoting_bp.route("/invoices/<int:invoice_id>/issue", methods=["POST"])
@login_required
@permission_required("invoices.issue")
def issue_draft_invoice(invoice_id):
    invoice = db.get_or_404(Invoice, invoice_id)
    ok, msg = issue_invoice(invoice, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("quoting_invoicing.invoice_detail", invoice_id=invoice.id))


@quoting_bp.route("/invoices/<int:invoice_id>/payments/add", methods=["POST"])
@login_required
@permission_required("payments.record")
def add_payment(invoice_id):
    invoice = db.get_or_404(Invoice, invoice_id)
    ok, msg = record_invoice_payment(
        invoice=invoice,
        amount_raw=request.form.get("amount", "0"),
        payment_method=request.form.get("payment_method", "bank_transfer"),
        reference_code=request.form.get("reference_code", ""),
        payment_date_raw=request.form.get("payment_date", ""),
        notes=request.form.get("notes", ""),
        actor=current_user,
    )
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("quoting_invoicing.invoice_detail", invoice_id=invoice.id))


@quoting_bp.route("/invoices/<int:invoice_id>/payments/<int:payment_id>/void", methods=["POST"])
@login_required
@permission_required("payments.record")
def void_payment(invoice_id, payment_id):
    invoice = db.get_or_404(Invoice, invoice_id)
    payment = db.get_or_404(InvoicePayment, payment_id)
    if payment.invoice_id != invoice.id:
        abort(400)
    ok, msg = void_invoice_payment(payment, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("quoting_invoicing.invoice_detail", invoice_id=invoice.id))
