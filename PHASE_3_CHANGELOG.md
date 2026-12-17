# فاز ۳ — اطلاعات پایه (Master Data) و کاتالوگ کالا و خدمات

## فایل‌های جدید اضافه‌شده در این فاز
- `app/modules/master_data/`:
  - `__init__.py`, `models.py`, `services.py`, `routes.py`
  - مدل‌های `Province`، `District` (با پشتیبانی از افزودن سریع داخل فرم‌ها)، `ActivityType`، `Guild`، `LeadSource`، `Referrer` (همکار/معرف/واسطه)، `UnitOfMeasure`، `Tag` و `ItemCategory` + `CatalogItem` (محصول اصلی، ملزومات، خدمات، گروه‌بندی دو سطحی، کد یکتا، قیمت پایه و حداقل موجودی)
- `app/templates/master_data/`:
  - `index.html`: مدیریت یکپارچه اطلاعات پایه
  - `catalog_list.html` و `catalog_form.html`: مدیریت کاتالوگ کالا، ملزومات و خدمات

## فایل‌های ویرایش‌شده از فازهای قبلی
- `app/__init__.py`: ثبت Blueprint `master_data` و افزودن دستورات CLI `flask seed-master` و `flask seed-rbac` (به‌روزشده با مجوزهای فاز ۳)
- `app/templates/base.html`: فعال‌سازی لینک‌های منوی راست «اطلاعات پایه» و «کاتالوگ کالا و خدمات»

## دستورات دیتابیس و اجرا
```bash
flask db migrate -m "Phase 3 master data and catalog"
flask db upgrade
flask seed-rbac
flask seed-master
python run.py
```
