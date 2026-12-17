# فاز ۹ — فنی، نصب و استقرار (Ops, Deployment & Hardening)

## فایل‌ها و بخش‌های اضافه‌شده یا به‌روزرسانی‌شده در این فاز
- `app/config.py`: افزودن تنظیمات محیطی (`DevelopmentConfig`، `ProductionConfig`، `CONFIG_MAP`)، تنظیمات امنیتی کوکی‌ها، و مسیرهای `BACKUP_FOLDER` و `LOG_FOLDER`.
- `app/modules/ops/`:
  - `__init__.py`, `services.py`, `routes.py`
  - پایش سلامت دیتابیس (`SELECT 1`)، وضعیت پوشه‌های ذخیره‌سازی و فضای دیسک، جمع‌آوری آمار کلی سیستم و بررسی پیکربندی.
  - Endpoint سلامت `/ops/health` (خروجی JSON مناسب برای مانیتورینگ و Reverse Proxy).
  - امکان ایجاد نسخه پشتیبان فشرده از فایل‌های `storage` و دانلود آن‌ها در `/ops/`.
- `app/templates/ops/index.html`: داشبورد وضعیت فنی، سلامت سیستم و مدیریت نسخه‌های پشتیبان.
- `app/__init__.py`: ثبت `ops_bp`، مجوزهای `ops.view` و `ops.manage`، لاگ چرخشی (`RotatingFileHandler`)، مدیریت خطاهای `404` و `500` با `db.session.rollback()` و دستور CLI `flask check-system`.
- `app/templates/base.html`: افزودن گزینه «وضعیت فنی و پشتیبان» در منوی ناوبری برای کاربران دارای مجوز `ops.view`.
- `requirements.txt`, `.env.example`, `DEPLOYMENT_GUIDE.md`: افزودن `gunicorn`، نمونه تنظیمات محیطی و راهنمای نصب و استقرار.
