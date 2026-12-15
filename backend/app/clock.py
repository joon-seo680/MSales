"""시각·날짜는 이 파일로만 다룬다 (docs/11 3번, docs/13).

- 시각(timestamp)은 UTC 로 저장한다: now_utc(), 칸 형식 UtcDateTime (PostgreSQL timestamptz).
- 업무 날짜(견적일·마감일·기한 등)는 한국 날짜다: today_kst(), 칸 형식 Date.
- 다른 파일에서 datetime.now()·date.today() 를 직접 부르지 않는다 (tests/test_01_clock.py 가 검사).
"""
import os
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import DateTime
from sqlalchemy.types import TypeDecorator

KST = ZoneInfo("Asia/Seoul")


def now_utc() -> datetime:
    # 시험 전용: CLOCK_FIXED_UTC=2026-12-01T00:59:00+00:00 이면 그 시각으로 고정 (자정·월초 경계 시험)
    fixed = os.getenv("CLOCK_FIXED_UTC")
    if fixed:
        return datetime.fromisoformat(fixed).astimezone(timezone.utc)
    return datetime.now(timezone.utc)


def to_kst(v: datetime) -> datetime:
    """UTC 시각 → 한국 시각. 시간대가 없는 값은 UTC 로 본다."""
    return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).astimezone(KST)


def today_kst() -> date:
    return to_kst(now_utc()).date()


def kst_day_start(d: date) -> datetime:
    """그 한국 날짜가 시작하는 시각(00:00 KST)을 UTC 로. 기간 조회의 경계."""
    return datetime.combine(d, time.min, KST).astimezone(timezone.utc)


def add_months(d: date, n: int) -> date:
    """n 개월 뒤 같은 날 (그 달에 없는 날이면 말일)."""
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    nxt = date(y + (m == 11), (m + 1) % 12 + 1, 1)
    return date(y, m + 1, min(d.day, (nxt - timedelta(days=1)).day))


class UtcDateTime(TypeDecorator):
    """UTC 시각 칸. 읽은 값은 어느 DB 에서나 시간대가 붙은 UTC 이고, 시간대 없는 값은 저장하지 않는다."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("시간대 없는 시각은 저장할 수 없습니다. clock.now_utc() 를 쓰세요.")
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
