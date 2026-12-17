# فاز ۱۰ نهایی — گزارش‌ها، تحلیل مدیریتی، خروجی CSV و ممیزی (Reports, Analytics & Final Release v1.0.0)

## فایل‌ها و بخش‌های اضافه‌شده یا به‌روزرسانی‌شده در این فاز
- `app/modules/reports/`:
  - `__init__.py`, `services.py`, `routes.py`
  - داشبورد و گزارش‌های تحلیلی یکپارچه شامل نمای کلی مدیریتی، عملکرد مالی و پیشرفت وظایف هر پروژه، ارزش‌گذاری و وضعیت حد نصاب موجودی انبارها، و فهرست لاگ ممیزی (`AuditLog`).
  - خروجی CSV با UTF-8 BOM برای گزارش عملکرد مالی پروژه‌ها (`/reports/export/projects.csv`) و ارزش موجودی انبارها (`/reports/export/inventory.csv`).
- `app/templates/reports/index.html`: رابط کاربری یکپارچه گزارش‌ها و دریافت خروجی CSV.
- `app/__init__.py` و `app/templates/base.html`: ثبت `reports_bp`، مجوزهای `reports.view` و `reports.export` در `flask seed-rbac`، و افزودن گزینه «گزارش‌ها و تحلیل» در منوی ناوبری.
- `app/config.py`: به‌روزرسانی نسخه سامانه به `1.0.0-final`.

## دستورات دیتابیس و اجرا (نسخه نهایی)
پس از استخراج فایل ZIP نهایی:
```bash
flask db migrate -m "Phase 10 final reports and analytics"
flask db upgrade
flask seed-rbac
flask check-system
python run.py
```
