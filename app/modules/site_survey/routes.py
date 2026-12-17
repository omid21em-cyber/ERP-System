import os
from flask import Blueprint, render_template, request, redirect, url_for, flash, send_from_directory, current_app, abort
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.auth.models import User
from app.modules.projects.models import Project
from app.modules.tasks.models import Task
from app.modules.master_data.models import CatalogItem
from app.modules.site_survey.models import SiteSurvey, SiteSurveyItem, SiteSurveyAttachment
from app.modules.site_survey.services import (
    SURVEY_STATUS_LABELS,
    parse_survey_datetime,
    add_survey_item,
    save_survey_attachment,
    review_survey,
    filter_surveys,
)
from app.modules.core.services import permission_required, log_audit

site_survey_bp = Blueprint("site_survey", __name__, url_prefix="/surveys")


@site_survey_bp.route("/")
@login_required
@permission_required("site_survey.view")
def list_surveys():
    filters = {
        "q": request.args.get("q", "").strip(),
        "status": request.args.get("status", "").strip(),
        "surveyor_id": request.args.get("surveyor_id", "").strip(),
        "project_id": request.args.get("project_id", "").strip(),
    }
    surveys = filter_surveys(**filters)
    users = User.query.filter_by(status="active").order_by(User.first_name, User.last_name).all()
    projects = Project.query.filter(Project.is_archived.is_(False)).order_by(Project.id.desc()).all()
    return render_template(
        "site_survey/list.html",
        surveys=surveys,
        users=users,
        projects=projects,
        filters=filters,
        status_labels=SURVEY_STATUS_LABELS,
    )


@site_survey_bp.route("/create", methods=["GET", "POST"])
@login_required
@permission_required("site_survey.create")
def create_survey():
    projects = Project.query.filter(Project.is_archived.is_(False)).order_by(Project.id.desc()).all()
    users = User.query.filter_by(status="active").order_by(User.first_name, User.last_name).all()
    tasks = Task.query.order_by(Task.id.desc()).limit(100).all()
    catalog_items = CatalogItem.query.filter_by(is_active=True).order_by(CatalogItem.name).all()

    preselected_project_id = request.args.get("project_id", "").strip()

    if request.method == "POST":
        project_id = int(request.form["project_id"]) if request.form.get("project_id") else None
        project = db.session.get(Project, project_id) if project_id else None
        if not project:
            flash("انتخاب پروژه مرتبط برای ثبت گزارش بازدید الزامی است.", "danger")
            return render_template(
                "site_survey/form.html",
                projects=projects,
                users=users,
                tasks=tasks,
                catalog_items=catalog_items,
                preselected_project_id=preselected_project_id,
            )

        task_id = int(request.form["task_id"]) if request.form.get("task_id") else None
        surveyor_id = int(request.form["surveyor_id"]) if request.form.get("surveyor_id") else current_user.id
        survey_date = parse_survey_datetime(request.form.get("survey_date", ""))

        survey = SiteSurvey(
            project_id=project.id,
            task_id=task_id,
            surveyor_id=surveyor_id,
            survey_date=survey_date,
            status="submitted" if request.form.get("submit_for_review") == "1" else "draft",
            site_condition=request.form.get("site_condition", "").strip() or None,
            estimated_capacity=request.form.get("estimated_capacity", "").strip() or None,
            technical_notes=request.form.get("technical_notes", "").strip() or None,
            summary_findings=request.form.get("summary_findings", "").strip() or None,
        )
        db.session.add(survey)
        db.session.flush()

        # Optional first item right from creation form
        if request.form.get("initial_item_name", "").strip() or request.form.get("initial_catalog_item_id"):
            add_survey_item(
                survey=survey,
                catalog_item_id=request.form.get("initial_catalog_item_id"),
                item_name=request.form.get("initial_item_name", ""),
                qty_raw=request.form.get("initial_qty", "1"),
                unit_label=request.form.get("initial_unit", "عدد"),
                notes=request.form.get("initial_item_notes", ""),
                actor=current_user,
            )

        # Optional attachment right from creation form
        if "attachment" in request.files and request.files["attachment"].filename:
            ok_att, msg_att = save_survey_attachment(
                survey=survey,
                file_storage=request.files["attachment"],
                caption=request.form.get("attachment_caption", ""),
                actor=current_user,
            )
            flash(msg_att, "success" if ok_att else "warning")

        db.session.commit()
        log_audit(
            module="site_survey",
            action="SURVEY_CREATED",
            description=f"ثبت گزارش بازدید #{survey.id} برای پروژه {project.code}",
            entity_type="SiteSurvey",
            entity_id=survey.id,
            actor=current_user,
        )
        flash("گزارش بازدید و کارشناسی محل با موفقیت ثبت شد.", "success")
        return redirect(url_for("site_survey.detail", survey_id=survey.id))

    return render_template(
        "site_survey/form.html",
        projects=projects,
        users=users,
        tasks=tasks,
        catalog_items=catalog_items,
        preselected_project_id=preselected_project_id,
    )


@site_survey_bp.route("/<int:survey_id>")
@login_required
@permission_required("site_survey.view")
def detail(survey_id):
    survey = db.get_or_404(SiteSurvey, survey_id)
    catalog_items = CatalogItem.query.filter_by(is_active=True).order_by(CatalogItem.name).all()
    return render_template(
        "site_survey/detail.html",
        survey=survey,
        items=survey.items.all(),
        attachments=survey.attachments.all(),
        catalog_items=catalog_items,
        status_labels=SURVEY_STATUS_LABELS,
    )


@site_survey_bp.route("/<int:survey_id>/items/add", methods=["POST"])
@login_required
@permission_required("site_survey.edit")
def add_item(survey_id):
    survey = db.get_or_404(SiteSurvey, survey_id)
    ok, msg = add_survey_item(
        survey=survey,
        catalog_item_id=request.form.get("catalog_item_id"),
        item_name=request.form.get("item_name", ""),
        qty_raw=request.form.get("quantity", "1"),
        unit_label=request.form.get("unit_label", "عدد"),
        notes=request.form.get("notes", ""),
        actor=current_user,
    )
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("site_survey.detail", survey_id=survey.id))


@site_survey_bp.route("/<int:survey_id>/items/<int:item_id>/delete", methods=["POST"])
@login_required
@permission_required("site_survey.edit")
def delete_item(survey_id, item_id):
    survey = db.get_or_404(SiteSurvey, survey_id)
    item = db.get_or_404(SiteSurveyItem, item_id)
    if item.survey_id != survey.id:
        abort(400)
    db.session.delete(item)
    db.session.commit()
    log_audit(
        module="site_survey",
        action="SURVEY_ITEM_DELETED",
        description=f"حذف قلم «{item.item_name}» از گزارش بازدید #{survey.id}",
        entity_type="SiteSurvey",
        entity_id=survey.id,
        actor=current_user,
    )
    flash("قلم مورد نظر از فهرست بازدید حذف شد.", "info")
    return redirect(url_for("site_survey.detail", survey_id=survey.id))


@site_survey_bp.route("/<int:survey_id>/attachments/upload", methods=["POST"])
@login_required
@permission_required("site_survey.edit")
def upload_attachment(survey_id):
    survey = db.get_or_404(SiteSurvey, survey_id)
    file_storage = request.files.get("attachment")
    caption = request.form.get("caption", "")
    ok, msg = save_survey_attachment(survey, file_storage, caption=caption, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("site_survey.detail", survey_id=survey.id))


@site_survey_bp.route("/<int:survey_id>/attachments/<int:att_id>/download")
@login_required
@permission_required("site_survey.view")
def download_attachment(survey_id, att_id):
    survey = db.get_or_404(SiteSurvey, survey_id)
    att = db.get_or_404(SiteSurveyAttachment, att_id)
    if att.survey_id != survey.id:
        abort(400)
    base_upload = os.path.abspath(current_app.config["UPLOAD_FOLDER"])
    abs_file = os.path.abspath(os.path.join(base_upload, att.stored_filename))
    if not abs_file.startswith(base_upload) or not os.path.exists(abs_file):
        flash("فایل پیوست در فضای ذخیره‌سازی یافت نشد.", "danger")
        return redirect(url_for("site_survey.detail", survey_id=survey.id))
    directory = os.path.dirname(abs_file)
    filename = os.path.basename(abs_file)
    return send_from_directory(directory, filename, as_attachment=True, download_name=att.original_filename)


@site_survey_bp.route("/<int:survey_id>/review", methods=["POST"])
@login_required
@permission_required("site_survey.edit")
def review(survey_id):
    survey = db.get_or_404(SiteSurvey, survey_id)
    decision = request.form.get("decision", "").strip()
    review_note = request.form.get("review_note", "").strip()
    if decision in ("approved", "rejected") and not current_user.has_permission("site_survey.approve"):
        flash("برای تایید یا رد نهایی گزارش بازدید نیازمند دسترسی site_survey.approve هستید.", "danger")
        return redirect(url_for("site_survey.detail", survey_id=survey.id))
    ok, msg = review_survey(survey, decision, review_note, actor=current_user)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("site_survey.detail", survey_id=survey.id))
