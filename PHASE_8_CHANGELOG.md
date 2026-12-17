# فاز ۸ — ماژول انبار و موجودی (Inventory & Warehouse)

## فایل‌های جدید اضافه‌شده در این فاز
- `app/modules/inventory/`:
  - `__init__.py`, `models.py`, `services.py`, `routes.py`
  - مدل `Warehouse`: تعریف انبارها (`code`, `name`, `warehouse_type`: `main`/`project`/`transit`/`scrap`, `manager_id`, `location`, `description`, `is_active`).
  - مدل `StockItem`: نگهداری موجودی لحظه‌ای هر قلم کاتالوگ در هر انبار (`quantity_on_hand`, `quantity_reserved`, `available_quantity`, `avg_unit_cost`, `bin_location`, `last_movement_at`).
  - مدل `StockMovement`: ثبت حواله‌های ورود (`receipt`)، خروج/مصرف (`issue`)، انتقال بین انبارها (`transfer`) و تعدیل موجودی (`adjustment`) همراه با بهای تمام‌شده میانگین، شماره سریال‌ها، کد مرجع و پیوند اختیاری به پروژه و فاکتور.
  - مدل `StockReservation`: رزرو موجودی از انبار برای پروژه/فاکتور مشخص با قابلیت خروج قطعی (`fulfill` و ثبت خودکار حواله خروج) یا آزادسازی (`release`).
- `app/templates/inventory/index.html`: صفحه یکپارچه مدیریت موجودی، حواله‌ها، رزروها و انبارها با فیلتر و کنترل حداقل موجودی.

## فایل‌های ویرایش‌شده از فازهای قبلی
- `app/__init__.py`: ثبت مدل‌های `inventory` و Blueprint `inventory_bp`، و افزودن مجوزهای فاز ۸ (`inventory.view`, `inventory.manage`, `inventory.movement`, `inventory.reserve`) به `flask seed-rbac`.
- `app/templates/base.html`: فعال‌سازی لینک منوی «انبار و موجودی» در منوی ناوبری.
- `app/modules/projects/routes.py` و `app/templates/projects/overview.html`: نمایش رزروها و حواله‌های انبار مرتبط با پروژه.

## دستورات دیتابیس و اجرا
پس از استخراج فایل ZIP روی پوشه پروژه:
```bash
flask db migrate -m "Phase 8 inventory and warehouse module"
flask db upgrade
flask seed-rbac
python run.py
```
