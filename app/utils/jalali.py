from datetime import datetime, timezone, timedelta, date
import jdatetime


def utc_now():
    return datetime.now(timezone.utc)


def to_jalali_str(dt, fmt="%Y/%m/%d - %H:%M"):
    if not dt:
        return "—"
    if isinstance(dt, date) and not isinstance(dt, datetime):
        jdt = jdatetime.date.fromgregorian(date=dt)
        return jdt.strftime("%Y/%m/%d")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    iran_dt = dt.astimezone(timezone.utc) + timedelta(hours=3, minutes=30)
    jdt = jdatetime.datetime.fromgregorian(datetime=iran_dt)
    return jdt.strftime(fmt)


def jalali_to_gregorian_date(jalali_str: str):
    """Parses YYYY/MM/DD or YYYY-MM-DD Jalali string into a Python date object."""
    if not jalali_str:
        return None
    cleaned = jalali_str.strip().replace("-", "/")
    parts = cleaned.split("/")
    if len(parts) != 3:
        return None
    try:
        jy, jm, jd = int(parts[0]), int(parts[1]), int(parts[2])
        return jdatetime.date(jy, jm, jd).togregorian()
    except Exception:
        return None


def calculate_age(birth_date: date):
    if not birth_date:
        return None
    today = utc_now().date()
    years = today.year - birth_date.year - (
        (today.month, today.day) < (birth_date.month, birth_date.day)
    )
    return max(0, years)
