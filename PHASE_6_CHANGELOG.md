# فاز ۶ — ماژول بازدید و کارشناسی محل (Site Survey)

## فایل‌های جدید اضافه‌شده در این فاز
- `app/modules/site_survey/`:
  - `__init__.py`, `models.py`, `services.py`, `routes.py`
  - مدل `SiteSurvey`: پیوند به پروژه (`project_id`)، وظیفه مرتبط اختیاری (`task_id`)، کارشناس بازدید (`surveyor_id`)، تاریخ بازدید (`survey_date`)، وضعیت (`draft`, `submitted`, `approved`, `rejected`)، وضعیت محل و دسترسی (`site_condition`)، برآورد ظرفیت/بار فنی (`estimated_capacity`)، شرح فنی و اندازه‌گیری‌ها (`technical_notes`)، جمع‌بندی و ملاحظات (`summary_findings`)، و اطلاعات بررسی/تایید (`review_note`, `reviewed_by_id`, `reviewed_at`)
  - مدل `SiteSurveyItem`: ثبت تجهیزات و اقلام مورد نیاز / پیشنهادی بازدید (با امکان انتخاب از کاتالوگ کالا/خدمات یا ثبت عنوان آزاد، مقدار، واحد و توضیح)
  - مدل `SiteSurveyAttachment`: آپلود ایمن تصاویر و فایل‌های پیوست بازدید در `storage/site_surveys/` و دانلود کنترل‌شده با بررسی مجوز
  - سرویس‌های ثبت، افزودن/حذف اقلام، آپلود پیوست، ارسال برای بررسی، تایید/رد کارشناسی و فیلتر گزارش‌های بازدید به همراه ثبت کامل در `AuditLog`
- `app/templates/site_survey/`:
  - `list.html`: فهرست گزارش‌های بازدید با فیلتر بر اساس وضعیت، کارشناس، پروژه و جستجو
  - `form.html`: فرم ایجاد گزارش جدید بازدید و کارشناسی محل
  - `detail.html`: صفحه جزئیات گزارش بازدید شامل مشخصات فنی، جدول تجهیزات/اقلام مورد نیاز، گالری/فهرست فایل‌های پیوست و فرم تایید یا رد گزارش

## فایل‌های ویرایش‌شده از فازهای قبلی
- `app/__init__.py`: ثبت مدل‌های `site_survey` و Blueprint `site_survey_bp`، و افزودن مجوزهای فاز ۶ (`site_survey.view`, `site_survey.create`, `site_survey.edit`, `site_survey.approve`) به `flask seed-rbac`
- `app/modules/projects/routes.py` و `app/templates/projects/overview.html`: نمایش لیست گزارش‌های بازدید ثبت‌شده برای پروژه و دکمه ثبت بازدید جدید برای همان پروژه
- `app/templates/base.html`: فعال‌سازی لینک منوی «بازدید و کارشناسی» در بخش ماژول‌های عملیاتی

## دستورات دیتابیس و اجرا
پس از استخراج فایل ZIP روی پوشه پروژه:
```bash
flask db migrate -m "Phase 6 site survey module"
flask db upgrade
flask seed-rbac
python run.py
```
