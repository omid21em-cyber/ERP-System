from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.auth.models import User
from app.modules.master_data.models import (
    Province,
    District,
    ActivityType,
    Guild,
    LeadSource,
    Referrer,
    Tag,
)
from app.modules.master_data.services import get_or_create_district
from app.modules.projects.models import Project
from app.modules.projects.services import (
    STATUS_LABELS,
    STAGE_LABELS,
    HEALTH_LABELS,
    generate_project_code,
    check_electricity_bill_unique,
    recompute_project_state,
    get_health_reasons,
    transfer_project_ownership,
    filter_projects,
)
from app.modules.tasks.services import TASK_TYPE_LABELS, TASK_PRIORITY_LABELS, TASK_STATUS_LABELS
from app.modules.site_survey.services import SURVEY_STATUS_LABELS
from app.modules.quoting_invoicing.services import QUOTE_STATUS_LABELS, INVOICE_STATUS_LABELS
from app.modules.inventory.services import MOVEMENT_TYPE_LABELS, RESERVATION_STATUS_LABELS
from app.modules.core.services import permission_required, log_audit

projects_bp = Blueprint("projects", __name__, url_prefix="/projects")


def _load_form_lookups():
    return {
        "provinces": Province.query.filter_by(is_active=True).order_by(Province.name).all(),
        "districts": District.query.filter_by(is_active=True).order_by(District.name).all(),
        "activity_types": ActivityType.query.filter_by(is_active=True).order_by(ActivityType.name).all(),
        "guilds": Guild.query.filter_by(is_active=True).order_by(Guild.name).all(),
        "lead_sources": LeadSource.query.filter_by(is_active=True).order_by(LeadSource.name).all(),
        "referrers": Referrer.query.filter_by(is_active=True).order_by(Referrer.full_name).all(),
        "tags": Tag.query.filter_by(is_active=True).order_by(Tag.name).all(),
        "users": User.query.filter_by(status="active").order_by(User.first_name, User.last_name).all(),
    }


@projects_bp.route("/")
@login_required
@permission_required("projects.view")
def list_projects():
    filters = {
        "q": request.args.get("q", "").strip(),
        "status": request.args.get("status", "").strip(),
        "stage": request.args.get("stage", "").strip(),
        "health": request.args.get("health", "").strip(),
        "owner_id": request.args.get("owner_id", "").strip(),
    }
    projects = filter_projects(**filters)
    users = User.query.filter_by(status="active").order_by(User.first_name, User.last_name).all()
    return render_template(
        "projects/list.html",
        projects=projects,
        users=users,
        filters=filters,
        status_labels=STATUS_LABELS,
        stage_labels=STAGE_LABELS,
        health_labels=HEALTH_LABELS,
    )


@projects_bp.route("/create", methods=["GET", "POST"])
@login_required
@permission_required("projects.create")
def create_wizard():
    lookups = _load_form_lookups()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        contact_name = request.form.get("contact_name", "").strip()
        mobile = request.form.get("mobile", "").strip()
        bill_raw = request.form.get("electricity_bill_id", "").strip()

        is_unique, bill_or_err = check_electricity_bill_unique(bill_raw)
        if not title or not contact_name or not mobile:
            flash("عنوان پروژه، نام مخاطب و شماره موبایل الزامی است.", "danger")
        elif not is_unique:
            flash(bill_or_err, "danger")
        else:
            province_id = int(request.form["province_id"]) if request.form.get("province_id") else None
            district_id = int(request.form["district_id"]) if request.form.get("district_id") else None

            quick_district = request.form.get("quick_district_name", "").strip()
            if quick_district and province_id:
                dist_obj, msg = get_or_create_district(province_id, quick_district, actor=current_user)
                if dist_obj:
                    district_id = dist_obj.id
                flash(msg, "info")

            owner_id = int(request.form["owner_id"]) if request.form.get("owner_id") else current_user.id

            project = Project(
                code=generate_project_code(),
                title=title,
                client_type=request.form.get("client_type", "lead"),
                contact_name=contact_name,
                mobile=mobile,
                phone=request.form.get("phone", "").strip() or None,
                email=request.form.get("email", "").strip() or None,
                electricity_bill_id=bill_or_err,
                province_id=province_id,
                district_id=district_id,
                address=request.form.get("address", "").strip() or None,
                activity_type_id=int(request.form["activity_type_id"]) if request.form.get("activity_type_id") else None,
                guild_id=int(request.form["guild_id"]) if request.form.get("guild_id") else None,
                lead_source_id=int(request.form["lead_source_id"]) if request.form.get("lead_source_id") else None,
                referrer_id=int(request.form["referrer_id"]) if request.form.get("referrer_id") else None,
                owner_id=owner_id,
                status="active",
                notes=request.form.get("notes", "").strip() or None,
            )

            selected_tag_ids = [int(x) for x in request.form.getlist("tag_ids") if x.isdigit()]
            if selected_tag_ids:
                project.tags = Tag.query.filter(Tag.id.in_(selected_tag_ids)).all()

            db.session.add(project)
            db.session.flush()
            recompute_project_state(project, actor=current_user, commit=True)

            log_audit(
                module="projects",
                action="PROJECT_CREATED",
                description=f"ایجاد پروژه جدید {project.code} - {project.title}",
                entity_type="Project",
                entity_id=project.id,
                actor=current_user,
            )
            flash(f"پروژه «{project.code}» با موفقیت ایجاد شد.", "success")
            return redirect(url_for("projects.overview", project_id=project.id))

    return render_template(
        "projects/wizard.html",
        suggested_code=generate_project_code(),
        **lookups,
    )


@projects_bp.route("/<int:project_id>")
@login_required
@permission_required("projects.view")
def overview(project_id):
    project = db.get_or_404(Project, project_id)
    recompute_project_state(project, commit=True)
    lookups = _load_form_lookups()
    project_tasks = project.tasks.all()
    project_surveys = project.site_surveys.all()
    project_quotes = project.quotes.all()
    project_invoices = project.invoices.all()
    project_movements = project.stock_movements.all()
    project_reservations = project.stock_reservations.all()
    return render_template(
        "projects/overview.html",
        project=project,
        project_tasks=project_tasks,
        project_surveys=project_surveys,
        health_reasons=get_health_reasons(project),
        status_labels=STATUS_LABELS,
        stage_labels=STAGE_LABELS,
        health_labels=HEALTH_LABELS,
        task_type_labels=TASK_TYPE_LABELS,
        task_priority_labels=TASK_PRIORITY_LABELS,
        task_status_labels=TASK_STATUS_LABELS,
        survey_status_labels=SURVEY_STATUS_LABELS,
        project_quotes=project_quotes,
        project_invoices=project_invoices,
        quote_status_labels=QUOTE_STATUS_LABELS,
        invoice_status_labels=INVOICE_STATUS_LABELS,
        project_movements=project_movements,
        project_reservations=project_reservations,
        movement_type_labels=MOVEMENT_TYPE_LABELS,
        reservation_status_labels=RESERVATION_STATUS_LABELS,
        **lookups,
    )


@projects_bp.route("/<int:project_id>/update-card", methods=["POST"])
@login_required
@permission_required("projects.edit")
def update_card(project_id):
    project = db.get_or_404(Project, project_id)
    card_section = request.form.get("card_section", "general")

    if card_section == "identity":
        project.title = request.form.get("title", project.title).strip() or project.title
        project.client_type = request.form.get("client_type", project.client_type)
        project.contact_name = request.form.get("contact_name", project.contact_name).strip() or project.contact_name
        project.mobile = request.form.get("mobile", project.mobile).strip() or project.mobile
        project.phone = request.form.get("phone", "").strip() or None
        project.email = request.form.get("email", "").strip() or None
        new_status = request.form.get("status")
        if new_status in STATUS_LABELS:
            project.status = new_status

    elif card_section == "location_bill":
        bill_raw = request.form.get("electricity_bill_id", "").strip()
        is_unique, bill_or_err = check_electricity_bill_unique(bill_raw, exclude_project_id=project.id)
        if not is_unique:
            flash(bill_or_err, "danger")
            return redirect(url_for("projects.overview", project_id=project.id))

        project.electricity_bill_id = bill_or_err
        project.province_id = int(request.form["province_id"]) if request.form.get("province_id") else None
        district_id = int(request.form["district_id"]) if request.form.get("district_id") else None
        quick_district = request.form.get("quick_district_name", "").strip()
        if quick_district and project.province_id:
            dist_obj, msg = get_or_create_district(project.province_id, quick_district, actor=current_user)
            if dist_obj:
                district_id = dist_obj.id
            flash(msg, "info")
        project.district_id = district_id
        project.address = request.form.get("address", "").strip() or None

    elif card_section == "classification_notes":
        project.activity_type_id = int(request.form["activity_type_id"]) if request.form.get("activity_type_id") else None
        project.guild_id = int(request.form["guild_id"]) if request.form.get("guild_id") else None
        project.lead_source_id = int(request.form["lead_source_id"]) if request.form.get("lead_source_id") else None
        project.referrer_id = int(request.form["referrer_id"]) if request.form.get("referrer_id") else None
        project.notes = request.form.get("notes", "").strip() or None
        selected_tag_ids = [int(x) for x in request.form.getlist("tag_ids") if x.isdigit()]
        project.tags = Tag.query.filter(Tag.id.in_(selected_tag_ids)).all() if selected_tag_ids else []

    recompute_project_state(project, actor=current_user, commit=True)
    log_audit(
        module="projects",
        action="PROJECT_CARD_UPDATED",
        description=f"به‌روزرسانی کارت ({card_section}) در پروژه {project.code}",
        entity_type="Project",
        entity_id=project.id,
        actor=current_user,
    )
    flash("تغییرات کارت با موفقیت ذخیره و وضعیت پروژه بازمحاسبه شد.", "success")
    return redirect(url_for("projects.overview", project_id=project.id))


@projects_bp.route("/<int:project_id>/transfer-owner", methods=["POST"])
@login_required
@permission_required("projects.transfer")
def transfer_owner(project_id):
    project = db.get_or_404(Project, project_id)
    to_user_id = int(request.form["to_user_id"]) if request.form.get("to_user_id") else None
    reason = request.form.get("reason", "").strip()
    ok, msg = transfer_project_ownership(project, to_user_id, reason, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("projects.overview", project_id=project.id))
