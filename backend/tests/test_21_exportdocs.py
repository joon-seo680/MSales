"""수출 서류 5종 PDF(국문·영문, 터키어·한자·이모지·긴 이름), 포장 정보, 발행 기록, 원가·마진."""
from io import BytesIO

from pypdf import PdfReader

from common import call, check, customer, login, material, today_kst, uniq, user

login()
_, st = user("서류영업")
_, acct = user("회계", "accounting")
today = today_kst().isoformat()
m1 = material("Motor Controller ÇĞİŞ 电机控制器 " + "long name " * 14, mtype="FG")
m2 = material(mtype="FG")
c = customer(uniq("İSTANBUL ÇELİK SANAYİ ") + " ŞTİ/A:*", is_foreign=True, currency="USD", country="TR", address="Kadıköy\nİstanbul 🚀")
line = {"material_id": m1["id"], "quantity": 10, "unit_price": 100, "discount_pct": 5, "cost_price": 60}
body = {"customer_id": c["id"], "quote_date": today, "currency": "USD", "delivery_terms": "4 weeks", "payment_terms": "T/T 30%",
        "lines": [line, {"material_id": m2["id"], "quantity": 2, "unit_price": 50}]}
q = call("POST", "/sales/quotes", body, token=st)
check(q["margin"] is None and q["cost_total"] is None, "원가를 모르는 줄이 있으면 마진은 비움 (0 으로 치지 않음)")
q = call("PUT", f"/sales/quotes/{q['id']}", {**body, "lines": [line, {**body["lines"][1], "cost_price": 40}]}, token=st)
check(q["subtotal"] == 1050 and q["cost_total"] == 680 and q["margin"] == 370 and q["margin_pct"] == 35.2, f"마진 {q['margin']} {q['margin_pct']}")
check(call("GET", f"/sales/cost?material_id={m1['id']}&currency=USD", token=st)["cost_price"] == 60, "최근 원가 제안")
check(call("GET", f"/sales/cost?material_id={m1['id']}&currency=KRW", token=st) is None, "다른 통화 원가는 제안하지 않음")

u = f"/sales/quotes/{q['id']}/documents"
l1, l2 = [x["id"] for x in q["lines"]]
call("PUT", u, {"packing": [{"quote_line_id": l1, "net_weight": 5, "gross_weight": 4}]}, token=st, expect=400)
call("PUT", u, {"packing": [{"quote_line_id": 999999}]}, token=st, expect=400)
d = call("PUT", u, {"price_terms": "FOB Busan", "warranty_terms": " ", "packing": [
    {"quote_line_id": l1, "net_weight": 10.5, "gross_weight": 12, "dimensions": "60x40x35 cm", "boxes": 3},
    {"quote_line_id": l2, "net_weight": 1, "gross_weight": 1.5, "boxes": 1}]}, token=st)
check(d["price_terms"] == "FOB Busan" and d["warranty_terms"] is None and d["packing"][0]["boxes"] == 3, "조건·포장 저장")


def text(kind, lang):
    b = call("GET", f"{u}/{kind}?lang={lang}", token=st, raw=True)
    check(b[:4] == b"%PDF", f"{kind} {lang} PDF")
    return "\n".join(p.extract_text() for p in PdfReader(BytesIO(b)).pages)


for kind, en in (("quotation", "Quotation"), ("pi", "Proforma Invoice"), ("ci", "Commercial Invoice"), ("pl", "Packing List"), ("po", "Purchase Order")):
    s = text(kind, "en")
    check(en in s and q["quote_no"] in s and "FOB Busan" in s and "Warranty" not in s, f"{en}: 번호·가격조건, 빈 조건은 안 찍음")
    check(("11.5" in s and "13.5" in s) if kind == "pl" else "1,050.00" in s, f"{en}: 합계")
    check("İSTANBUL ÇELİK" in s, "터키어 글자")
    if kind != "ci":
        text(kind, "ko")
call("GET", f"{u}/ci?lang=ko", token=st, expect=400)
call("GET", f"{u}/xx?lang=en", token=st, expect=400)
call("GET", u, token=acct, expect=403)
d = call("POST", f"{u}/issue", {"doc_type": "ci", "lang": "en", "recipient": "Ali"}, token=st)
fn = d["issues"][0]["file_name"]
check(fn.startswith("MOVON_CommercialInvoice_QT-") and not set(fn) & set('\\/:*?"<>|'), f"파일 이름 {fn}")

# 제품이 바뀐 줄의 포장 정보는 지워지고, 그대로인 줄은 남음
call("PUT", f"/sales/quotes/{q['id']}", {**body, "lines": [{**line, "material_id": m2["id"]}, body["lines"][1]]}, token=st)
p = call("GET", u, token=st)["packing"]
check(p[0]["boxes"] is None and p[1]["boxes"] == 1, "제품이 바뀌면 포장 정보 비움")
# 줄이 많으면 여러 쪽
big = call("POST", "/sales/quotes", {**body, "lines": [line] * 40}, token=st)
n = len(PdfReader(BytesIO(call("GET", f"/sales/quotes/{big['id']}/documents/pi", token=st, raw=True))).pages)
check(n >= 2, f"긴 서류는 여러 쪽 ({n})")
call("DELETE", f"/sales/quotes/{q['id']}", token=st)  # 조건·포장·발행 기록도 함께
print("ALL PASSED")
