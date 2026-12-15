"""화면 표 → 엑셀. 화면에 보이는 목록(조회 조건·탭 그대로, 페이지는 전부)을 그대로 내려받는다."""
import re

from fastapi import APIRouter, Depends, HTTPException
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from pydantic import BaseModel

from ..clock import now_utc, to_kst
from ..deps import get_current_user
from ..excel import BORDER, HEAD_FILL, response
from ..models import User

router = APIRouter(prefix="/export", tags=["export"])


class TableIn(BaseModel):
    title: str
    columns: list[str]
    rows: list[list[str | float | int | None]]
    # 머리글이 여러 줄인 표 (국내재고 > 본사·외주처 …): 줄마다 칸 이름. 같은 이름이 이어지면 합친 칸으로
    head: list[list[str]] | None = None


def _merge_head(ws, rows: list[list[str]], top: int) -> None:
    """여러 줄 머리글을 화면처럼 합친다: 위아래로 같은 이름(품명 등)은 세로로, 같은 묶음 안에서 옆으로 같은 이름(국내재고)은 가로로."""
    h, n = len(rows), len(rows[0])
    used = [[False] * n for _ in range(h)]
    for c in range(n):  # 세로: 아래 줄까지 같은 이름이면 한 칸 (그 칸이 위 묶음에도 같은 이름일 때)
        r = 0
        while r < h:
            e = r
            while e + 1 < h and rows[e + 1][c] == rows[r][c]:
                e += 1
            if e > r:
                ws.merge_cells(start_row=top + r, start_column=c + 1, end_row=top + e, end_column=c + 1)
                for k in range(r, e + 1):
                    used[k][c] = True
            r = e + 1
    for r in range(h):  # 가로: 위 줄(묶음)이 같고 이름도 같은 칸이 이어지면 한 칸
        c = 0
        while c < n:
            e = c
            while (e + 1 < n and not used[r][c] and not used[r][e + 1] and rows[r][e + 1] == rows[r][c] and rows[r][c]
                   and all(rows[k][e + 1] == rows[k][c] for k in range(r))):
                e += 1
            if e > c:
                ws.merge_cells(start_row=top + r, start_column=c + 1, end_row=top + r, end_column=e + 1)
            c = e + 1


@router.post("/table")
def export_table(data: TableIn, _: User = Depends(get_current_user)):
    if len(data.rows) > 100_000 or len(data.columns) > 200:
        raise HTTPException(400, "내려받을 내용이 너무 많습니다.")
    title = re.sub(r'[\/:*?"<>|\[\]]', "_", data.title.strip() or "목록")
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append([title])
    ws["A1"].font = Font(size=14, bold=True)
    ws.append([f"출력일시 {to_kst(now_utc()):%Y-%m-%d %H:%M} · {len(data.rows):,}건"])
    ws.append([])  # 빈 줄 (openpyxl 은 빈 줄을 max_row 에 세지 않음)
    n = len(data.columns)
    multi = [list(r[:n]) + [""] * (n - len(r)) for r in data.head] if data.head and len(data.head) > 1 and len(data.head) <= 5 else None
    top = 4
    for r in multi or [data.columns]:
        ws.append(r)
    head = ws.max_row  # 맨 아래 머리글 줄 (필터·틀 고정 기준)
    for rr in range(top, head + 1):
        for i in range(1, n + 1):
            c = ws.cell(rr, i)
            c.font, c.fill, c.border = Font(bold=True), HEAD_FILL, BORDER
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    if multi:
        _merge_head(ws, multi, top)
    widths = [max(6, min(40, len((multi[-1][i] if multi else c) or "") * 2 + 2)) for i, c in enumerate(data.columns)]
    for row in data.rows:
        ws.append(row[: len(data.columns)])
        r = ws.max_row
        for i, v in enumerate(row[: len(data.columns)], start=1):
            c = ws.cell(r, i)
            c.border = BORDER
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                c.number_format = "#,##0" if float(v).is_integer() else "#,##0.####"
                n = len(f"{v:,}")
            else:
                n = max((sum(2 if ord(ch) > 0x2000 else 1 for ch in line) for line in str(v or "").split("\n")), default=0)
            widths[i - 1] = max(widths[i - 1], min(50, n + 2))
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(head + 1, 1)
    ws.auto_filter.ref = f"A{head}:{get_column_letter(len(data.columns))}{ws.max_row}"
    return response(wb, f"{title}_{to_kst(now_utc()):%Y%m%d}.xlsx")
