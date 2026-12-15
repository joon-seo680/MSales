"""견적서 PDF (A4 세로). 국내 거래처는 한글 '견적서', 해외는 영문 'QUOTATION'.

입력은 sales_docs.quote_out() 결과(dict). 품목이 한 쪽을 넘으면 다음 쪽으로 이어지고 합계·조건은 마지막 쪽에.
"""
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from . import config
from .pdf import FONT, text_out, text_width  # 한글 글꼴 등록 (굴림 → 맑은고딕), 없는 글자는 다른 글꼴로

W, H = A4  # 595 x 842
L, R = 36.0, 559.0
NAVY = (0.12, 0.2, 0.36)
GRAY = (0.45, 0.48, 0.52)
LINE = (0.75, 0.78, 0.82)
HEAD_FILL = (0.92, 0.94, 0.97)

LABELS = {
    "ko": {"title": "견  적  서", "no": "견적번호", "date": "견적일", "valid": "유효기간", "to": "수신", "attn": "참조",
           "subject": "건명", "msg": "아래와 같이 견적합니다.", "from": "공급자", "biz": "사업자번호", "ceo": "대표",
           "addr": "주소", "tel": "전화", "owner": "담당",
           "head": ["No.", "품번", "품명 / 규격", "수량", "단위", "단가", "할인", "금액"],
           "sub": "공급가액", "tax": "부가세", "total": "합계", "delivery": "납기", "payment": "결제조건",
           "note": "비고", "cont": "다음 쪽에 계속", "amount_word": "견적 금액"},
    "en": {"title": "QUOTATION", "no": "Quotation No.", "date": "Date", "valid": "Valid until", "to": "To", "attn": "Attn.",
           "subject": "Subject", "msg": "We are pleased to quote as follows.", "from": "From", "biz": "Business No.",
           "ceo": "CEO", "addr": "Address", "tel": "Tel", "owner": "Contact",
           "head": ["No.", "Part No.", "Description", "Qty", "Unit", "Unit Price", "Disc.", "Amount"],
           "sub": "Sub-Total", "tax": "Tax", "total": "Total", "delivery": "Delivery", "payment": "Payment",
           "note": "Remarks", "cont": "Continued on next page", "amount_word": "Total Amount"},
}

# 품목 표 열 경계
COLS = [L, 60.0, 140.0, 330.0, 378.0, 410.0, 470.0, 500.0, R]
ROW, SIZE = 15.0, 8.0


def _num(v, cur, price=False) -> str:
    v = float(v or 0)
    if price:  # 단가는 소수 4자리까지, 끝 0 은 뺌
        return f"{v:,.4f}".rstrip("0").rstrip(".")
    return f"{v:,.0f}" if cur in ("KRW", "JPY") else f"{v:,.2f}"


def _qty(v) -> str:
    s = f"{float(v):,.6f}".rstrip("0").rstrip(".")
    return s


class P:
    def __init__(self, c):
        self.c = c

    def text(self, x, top, s, size=SIZE, align="left", color=(0, 0, 0), bold=False):
        s = "" if s is None else str(s)
        if not s:
            return
        c = self.c
        c.setFillColorRGB(*color)
        w = text_width(s, size)
        x = x - w if align == "right" else x - w / 2 if align == "center" else x
        c.saveState()
        t = c.beginText(x, H - (top + size * 0.86))
        t.setFont(FONT, size)
        if bold:
            c.setStrokeColorRGB(*color)
            c.setLineWidth(0.25)
            t.setTextRenderMode(2)
        text_out(t, s, size)
        c.drawText(t)
        c.restoreState()

    def fit(self, s, width, size=SIZE) -> str:
        s = "" if s is None else str(s)
        while s and text_width(s, size) > width:
            s = s[:-2] + "…" if len(s) > 2 else ""
        return s

    def hline(self, y, x0=L, x1=R, w=0.5, color=LINE):
        self.c.setStrokeColorRGB(*color)
        self.c.setLineWidth(w)
        self.c.line(x0, H - y, x1, H - y)

    def fill(self, x0, y0, x1, y1, color):
        self.c.setFillColorRGB(*color)
        self.c.rect(x0, H - y1, x1 - x0, y1 - y0, stroke=0, fill=1)


def _header(p: P, q: dict, t: dict, lang: str) -> float:
    p.text(W / 2, 40, t["title"], size=22, align="center", color=NAVY, bold=True)
    p.hline(72, w=1.2, color=NAVY)
    # 왼쪽: 받는 곳
    y = 84
    rows = [(t["no"], q["quote_no"]), (t["date"], str(q["quote_date"])), (t["valid"], str(q["valid_until"] or "-")),
            (t["to"], q["customer_name"]), (t["attn"], q.get("contact_name") or "-")]
    if q.get("title"):
        rows.append((t["subject"], q["title"]))
    for k, v in rows:
        p.text(L, y, k, color=GRAY)
        p.text(L + 70, y, p.fit(v, 200, 9), size=9)
        y += 15
    # 오른쪽: 공급자
    x0 = 320
    name = config.COMPANY_NAME_EN if lang == "en" else config.COMPANY_NAME
    addr = (config.COMPANY_ADDRESS_EN.replace("|", " ") if lang == "en" else config.COMPANY_ADDRESS)
    p.fill(x0 - 8, 80, R, 80 + 15 * 6 + 6, HEAD_FILL)
    yy = 85
    p.text(x0, yy, t["from"], color=GRAY)
    p.text(x0 + 60, yy, name, size=10, bold=True)
    yy += 16
    width = R - x0 - 66
    for k, v in ((t["biz"], config.COMPANY_BIZ_NO), (t["ceo"], config.COMPANY_CEO), (t["addr"], addr),
                 (t["tel"], config.COMPANY_TEL), (t["owner"], q.get("owner_name"))):
        p.text(x0, yy, k, color=GRAY)
        v = v or "-"
        if k == t["addr"] and text_width(v, 8) > width:  # 긴 주소는 두 줄
            cut = len(v)
            while cut > 1 and text_width(v[:cut], 7.5) > width:
                cut -= 1
            sp = v.rfind(" ", 0, cut)
            cut = sp if sp > cut // 2 else cut
            p.text(x0 + 60, yy - 3, v[:cut].strip(), size=7.5)
            p.text(x0 + 60, yy + 6, p.fit(v[cut:].strip(), width, 7.5), size=7.5)
        else:
            p.text(x0 + 60, yy, p.fit(v, width), size=8)
        yy += 15
    y = max(y, yy) + 8
    p.text(L, y, t["msg"], size=9)
    p.text(R, y, f"{t['amount_word']}: {q['currency']} {_num(q['total'], q['currency'])}", size=10, align="right", bold=True, color=NAVY)
    return y + 20


def _table_head(p: P, top: float, t: dict) -> float:
    p.fill(L, top, R, top + 18, NAVY)
    for i, h in enumerate(t["head"]):
        x0, x1 = COLS[i], COLS[i + 1]
        p.text((x0 + x1) / 2, top + 5, h, size=8, align="center", color=(1, 1, 1))
    return top + 18


def quote_pdf(q: dict, lang: str | None = None) -> bytes:
    lang = lang if lang in LABELS else ("en" if q.get("is_foreign") else "ko")
    t = LABELS[lang]
    cur = q["currency"]
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(q["quote_no"])
    p = P(c)

    lines = q["lines"]
    page = 1

    def new_page():
        nonlocal page
        p.text(R, H - 40, t["cont"], size=8, align="right", color=GRAY)
        p.text(W / 2, H - 25, f"{page}", size=7, align="center", color=GRAY)
        c.showPage()
        page += 1
        return _table_head(p, 50.0, t)

    y = _table_head(p, _header(p, q, t, lang), t)
    for i, l in enumerate(lines):
        h = ROW * (2 if l.get("note") else 1)
        if y + h > H - 50:
            y = new_page()
        m = l["material"]
        desc = m["name"] + (f" / {m['spec']}" if m.get("spec") else "")
        p.text(COLS[0] + 4, y + 4, str(i + 1))
        p.text(COLS[1] + 3, y + 4, p.fit(m.get("code") or "-", COLS[2] - COLS[1] - 6))
        p.text(COLS[2] + 3, y + 4, p.fit(desc, COLS[3] - COLS[2] - 6))
        p.text(COLS[4] - 3, y + 4, _qty(l["quantity"]), align="right")
        p.text((COLS[4] + COLS[5]) / 2, y + 4, m.get("unit"), align="center")
        p.text(COLS[6] - 3, y + 4, _num(l["unit_price"], cur, price=True), align="right")
        p.text(COLS[7] - 3, y + 4, f"{l['discount_pct']:g}%" if l["discount_pct"] else "", align="right")
        p.text(COLS[8] - 3, y + 4, _num(l["amount"], cur), align="right")
        if l.get("note"):
            p.text(COLS[2] + 3, y + ROW + 2, p.fit(f"※ {l['note']}", COLS[8] - COLS[2] - 6, 7), size=7, color=GRAY)
        p.hline(y + h)
        y += h
    if y + 170 > H - 30:  # 합계·조건이 들어갈 자리가 없으면 다음 쪽
        y = new_page()

    # 합계
    y += 6
    for k, v, b in ((t["sub"], q["subtotal"], False), (f"{t['tax']} ({q['tax_rate']:g}%)", q["tax"], False),
                    (t["total"], q["total"], True)):
        p.text(430, y, k, size=9 if not b else 10, align="right", bold=b)
        p.text(R - 3, y, f"{cur} {_num(v, cur)}", size=9 if not b else 10, align="right", bold=b, color=NAVY if b else (0, 0, 0))
        y += 15
    p.hline(y + 2, x0=330, w=1.0, color=NAVY)
    y += 14
    # 조건·비고
    for k, v in ((t["delivery"], q.get("delivery_terms")), (t["payment"], q.get("payment_terms"))):
        if v:
            p.text(L, y, k, color=GRAY)
            p.text(L + 70, y, p.fit(v, R - L - 70, 9), size=9)
            y += 15
    if q.get("note"):
        p.text(L, y, t["note"], color=GRAY)
        for part in str(q["note"]).splitlines()[:8]:
            p.text(L + 70, y, p.fit(part, R - L - 70, 8.5), size=8.5)
            y += 13
    if page > 1:
        p.text(W / 2, H - 25, f"{page}", size=7, align="center", color=GRAY)
    c.showPage()
    c.save()
    return buf.getvalue()
