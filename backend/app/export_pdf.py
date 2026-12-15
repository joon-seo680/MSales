"""수출 서류 PDF (A4 세로): 견적서·견적송장·상업송장·포장명세서·발주서, 국문/영문 (상업송장은 영문만).

입력은 sales_exportdocs.doc_data() 결과(dict). 긴 품명은 자르지 않고 줄을 바꾼다 (통관 서류라 글자가 빠지면 안 됨).
"""
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from . import config
from .pdf import text_width
from .quote_pdf import GRAY, HEAD_FILL, L, NAVY, P, R, _num, _qty

W, H = A4
TITLES = {
    "quotation": {"en": "Quotation", "ko": "견  적  서"}, "pi": {"en": "Proforma Invoice", "ko": "견 적 송 장"},
    "ci": {"en": "Commercial Invoice"}, "pl": {"en": "Packing List", "ko": "포 장 명 세 서"}, "po": {"en": "Purchase Order", "ko": "발  주  서"},
}
LABELS = {
    "en": {"to": "Messrs.", "date": "Date", "no": "No.", "by": "Issued by", "attn": "Attn.", "tel": "Tel.", "email": "E-mail",
           "pn": "P/N", "desc": "Description", "qty": "Quantity", "price": "Price", "amount": "Amount", "total": "Total Amount", "sub": "Sub-Total",
           "tax": "Tax", "payment": "Payment Term", "price_terms": "Price Term", "delivery": "Delivery", "warranty": "Warranty", "packing": "Packing",
           "sign": "Please sign & return full set by fax or e-mail", "signature": "Signature", "nw": "N/W (kg)", "gw": "G/W (kg)",
           "dim": "Measurement", "boxes": "Boxes", "pl_total": "Total"},
    "ko": {"to": "수신", "date": "일자", "no": "번호", "by": "발행자", "attn": "담당자", "tel": "전화", "email": "이메일",
           "pn": "품번", "desc": "품명 및 규격", "qty": "수량", "price": "단가", "amount": "금액", "total": "합계", "sub": "공급가액", "tax": "부가세",
           "payment": "결제조건", "price_terms": "가격조건", "delivery": "납기", "warranty": "보증", "packing": "포장",
           "sign": "서명 후 팩스 또는 이메일로 전체 회신 바랍니다", "signature": "서명", "nw": "순중량 (kg)", "gw": "총중량 (kg)",
           "dim": "규격", "boxes": "박스 수", "pl_total": "합계"},
}
BOTTOM = H - 50


def wrap(s, width: float, size: float) -> list[str]:
    """폭에 맞춰 줄바꿈 (띄어쓰기에서 먼저, 없으면 글자에서)."""
    out = []
    for para in str(s or "").splitlines() or [""]:
        cur = ""
        for ch in para:
            if cur and text_width(cur + ch, size) > width:
                sp = cur.rfind(" ")
                if sp > len(cur) // 2:
                    out.append(cur[:sp])
                    cur = cur[sp + 1:] + ch
                else:
                    out.append(cur)
                    cur = ch
            else:
                cur += ch
        out.append(cur)
    return out


def _kg(v) -> str:
    return f"{float(v):,.3f}".rstrip("0").rstrip(".") if v is not None else ""


def export_pdf(d: dict) -> bytes:
    lang, kind, cur = d["lang"], d["doc_type"], d["currency"]
    t, pl, en = LABELS[lang], kind == "pl", lang == "en"
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"{TITLES[kind][lang].strip()} {d['no']}")
    p = P(c)
    page = 1

    if pl:
        cols = [L, 60, 130, 305, 352, 400, 448, 518, R]
        heads = ["No.", t["pn"], t["desc"], t["qty"], t["nw"], t["gw"], t["dim"], t["boxes"]]
    else:
        cols = [L, 60, 140, 370, 420, 485, R]
        heads = ["No.", t["pn"], t["desc"], t["qty"], t["price"], t["amount"]]

    p.text(W / 2, 38, TITLES[kind][lang], size=21, align="center", color=NAVY, bold=True)
    p.hline(70, w=1.2, color=NAVY)

    def block(x, y, width, rows):
        for k, v, size, bold in rows:
            if not v:
                continue
            p.text(x, y, k, color=GRAY)
            for ln in wrap(v, width - 62, size):
                p.text(x + 62, y, ln, size=size, bold=bold)
                y += size + 4
            y += 2
        return y

    y1 = block(L, 84, 258, [(t["to"], d["to"], 10, True), ("", d["to_address"], 8, False), (t["attn"], d["attn"], 9, False),
                            (t["tel"], d["to_tel"], 9, False), (t["email"], d["to_email"], 9, False)])
    y2 = block(308, 84, R - 308, [
        (t["no"], d["no"], 10, True), (t["date"], d["date"], 9, False),
        (t["by"], config.COMPANY_NAME_EN if en else config.COMPANY_NAME, 9, True),
        ("", config.COMPANY_ADDRESS_EN.replace("|", "\n") if en else config.COMPANY_ADDRESS, 8, False),
        (t["attn"], d["owner"], 9, False), (t["tel"], config.COMPANY_TEL, 9, False), (t["email"], d["owner_email"], 9, False)])
    p.text(308, y2, t["sign"], size=7.5, color=GRAY)
    y = max(y1, y2 + 14) + 8

    def table_head(top):
        p.fill(L, top, R, top + 18, NAVY)
        for i, h in enumerate(heads):
            p.text((cols[i] + cols[i + 1]) / 2, top + 5, h, size=8, align="center", color=(1, 1, 1))
        return top + 18

    def next_page(head=True):
        nonlocal page
        p.text(W / 2, H - 25, str(page), size=7, align="center", color=GRAY)
        c.showPage()
        page += 1
        return table_head(40.0) if head else 40.0

    if not pl:
        p.text(R, y, f"{t['total']}: {cur} {_num(d['total'], cur)}", size=10, align="right", bold=True, color=NAVY)
        y += 18
    y = table_head(y)
    for i, l in enumerate(d["lines"], 1):
        desc = wrap(l["name"] + (f" / {l['spec']}" if l["spec"] else ""), cols[3] - cols[2] - 6, 8)
        if l["note"]:
            desc += wrap(f"※ {l['note']}", cols[3] - cols[2] - 6, 8)
        pn = wrap(l["code"], cols[2] - cols[1] - 6, 8)
        dim = wrap(l["dimensions"], cols[7] - cols[6] - 6, 7.5) if pl else []
        h = max(len(desc), len(pn), len(dim)) * 11 + 6
        if y + h > BOTTOM:
            y = next_page()
        p.text(cols[0] + 4, y + 4, str(i))
        for n, ln in enumerate(pn):
            p.text(cols[1] + 3, y + 4 + n * 11, ln)
        for n, ln in enumerate(desc):
            p.text(cols[2] + 3, y + 4 + n * 11, ln)
        qty = f"{_qty(l['quantity'])} {l['unit'] or ''}".strip()
        p.text(cols[4] - 3, y + 4, p.fit(qty, cols[4] - cols[3] - 4), align="right")
        if pl:
            p.text(cols[5] - 3, y + 4, _kg(l["net_weight"]), align="right")
            p.text(cols[6] - 3, y + 4, _kg(l["gross_weight"]), align="right")
            for n, ln in enumerate(dim):
                p.text(cols[6] + 3, y + 4 + n * 11, ln, size=7.5)
            p.text(cols[8] - 3, y + 4, str(l["boxes"]) if l["boxes"] is not None else "", align="right")
        else:
            p.text(cols[5] - 3, y + 4, _num(l["price"], cur, price=True), align="right")
            p.text(cols[6] - 3, y + 4, _num(l["amount"], cur), align="right")
        y += h
        p.hline(y)

    if y + 60 > BOTTOM:
        y = next_page()
    if pl:
        p.fill(L, y, R, y + 18, HEAD_FILL)
        p.text(cols[2] + 3, y + 5, t["pl_total"], size=9, bold=True)
        p.text(cols[5] - 3, y + 5, _kg(d["net_total"]), align="right", bold=True)
        p.text(cols[6] - 3, y + 5, _kg(d["gross_total"]), align="right", bold=True)
        p.text(cols[8] - 3, y + 5, str(d["box_total"]) if d["box_total"] is not None else "", align="right", bold=True)
        y += 30
    else:
        y += 6
        rows = [(t["total"], d["total"], True)]
        if d["tax"]:
            rows = [(t["sub"], d["subtotal"], False), (f"{t['tax']} ({d['tax_rate']:g}%)", d["tax"], False), *rows]
        for k, v, b in rows:
            p.text(430, y, k, size=10 if b else 9, align="right", bold=b)
            p.text(R - 3, y, f"{cur} {_num(v, cur)}", size=10 if b else 9, align="right", bold=b, color=NAVY if b else (0, 0, 0))
            y += 15
        y += 10
    for k in ("payment", "price_terms", "delivery", "warranty", "packing"):  # 비어 있는 조건은 찍지 않음
        if not d.get(k):
            continue
        rows = wrap(d[k], R - L - 90, 9)
        if y + len(rows) * 13 > BOTTOM:
            y = next_page(False)
        p.text(L, y, t[k], color=GRAY)
        for ln in rows:
            p.text(L + 90, y, ln, size=9)
            y += 13
        y += 2
    if y + 70 > BOTTOM:
        y = next_page(False)
    y += 50
    p.hline(y, x0=380, w=0.8, color=GRAY)
    p.text((380 + R) / 2, y + 4, t["signature"], align="center", color=GRAY)
    p.text(W / 2, H - 25, str(page), size=7, align="center", color=GRAY)
    c.showPage()
    c.save()
    return buf.getvalue()
