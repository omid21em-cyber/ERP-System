# فاز ۵ — ماژول مدیریت وظایف و پیگیری‌ها (Tasks & Follow-ups)

## فایل‌های جدید اضافه‌شده در این فاز
- `app/modules/tasks/`:
  - `__init__.py`, `models.py`, `services.py`, `routes.py`
  - مدل `Task` شامل عنوان، شرح، نوع وظیفه (`call`, `visit`, `follow_up`, `approval`, `general`)، اولویت (`low`, `medium`, `high`, `urgent`)، وضعیت (`todo`, `in_progress`, `done`, `cancelled`)، سررسید (`due_at`)، زمان تکمیل (`completed_at`)، یادداشت نتیجه/تکمیل (`completion_note`)، مسئول انجام (`assignee_id`)، ایجادکننده (`creator_id`)، و پیوند اختیاری به پروژه (`project_id`) و مرحله پروژه (`project_stage`)
  - مدل `TaskHistory` برای ثبت تاریخچه ایجاد، تغییر وضعیت، ارجاع/تغییر مسئول، تکمیل و لغو وظیفه
  - سرویس‌های تشخیص وظایف معوق (`is_overdue`)، هشدار سررسید نزدیک (`is_due_soon`)، ارجاع/تغییر مسئول با ثبت تاریخچه (`reassign_task`)، تغییر وضعیت با اعتبارسنجی (`update_task_status`) و فیلتر چندگانه (`filter_tasks`)
- `app/templates/tasks/`:
  - `list.html`: فهرست وظایف با فیلتر بر اساس وضعیت، اولویت، مسئول، پروژه و حالت‌های سریع «معوق / سررسید نزدیک / وظایف من»
  - `detail.html`: صفحه جزئیات و گردش کار وظیفه شامل تغییر وضعیت، ثبت یادداشت تکمیل، فرم ارجاع به مسئول دیگر و جدول تاریخچه کامل تغییرات

## فایل‌های ویرایش‌شده از فازهای قبلی
- `app/__init__.py`: ثبت مدل‌های `tasks` و Blueprint `tasks_bp`، و افزودن مجوزهای فاز ۵ (`tasks.view`, `tasks.create`, `tasks.edit`, `tasks.assign`) به `flask seed-rbac`
- `app/modules/projects/routes.py` و `app/templates/projects/overview.html`: افزودن بخش ایجاد سریع وظیفه و نمایش وظایف مرتبط با هر پروژه در صفحه `Overview`
- `app/templates/base.html`: فعال‌سازی لینک منوی «مدیریت وظایف» در بخش ماژول‌های عملیاتی

## دستورات دیتابیس و اجرا
پس از استخراج فایل ZIP روی پوشه قبلی `erp_project`:
```bash
flask db migrate -m "Phase 5 tasks and followups module"
flask db upgrade
flask seed-rbac
python run.py
```
