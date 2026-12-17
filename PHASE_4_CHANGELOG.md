# فاز ۴ — ماژول مرکزی پروژه (Project Hub)

## فایل‌های جدید اضافه‌شده در این فاز
- `app/modules/projects/`:
  - `__init__.py`, `models.py`, `services.py`, `routes.py`
  - مدل `Project` با کد یکتای پروژه، نام، وضعیت مشتری/لید (`lead` / `customer`)، اطلاعات تماس، شناسه قبض برق یکتا (`electricity_bill_id`)، استان/منطقه (با قابلیت افزودن سریع منطقه جدید)، نوع فعالیت، صنف، منبع ورود، معرف/همکار/واسطه، برچسب‌ها (`project_tags`)، مسئول/مالک فعلی پروژه (`owner_id`)، و فیلدهای محاسبه‌شده `status`، `stage`، `health` و `health_reasons`
  - مدل `ProjectOwnershipHistory` برای ثبت تاریخچه کامل انتقال مالکیت پروژه همراه با دلیل و کاربر ثبت‌کننده
  - موتور محاسبه خودکار `recompute_project_state(project)` برای محاسبه پویای `status`، `stage` و `health` (`green` / `yellow` / `red`) همراه با لیست دلایل دقیق (`health_reasons`) و ثبت در `AuditLog`
- `app/templates/projects/`:
  - `list.html`: فهرست پروژه‌ها با جستجو و فیلتر بر اساس وضعیت، مرحله، سلامت و مسئول
  - `wizard.html`: ویزارد سریع ۳ مرحله‌ای ایجاد پروژه (۱. اطلاعات هویتی و تماس ۲. موقعیت جغرافیایی، طبقه‌بندی و شناسه قبض برق ۳. مالکیت، برچسب‌ها و یادداشت اولیه) با امکان افزودن سریع منطقه
  - `overview.html`: صفحه Overview پروژه با نمایش لحظه‌ای Status/Stage/Health و دلایل سلامت، فرم ویرایش کارتی، فرم انتقال مالکیت و تاریخچه انتقال‌ها

## فایل‌های ویرایش‌شده از فازهای قبلی
- `app/__init__.py`: ثبت مدل‌های `projects` و Blueprint `projects_bp`، و افزودن مجوزهای فاز ۴ (`projects.view`, `projects.create`, `projects.edit`, `projects.transfer`) به `flask seed-rbac`
- `app/templates/base.html`: فعال‌سازی لینک منوی «پروژه‌ها» در بخش ماژول‌های عملیاتی

## دستورات دیتابیس و اجرا
پس از استخراج فایل ZIP روی پوشه قبلی `erp_project`:
```bash
flask db migrate -m "Phase 4 project hub module"
flask db upgrade
flask seed-rbac
python run.py
```
