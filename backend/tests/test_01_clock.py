"""시간대 규칙: 시각은 clock.py(화면은 time.js)로만 다룬다. 한국 날짜 경계 계산."""
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from common import check  # noqa: E402

BAD_PY = re.compile(r"datetime\.(now|utcnow|today)\(|date\.today\(|time\.strftime\(|func\.now\(|func\.current_")
BAD_JS = re.compile(r"new Date\(|Date\.now\(|Date\.parse\(|toLocale(Date|Time)?String\(")
hits = []
for p in (ROOT / "backend").rglob("*.py"):
    if ".venv" in p.parts or p.name in ("clock.py", "test_01_clock.py"):
        continue
    hits += [f"{p.relative_to(ROOT)}:{i}" for i, s in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if BAD_PY.search(s)]
for p in (ROOT / "frontend" / "src").rglob("*.js*"):
    if p.name == "time.js":
        continue
    for i, s in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        s = re.sub(r"\.toLocaleString\(('ko-KR'|undefined|\))", "", s)  # 숫자 쉼표는 괜찮음
        if BAD_JS.search(s):
            hits.append(f"{p.relative_to(ROOT)}:{i}")
check(not hits, f"시각을 직접 다루는 곳 없음: {hits[:20]}")

from app import clock  # noqa: E402

os.environ["CLOCK_FIXED_UTC"] = "2026-12-14T15:30:00+00:00"
check(clock.today_kst() == date(2026, 12, 15), "한국 00:30 = 새 날")
os.environ["CLOCK_FIXED_UTC"] = "2026-12-31T23:59:00+00:00"
check(clock.today_kst() == date(2027, 1, 1), "한국 1월 1일 08:59 = 새 달")
check(clock.kst_day_start(date(2026, 12, 15)) == datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc), "한국 하루의 시작")
check(clock.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28) and clock.add_months(date(2026, 1, 15), -1) == date(2025, 12, 15), "달 더하기")
try:
    clock.UtcDateTime().process_bind_param(datetime(2026, 1, 1), None)
    check(False, "시간대 없는 시각은 저장 거부")
except ValueError:
    check(True, "시간대 없는 시각은 저장 거부")
print("ALL PASSED")
