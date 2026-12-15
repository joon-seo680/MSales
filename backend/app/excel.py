"""엑셀(xlsx) 출력 공통."""
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from urllib.parse import quote

from fastapi import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .clock import now_utc, to_kst

THIN = Side(style="thin", color="BBBBBB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="E2E8F0")
TOTAL_FILL = PatternFill("solid", fgColor="F1F5F9")


def _cell_value(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):  # 엑셀은 시간대를 담지 못하므로 한국 시각으로 바꿔 넣는다
        return to_kst(v).replace(tzinfo=None)
    return v


def sheet(wb: Workbook, title: str, heading: str, info: list[str], columns: list[tuple[str, str, int]],
          rows: list[list], total: list | None = None):
    """columns: (헤더, 형식 'text'|'qty'|'won'|'price'|'date', 너비)."""
    ws = wb.create_sheet(title[:31])
    ws.append([heading])
    ws["A1"].font = Font(size=14, bold=True)
    for line in info:
        ws.append([line])
    ws.append([])
    head_row = len(info) + 3  # 제목 + 안내 + 빈 줄 다음 (빈 줄은 max_row 에 안 잡힘)
    ws.append([c[0] for c in columns])
    for i, (_, _, width) in enumerate(columns, start=1):
        c = ws.cell(head_row, i)
        c.font, c.fill, c.border = Font(bold=True), HEAD_FILL, BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = width
    fmt = {"qty": "#,##0.######", "won": "#,##0", "price": "#,##0.####", "date": "yyyy-mm-dd"}
    for row in rows + ([total] if total else []):
        ws.append([_cell_value(v) for v in row])
        r = ws.max_row
        for i, (_, kind, _) in enumerate(columns, start=1):
            c = ws.cell(r, i)
            c.border = BORDER
            if kind in fmt:
                c.number_format = num_fmt(c.value, fmt[kind])
            if total and row is total:
                c.fill, c.font = TOTAL_FILL, Font(bold=True)
    ws.freeze_panes = ws.cell(head_row + 1, 1)
    return ws


def num_fmt(v, fmt: str) -> str:
    """정수면 '#,##0' — 정수에 '#,##0.####' 을 쓰면 엑셀에 '11.' 처럼 점만 찍힘."""
    try:
        if v is not None and float(v).is_integer() and fmt.startswith("#,##0."):
            return "#,##0"
    except (TypeError, ValueError):
        pass
    return fmt


def response(wb: Workbook, filename: str) -> Response:
    if "Sheet" in wb.sheetnames and len(wb.sheetnames) > 1:
        del wb["Sheet"]
    buf = BytesIO()
    wb.save(buf)
    return Response(
        buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


def stamp() -> str:
    return f"출력일시 {to_kst(now_utc()):%Y-%m-%d %H:%M}"


__all__ = ["Workbook", "sheet", "response", "stamp", "date"]
