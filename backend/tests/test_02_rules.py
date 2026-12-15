"""합치기 규칙(docs/11) 검사: 윈도 경로·글꼴 파일·비밀값이 저장소에 없는지, 값 목록이 main 과 같은지."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from common import check  # noqa: E402

SKIP = {".venv", "node_modules", "dist", "data", "data_private", "sf_migration_Data", "docs", "__pycache__", ".git"}
files = []
stack = [ROOT]
while stack:
    for p in stack.pop().iterdir():
        if p.name in SKIP:
            continue
        stack.append(p) if p.is_dir() else files.append(p)

code = [p for p in files if p.suffix in (".py", ".js", ".jsx", ".css", ".yml", ".ini", ".html", ".mako") or p.name in ("Dockerfile",)]
drive = re.compile(r"(?<![A-Za-z])[A-Z]:[\\/]")
hits = [f"{p.relative_to(ROOT)}:{i}" for p in code for i, s in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if drive.search(s)]
check(not hits, f"드라이브 경로 없음: {hits[:10]}")
bad = [str(p.relative_to(ROOT)) for p in files if p.suffix.lower() in (".ttf", ".ttc", ".otf", ".db", ".sqlite", ".xlsx", ".csv")]
check(not bad, f"글꼴·DB·자료 파일 없음: {bad[:10]}")

ign = (ROOT / ".gitignore").read_text(encoding="utf-8")
check(all(x in ign for x in ("sf_migration_Data/", "data_private/", ".env")), "개인정보·비밀값은 git 에서 제외")

from app import models as m  # noqa: E402

check(list(m.OPP_STAGES) == ["prospecting", "proposal", "quote", "negotiation", "won", "lost"], "영업기회 단계")
check([v[1] for v in m.OPP_STAGES.values()] == [10, 30, 50, 75, 100, 0], "단계별 확률")
check(list(m.QUOTE_STATUS) == ["draft", "sent", "accepted", "rejected"] and list(m.ORDER_STATUS) == ["open", "closed", "cancelled"], "견적·수주 상태")
check(list(m.LEAD_STATUS) == ["new", "working", "qualified", "unqualified", "converted"], "리드 상태")
check(list(m.CASE_STATUS) == ["new", "working", "waiting", "closed"] and list(m.ACTIVITY_KINDS) == ["call", "meeting", "email", "note", "task"], "문의·활동")
check(m.CURRENCIES == ["KRW", "USD", "EUR", "JPY", "CNY"], "통화")

from app import main  # noqa: E402, F401

paths = sorted({p for p in main.app.openapi()["paths"]})
check(all(p.startswith("/api/") for p in paths), "모든 API 는 /api 아래")
print("ALL PASSED")
