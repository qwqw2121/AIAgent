from datetime import date, datetime, timedelta, timezone

TZ_HOURS = 8                              # 北京时间 UTC+8
TZ = timezone(timedelta(hours=TZ_HOURS))
SQL_TZ = f"{TZ_HOURS:+d} hours"           # "+8 hours"

def today() -> date:
    return datetime.now(TZ).date()

def day_bounds_ts(day: str):
    """某天本地时区 [00:00, 24:00) 对应的时间戳区间"""
    d = date.fromisoformat(day)
    start = datetime.combine(d, datetime.min.time(), tzinfo=TZ)
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())