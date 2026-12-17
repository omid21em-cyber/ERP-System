from decimal import Decimal
from sqlalchemy import or_
from app.extensions import db
from app.modules.master_data.models import Province, District, CatalogItem
from app.modules.core.services import log_audit


def get_or_create_district(province_id: int, district_name: str, actor=None):
    district_name = (district_name or "").strip()
    if not district_name:
        return None, "نام منطقه نمی‌تواند خالی باشد."

    province = db.session.get(Province, province_id)
    if not province:
        return None, "استان انتخاب‌شده معتبر نیست."

    existing = District.query.filter_by(province_id=province.id, name=district_name).first()
    if existing:
        return existing, "این منطقه از قبل در استان ثبت شده است."

    dist = District(province_id=province.id, name=district_name, is_active=True)
    db.session.add(dist)
    db.session.commit()
    log_audit(
        module="master_data",
        action="DISTRICT_CREATED",
        description=f"افزودن منطقه «{dist.name}» در استان «{province.name}»",
        entity_type="District",
        entity_id=dist.id,
        actor=actor,
    )
    return dist, "منطقه جدید با موفقیت ثبت شد."


def filter_catalog_items(search="", item_type="", category_id=""):
    query = CatalogItem.query
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(or_(CatalogItem.code.ilike(s), CatalogItem.name.ilike(s)))
    if item_type:
        query = query.filter(CatalogItem.item_type == item_type)
    if category_id:
        try:
            query = query.filter(CatalogItem.category_id == int(category_id))
        except ValueError:
            pass
    return query.order_by(CatalogItem.id.desc()).all()


def parse_decimal(val, default="0"):
    try:
        cleaned = str(val or default).replace(",", "").strip()
        return Decimal(cleaned)
    except Exception:
        return Decimal(default)
