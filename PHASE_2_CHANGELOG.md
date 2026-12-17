# فاز ۲ — مدیریت کاربران، نقش‌ها، دسترسی‌ها و ویزارد راه‌اندازی اولیه

## فایل‌های جدید اضافه‌شده در این فاز
- `app/utils/jalali.py`: افزودن ابزار تبدیل تاریخ شمسی به میلادی (`jalali_to_gregorian_date`) و محاسبه خودکار سن (`calculate_age`)
- `app/modules/users/`:
  - `__init__.py`, `models.py`, `services.py`, `routes.py`
  - مدل‌های `Department` و `JobTitle`، مدیریت کامل کاربران (اطلاعات فردی و شغلی، محاسبه خودکار سن، وضعیت فعال/غیرفعال/قفل، پروفایل کاربر، ریست رمز توسط ادمین، لغو نشست‌های فعال هنگام غیرفعال‌سازی و حذف فیزیکی مشروط به نداشتن سوابق عملیاتی)
- `app/modules/roles/`:
  - `__init__.py`, `models.py`, `services.py`, `routes.py`
  - مدیریت نقش‌ها (چندنقشی برای هر کاربر + نقش محافظت‌شده `super_admin` غیرقابل حذف و غیرقابل ویرایش، پیش‌نمایش خلاصه دسترسی‌ها، جلوگیری از تداخل سطوح دسترسی، مجوزهای مستقیم/موقت کاربر و بررسی وابستگی قبل از حذف نقش)
- `app/modules/setup_wizard/`:
  - `__init__.py`, `routes.py`, `services.py`
  - ویزارد راه‌اندازی اولیه سیستم (`SETUP_REQUIRED`, `SETUP_IN_PROGRESS`, `SETUP_COMPLETED`) شامل اطلاعات شرکت، مدیر اولیه، دپارتمان‌ها، سمت‌ها، نقش‌ها، کاربران اولیه، گروه‌های کالایی/تگ‌های پایه و تنظیمات ضروری با ثبت تراکنش ایمن و لاگ Audit
- `app/templates/users/`: `list.html`, `form.html`, `profile.html`
- `app/templates/roles/`: `index.html`, `form.html`, `user_permissions.html`
- `app/templates/setup_wizard/`: `wizard.html`

## فایل‌های ویرایش‌شده از فازهای قبلی
- `app/__init__.py`: ثبت Blueprintهای `users`، `roles` و `setup_wizard` و افزودن دستور CLI `flask seed-rbac` برای ایجاد مجوزها و نقش‌های پیش‌فرض
- `app/templates/base.html` و `app/static/css/main.css`: فعال‌سازی لینک‌های منوی راست برای کاربران، نقش‌ها و ویزارد راه‌اندازی + استایل‌های فرم‌ها، جداول، تب‌ها و ویزارد

## دستورات دیتابیس و اجرا
پس از استخراج فایل ZIP روی پوشه قبلی `erp_project`:
```bash
flask db migrate -m "Phase 2 users roles permissions and setup wizard"
flask db upgrade
flask seed-rbac
python run.py
```
