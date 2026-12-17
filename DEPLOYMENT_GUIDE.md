# راهنمای نصب، راه‌اندازی و استقرار فنی (فاز ۹)

## ۱. آماده‌سازی محیط پایتون و وابستگی‌ها
```bash
python -m venv .venv
source .venv/bin/activate   # در ویندوز: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

## ۲. تنظیم دیتابیس و مهاجرت جداول
1. سرویس PostgreSQL را روشن کنید و دیتابیس `erp_db` را بسازید.
2. مقدار `DATABASE_URL` و `SECRET_KEY` را در فایل `.env` تنظیم کنید.
3. دستورات مهاجرت و مقداردهی اولیه نقش‌ها و مجوزها را اجرا کنید:
```bash
flask db migrate -m "Phase 9 ops and deployment updates"
flask db upgrade
flask seed-rbac
flask check-system
```

## ۳. اجرای محیط توسعه و تولید
- **محیط توسعه:**
```bash
python run.py
```
- **محیط تولید با Gunicorn:**
```bash
gunicorn -w 4 -b 0.0.0.0:8000 "run:app"
```

## ۴. بررسی سلامت و پشتیبان‌گیری
- Endpoint سلامت سیستم: `GET /ops/health`
- پنل وضعیت فنی و پشتیبان‌گیری: `/ops/` (نیازمند دسترسی `ops.view` و برای پشتیبان‌گیری `ops.manage`)
