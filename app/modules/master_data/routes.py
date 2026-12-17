from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.extensions import db
from app.modules.master_data.models import (
    Province,
    District,
    ActivityType,
    Guild,
    LeadSource,
    Referrer,
    UnitOfMeasure,
    Tag,
    ItemCategory,
    CatalogItem,
)
from app.modules.master_data.services import get_or_create_district, filter_catalog_items, parse_decimal
from app.modules.core.services import permission_required, log_audit

master_bp = Blueprint("master_data", __name__, url_prefix="/master-data")


@master_bp.route("/")
@login_required
@permission_required("master_data.view")
def index():
    return render_template(
        "master_data/index.html",
        provinces=Province.query.order_by(Province.name).all(),
        districts=District.query.order_by(District.id.desc()).all(),
        activity_types=ActivityType.query.order_by(ActivityType.name).all(),
        guilds=Guild.query.order_by(Guild.name).all(),
        lead_sources=LeadSource.query.order_by(LeadSource.name).all(),
        referrers=Referrer.query.order_by(Referrer.full_name).all(),
        units=UnitOfMeasure.query.order_by(UnitOfMeasure.name).all(),
        tags=Tag.query.order_by(Tag.name).all(),
        categories=ItemCategory.query.order_by(ItemCategory.name).all(),
    )


@master_bp.route("/province/add", methods=["POST"])
@login_required
@permission_required("master_data.manage")
def add_province():
    name = request.form.get("name", "").strip()
    if not name:
        flash("نام استان الزامی است.", "danger")
    elif Province.query.filter_by(name=name).first():
        flash("این استان قبلاً ثبت شده است.", "warning")
    else:
        p = Province(name=name, is_active=True)
        db.session.add(p)
        db.session.commit()
        log_audit("master_data", "PROVINCE_CREATED", f"ثبت استان: {name}", entity_type="Province", entity_id=p.id)
        flash("استان جدید ثبت شد.", "success")
    return redirect(url_for("master_data.index"))


@master_bp.route("/district/add", methods=["POST"])
@login_required
@permission_required("master_data.manage")
def add_district():
    province_id = int(request.form.get("province_id"))
    name = request.form.get("name", "").strip()
    dist, msg = get_or_create_district(province_id, name, actor=current_user)
    flash(msg, "success" if dist else "danger")
    return redirect(url_for("master_data.index"))


@master_bp.route("/api/districts/<int:province_id>")
@login_required
def api_districts_by_province(province_id):
    dists = District.query.filter_by(province_id=province_id, is_active=True).order_by(District.name).all()
    return jsonify([{"id": d.id, "name": d.name} for d in dists])


@master_bp.route("/simple/add/<entity_type>", methods=["POST"])
@login_required
@permission_required("master_data.manage")
def add_simple_lookup(entity_type):
    name = request.form.get("name", "").strip()
    if not name:
        flash("عنوان نمی‌تواند خالی باشد.", "danger")
        return redirect(url_for("master_data.index"))

    model_map = {
        "activity": (ActivityType, "name", "نوع فعالیت"),
        "guild": (Guild, "name", "صنف"),
        "lead_source": (LeadSource, "name", "منبع ورود"),
        "unit": (UnitOfMeasure, "name", "واحد شمارش"),
        "tag": (Tag, "name", "برچسب"),
    }
    entry = model_map.get(entity_type)
    if not entry:
        flash("نوع اطلاعات پایه نامعتبر است.", "danger")
        return redirect(url_for("master_data.index"))

    model_cls, field_name, label_fa = entry
    if model_cls.query.filter(getattr(model_cls, field_name) == name).first():
        flash(f"این {label_fa} قبلاً ثبت شده است.", "warning")
        return redirect(url_for("master_data.index"))

    kwargs = {field_name: name, "is_active": True}
    if entity_type == "tag":
        kwargs["color"] = request.form.get("color", "#1e40af")
    if entity_type == "unit":
        kwargs["symbol"] = request.form.get("symbol", "").strip() or None

    obj = model_cls(**kwargs)
    db.session.add(obj)
    db.session.commit()
    log_audit("master_data", f"{entity_type.upper()}_CREATED", f"ثبت {label_fa}: {name}", entity_type=model_cls.__name__, entity_id=obj.id)
    flash(f"{label_fa} جدید با موفقیت ثبت شد.", "success")
    return redirect(url_for("master_data.index"))


@master_bp.route("/referrer/add", methods=["POST"])
@login_required
@permission_required("master_data.manage")
def add_referrer():
    full_name = request.form.get("full_name", "").strip()
    referrer_type = request.form.get("referrer_type", "referrer")
    mobile = request.form.get("mobile", "").strip() or None
    commission_note = request.form.get("commission_note", "").strip() or None
    if not full_name:
        flash("نام معرف/همکار/واسطه الزامی است.", "danger")
    else:
        ref = Referrer(full_name=full_name, referrer_type=referrer_type, mobile=mobile, commission_note=commission_note, is_active=True)
        db.session.add(ref)
        db.session.commit()
        log_audit("master_data", "REFERRER_CREATED", f"ثبت معرف/همکار: {full_name}", entity_type="Referrer", entity_id=ref.id)
        flash("معرف/همکار/واسطه جدید ثبت شد.", "success")
    return redirect(url_for("master_data.index"))


@master_bp.route("/category/add", methods=["POST"])
@login_required
@permission_required("master_data.manage")
def add_category():
    name = request.form.get("name", "").strip()
    parent_id_raw = request.form.get("parent_id", "").strip()
    parent_id = int(parent_id_raw) if parent_id_raw else None
    if not name:
        flash("نام گروه کالایی/خدماتی الزامی است.", "danger")
    else:
        cat = ItemCategory(name=name, parent_id=parent_id, is_active=True)
        db.session.add(cat)
        db.session.commit()
        log_audit("master_data", "CATEGORY_CREATED", f"ثبت گروه کاتالوگ: {name}", entity_type="ItemCategory", entity_id=cat.id)
        flash("گروه کاتالوگ جدید ثبت شد.", "success")
    return redirect(url_for("master_data.index"))


@master_bp.route("/catalog")
@login_required
@permission_required("master_data.view")
def catalog_list():
    search = request.args.get("q", "").strip()
    item_type = request.args.get("item_type", "").strip()
    category_id = request.args.get("category_id", "").strip()
    items = filter_catalog_items(search, item_type, category_id)
    categories = ItemCategory.query.order_by(ItemCategory.name).all()
    return render_template(
        "master_data/catalog_list.html",
        items=items,
        categories=categories,
        filters={"q": search, "item_type": item_type, "category_id": category_id},
    )


@master_bp.route("/catalog/create", methods=["GET", "POST"])
@login_required
@permission_required("master_data.manage")
def catalog_create():
    categories = ItemCategory.query.filter_by(is_active=True).order_by(ItemCategory.name).all()
    units = UnitOfMeasure.query.filter_by(is_active=True).order_by(UnitOfMeasure.name).all()

    if request.method == "POST":
        code = request.form.get("code", "").strip()
        name = request.form.get("name", "").strip()
        if not code or not name:
            flash("کد یکتا و نام کالا/خدمت الزامی است.", "danger")
        elif CatalogItem.query.filter_by(code=code).first():
            flash("این کد کالا/خدمت قبلاً ثبت شده است.", "danger")
        else:
            item = CatalogItem(
                code=code,
                name=name,
                item_type=request.form.get("item_type", "main_product"),
                category_id=int(request.form.get("category_id")) if request.form.get("category_id") else None,
                unit_id=int(request.form.get("unit_id")) if request.form.get("unit_id") else None,
                base_price=parse_decimal(request.form.get("base_price"), "0"),
                min_stock=parse_decimal(request.form.get("min_stock"), "0"),
                track_serial=bool(request.form.get("track_serial")),
                description=request.form.get("description", "").strip() or None,
                is_active=True,
            )
            db.session.add(item)
            db.session.commit()
            log_audit("master_data", "CATALOG_ITEM_CREATED", f"ثبت آیتم کاتالوگ: {item.code} - {item.name}", entity_type="CatalogItem", entity_id=item.id)
            flash("آیتم جدید با موفقیت به کاتالوگ اضافه شد.", "success")
            return redirect(url_for("master_data.catalog_list"))

    return render_template("master_data/catalog_form.html", item=None, categories=categories, units=units)


@master_bp.route("/catalog/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
@permission_required("master_data.manage")
def catalog_edit(item_id):
    item = db.get_or_404(CatalogItem, item_id)
    categories = ItemCategory.query.filter_by(is_active=True).order_by(ItemCategory.name).all()
    units = UnitOfMeasure.query.filter_by(is_active=True).order_by(UnitOfMeasure.name).all()

    if request.method == "POST":
        item.name = request.form.get("name", item.name).strip()
        item.item_type = request.form.get("item_type", item.item_type)
        item.category_id = int(request.form.get("category_id")) if request.form.get("category_id") else None
        item.unit_id = int(request.form.get("unit_id")) if request.form.get("unit_id") else None
        item.base_price = parse_decimal(request.form.get("base_price"), str(item.base_price))
        item.min_stock = parse_decimal(request.form.get("min_stock"), str(item.min_stock))
        item.track_serial = bool(request.form.get("track_serial"))
        item.description = request.form.get("description", "").strip() or None
        db.session.commit()
        log_audit("master_data", "CATALOG_ITEM_UPDATED", f"ویرایش آیتم کاتالوگ: {item.code}", entity_type="CatalogItem", entity_id=item.id)
        flash("تغییرات آیتم کاتالوگ ذخیره شد.", "success")
        return redirect(url_for("master_data.catalog_list"))

    return render_template("master_data/catalog_form.html", item=item, categories=categories, units=units)
