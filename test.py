from datetime import datetime, timezone
from unittest.mock import patch
import pipeline.utils as u

def test_today_is_beijing():
    fake = datetime(2026, 10, 7, 23, 30, tzinfo=timezone.utc)   # 北京 10-08 07:30
    with patch.object(u, "datetime") as dt:
        dt.now.side_effect = lambda tz=None: fake.astimezone(tz)
        assert u.today().isoformat() == "2026-10-08"

def test_day_bounds():
    s, e = u.day_bounds_ts("2026-10-08")
    assert s == int(datetime(2026, 10, 7, 16, tzinfo=timezone.utc).timestamp())
    assert e - s == 86400