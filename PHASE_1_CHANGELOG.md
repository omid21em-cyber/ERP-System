# فاز ۱ — هسته برنامه، دیتابیس PostgreSQL، امنیت و احراز هویت (ERP Core & Auth)

## فایل‌های ایجاد شده در این فاز
- `run.py`: نقطه ورود اجرای اپلیکیشن Flask
- `requirements.txt` و `.env.example`: وابستگی‌ها و تنظیمات اتصال به PostgreSQL
- `app/__init__.py`: Application Factory، ثبت Blueprintها، مدیریت نشست (Idle Timeout 15m و Max Duration 60m) و ریدایرکت اجباری به تغییر رمز
- `app/config.py`: پیکربندی دیتابیس PostgreSQL، پارامترهای امنیتی (۵ تلاش ناموفق = قفل موقت، تایم‌اوت‌ها)
- `app/extensions.py`: نمونه‌های SQLAlchemy، Migrate، LoginManager و CSRFProtect
- `app/utils/jalali.py`: تبدیل تاریخ UTC دیتابیس به تاریخ شمسی برای نمایش در رابط کاربری
- `app/modules/core/`:
  - `models.py`: مدل پایه (`BaseModel`)، مدل تنظیمات سیستمی (`SystemSetting`) و مدل تغییرناپذیر `AuditLog`
  - `services.py`: سرویس ثبت رخداد در `AuditLog`، مدیریت تنظیمات و اعتبارسنجی مجوزها (`permission_required`)
  - `routes.py`: داشبورد اولیه و API تمدید نشست (`+10 دقیقه`)
- `app/modules/auth/`:
  - `models.py`: مدل اولیه `User`، `Role`، `Permission`، `UserSession` و `LoginHistory` (آماده اتصال کامل به فاز ۲)
  - `services.py`: منطق ورود، قفل حساب پس از ۵ تلاش ناموفق، CAPTCHA تطبیقی، تغییر رمز اجباری پس از قفل/ورود اول و مدیریت تک‌نشست فعال
  - `routes.py`: مسیرهای Login، Logout، Change Password و بازیابی رمز
- `app/templates/` و `app/static/`:
  - قالب یکپارچه راست‌به‌چپ (RTL) شامل Top Header، منوی راست جمع‌شونده (Collapsible Right Sidebar)، هشدار انقضای نشست و استایل‌های پایه

## دستورات راه‌اندازی و دیتابیس
1. یک دیتابیس در PostgreSQL ایجاد کنید (مثلاً `erp_db`).
2. فایل `.env.example` را به `.env` تغییر نام دهید و `DATABASE_URL` را تنظیم کنید.
3. کتابخانه‌ها را نصب کنید:
   ```bash
   pip install -r requirements.txt
   ```
4. جداول دیتابیس را بسازید و داده‌های اولیه (نقش ادمین کل و کاربر ادمین پیش‌فرض) را ایجاد کنید:
   ```bash
   flask db init
   flask db migrate -m "Phase 1 core and auth"
   flask db upgrade
   flask seed-init
   ```
5. برنامه را اجرا کنید:
   ```bash
   python run.py
   ```
   - نام کاربری پیش‌فرض: `admin`
   - رمز عبور پیش‌فرض: `Admin@1234` (در اولین ورود ملزم به تغییر رمز خواهید شد)
