# فاز ۷ — ماژول پیش‌فاکتور و فاکتور (Quoting & Invoicing)

## فایل‌های جدید اضافه‌شده در این فاز
- `app/modules/quoting_invoicing/`:
  - `__init__.py`, `models.py`, `services.py`, `routes.py`
  - مدل `Quote`: پیوند به پروژه (`project_id`)، گزارش بازدید اختیاری (`survey_id`)، شماره یکتا (`quote_number`)، وضعیت گردش کار (`draft`, `pending_approval`, `approved`, `rejected`, `converted`, `cancelled`)، تاریخ اعتبار (`valid_until`)، تخفیف کل (`discount_type`: `amount`/`percent`، `discount_value`)، نرخ مالیات (`tax_rate`)، مبالغ محاسبه‌شده (`subtotal_amount`, `discount_amount`, `taxable_amount`, `tax_amount`, `total_amount`) و اطلاعات ارسال/تایید/رد.
  - مدل `QuoteItem`: ردیف اقلام پیش‌فاکتور با امکان انتخاب از کاتالوگ (`catalog_item_id`)، وارد کردن مستقیم از اقلام بازدید (`survey_item_id`) یا ثبت آزاد، همراه با تعداد، واحد، قیمت واحد، تخفیف ردیف و جمع ردیف (`line_total`).
  - مدل `Invoice`: پیوند به پروژه (`project_id`) و پیش‌فاکتور مرجع (`quote_id`)، شماره یکتا (`invoice_number`)، وضعیت (`draft`, `issued`, `partially_paid`, `paid`, `cancelled`)، مبالغ مالی، مبلغ پرداخت‌شده (`paid_amount`) و مانده بدهی (`balance_due`).
  - مدل `InvoiceItem`: ردیف اقلام فاکتور منتقل‌شده از پیش‌فاکتور.
  - مدل `InvoicePayment`: ثبت پرداخت‌های مشتری (`amount`, `payment_method`: `bank_transfer`, `cash`, `pos`, `cheque`, `online`، `reference_code`، `payment_date`، `notes`، `is_voided`) به همراه بازمحاسبه خودکار وضعیت و مانده فاکتور.
- `app/templates/quoting_invoicing/`:
  - `list.html`, `quote_form.html`, `quote_detail.html`, `invoice_detail.html`

## فایل‌های ویرایش‌شده از فازهای قبلی
- `app/__init__.py`: ثبت مدل‌های `quoting_invoicing` و Blueprint `quoting_bp`، و افزودن مجوزهای فاز ۷ (`quoting.view`, `quoting.create`, `quoting.edit`, `quoting.approve`, `invoices.view`, `invoices.issue`, `payments.record`) به `flask seed-rbac`.
- `app/templates/base.html`: فعال‌سازی لینک منوی «پیش‌فاکتور و فاکتور» در منوی ناوبری.
- `app/modules/projects/routes.py` و `app/templates/projects/overview.html`: نمایش لیست پیش‌فاکتورها و فاکتورهای مرتبط با پروژه و دکمه ایجاد پیش‌فاکتور جدید برای همان پروژه.

## دستورات دیتابیس و اجرا
```bash
flask db migrate -m "Phase 7 quoting and invoicing module"
flask db upgrade
flask seed-rbac
python run.py
```
