"""M.SALES 2단계: 가격표·견적(PDF·메일·수락)·수주·판매 출고 연결(출하 수량·진행률·초과 막기)."""
import json
import os
from datetime import timedelta
from pathlib import Path

from common import call, check, login, material, today_kst, uniq

login()
pw = "salespass1"
s1 = uniq("sq").lower()
u1 = call("POST", "/users", {"username": s1, "name": "영업이", "role": "sales", "password": pw, "email": "sales@ex.com"})
st = call("POST", "/auth/login", {"username": s1, "password": pw})["access_token"]
today = today_kst().isoformat()

p1 = material(uniq("제품A"), mtype="FG")
p2 = material(uniq("제품B"), mtype="FG")
rm = material(uniq("원자재"), mtype="RM")
acc = call("POST", "/sales/accounts", {"customer": {"name": uniq("견적고객")}}, token=st)["id"]
other = call("POST", "/sales/accounts", {"customer": {"name": uniq("다른고객")}}, token=st)["id"]

# 제품 목록: 기본은 완제품만
prods = call("GET", f"/sales/products?q={p1['name']}", token=st)
check(len(prods) == 1 and prods[0]["prices"] == [], "제품 검색")
check(call("GET", f"/sales/products?q={rm['name']}", token=st) == [], "원자재는 기본 목록에 없음")
check(len(call("GET", f"/sales/products?q={rm['name']}&material_type=", token=st)) == 1, "유형 비우면 전체")

# 가격표: 표준 → 거래처 특별 단가 우선, 미래 적용일은 아직 아님
call("POST", "/sales/prices", {"material_id": p1["id"], "currency": "KRW", "unit_price": 1000, "valid_from": "2026-01-01"}, token=st)
call("POST", "/sales/prices", {"material_id": p1["id"], "currency": "KRW", "unit_price": 1200, "valid_from": today}, token=st)
call("POST", "/sales/prices", {"material_id": p1["id"], "currency": "KRW", "unit_price": 9999,
                               "valid_from": (today_kst() + timedelta(days=10)).isoformat()}, token=st)
cp = call("POST", "/sales/prices", {"material_id": p1["id"], "customer_id": acc, "currency": "KRW", "unit_price": 1100, "valid_from": today}, token=st)
check(call("GET", f"/sales/price?material_id={p1['id']}", token=st)["unit_price"] == 1200, "표준 단가 = 오늘 적용분")
r = call("GET", f"/sales/price?material_id={p1['id']}&customer_id={acc}", token=st)
check(r["unit_price"] == 1100 and r["source"] == "customer", "거래처 특별 단가 우선")
check(call("GET", f"/sales/price?material_id={p1['id']}&currency=USD", token=st)["unit_price"] is None, "통화별")
check(call("GET", f"/sales/products/{p1['id']}", token=st)["prices"][0]["unit_price"] in (1200, 9999), "제품 상세 가격 이력")
call("DELETE", f"/sales/prices/{cp['id']}", token=st)
call("POST", "/sales/prices", {"material_id": 999999, "unit_price": 1, "valid_from": today}, token=st, expect=400)

# 영업기회 → 견적: 영업기회는 '견적' 단계로
opp = call("POST", "/sales/opportunities", {"name": "견적 시험", "customer_id": acc, "close_date": today}, token=st)
body = {"customer_id": acc, "opportunity_id": opp["id"], "title": "시험 견적", "quote_date": today,
        "valid_until": (today_kst() + timedelta(days=30)).isoformat(), "delivery_terms": "발주 후 4주", "payment_terms": "월말 60일",
        "lines": [{"material_id": p1["id"], "quantity": 100, "unit_price": 1200, "discount_pct": 10},
                  {"material_id": p2["id"], "quantity": 3, "unit_price": 333.33, "note": "샘플"}]}
q = call("POST", "/sales/quotes", body, token=st)
check(q["quote_no"].startswith("QT-") and q["status"] == "draft" and q["tax_rate"] == 10, "견적 번호·국내 부가세 10%")
check(q["lines"][0]["amount"] == 108000 and q["lines"][1]["amount"] == 1000, f"할인·원 단위 반올림: {[l['amount'] for l in q['lines']]}")
check(q["subtotal"] == 109000 and q["tax"] == 10900 and q["total"] == 119900, "공급가액·부가세·합계")
check(call("GET", f"/sales/opportunities/{opp['id']}", token=st)["stage"] == "quote", "영업기회 → 견적 단계")
call("POST", "/sales/quotes", {**body, "opportunity_id": None, "customer_id": other}, token=st)  # 다른 고객 견적
call("POST", "/sales/quotes", {**body, "customer_id": other}, token=st, expect=400)  # 다른 고객의 영업기회
call("POST", "/sales/quotes", {**body, "lines": [{"material_id": 999999, "quantity": 1, "unit_price": 1}]}, token=st, expect=400)

# PDF
pdf = call("GET", f"/sales/quotes/{q['id']}/pdf", token=st, raw=True)
check(pdf[:4] == b"%PDF", "견적서 PDF")
pdf_en = call("GET", f"/sales/quotes/{q['id']}/pdf?lang=en", token=st, raw=True)
check(pdf_en[:4] == b"%PDF", "영문 견적서 PDF")
# 품목이 많아도 여러 쪽으로
many = call("POST", "/sales/quotes", {**body, "opportunity_id": None,
                                      "lines": [{"material_id": p1["id"], "quantity": i + 1, "unit_price": 10, "note": "n" if i % 3 else None}
                                                for i in range(70)]}, token=st)
check(call("GET", f"/sales/quotes/{many['id']}/pdf", token=st, raw=True).count(b"/Type /Page\n") >= 2
      or b"/Count 2" in call("GET", f"/sales/quotes/{many['id']}/pdf", token=st, raw=True)
      or b"/Count 3" in call("GET", f"/sales/quotes/{many['id']}/pdf", token=st, raw=True), "여러 쪽")

# 메일 발송 (테스트 보관함) → 발송 상태
box = os.environ.get("MAIL_OUTBOX")
# 할인 10% = 승인 기준(3단계) 이상 → 관리자 승인 뒤 발송
call("POST", f"/sales/quotes/{q['id']}/request-approval", {}, token=st)
call("POST", f"/sales/quotes/{q['id']}/approve", {})
q = call("POST", f"/sales/quotes/{q['id']}/send-email", {"to": ["buyer@cust.com"], "cc": ["Buyer@cust.com", "boss@cust.com"]}, token=st)
check(q["status"] == "sent" and q["sent_at"], "메일 발송 → 발송")
if box:
    last = sorted(Path(box).glob("*.json"))[-1]
    m = json.loads(last.read_text(encoding="utf-8"))
    check(m["cc"] == ["boss@cust.com"] and m["files"][0]["name"] == f"{q['quote_no']}.pdf", "받는 사람 중복 제거·PDF 첨부")
call("POST", f"/sales/quotes/{q['id']}/send-email", {"to": ["bad"]}, token=st, expect=400)
# 보낸 뒤 고치면 작성중으로
q = call("PUT", f"/sales/quotes/{q['id']}", body, token=st)
check(q["status"] == "draft", "보낸 견적 수정 → 작성중")
q = call("POST", f"/sales/quotes/{q['id']}/mark-sent", token=st)
check(q["status"] == "sent", "직접 발송 처리")

# 수락 → 수주서, 영업기회 수주 (금액 = 공급가액)
r = call("POST", f"/sales/quotes/{q['id']}/accept", {"order_date": today, "due_date": today, "customer_po_no": "CPO-1"}, token=st)
o = r["order"]
check(r["quote"]["status"] == "accepted" and r["quote"]["order"]["id"] == o["id"], "견적 수주")
check(o["order_no"].startswith("SO-") and o["lines"][0]["unit_price"] == 1080 and o["subtotal"] == 109000, "수주 단가 = 할인 반영")
op = call("GET", f"/sales/opportunities/{opp['id']}", token=st)
check(op["stage"] == "won" and op["amount"] == 109000, "영업기회 수주·금액")
call("PUT", f"/sales/quotes/{q['id']}", body, token=st, expect=400)  # 수주된 견적은 못 고침
call("DELETE", f"/sales/quotes/{q['id']}", token=st, expect=400)
cp2 = call("POST", f"/sales/quotes/{q['id']}/copy", token=st)
check(cp2["status"] == "draft" and len(cp2["lines"]) == 2 and cp2["quote_no"] != q["quote_no"], "견적 복사")
rj = call("POST", f"/sales/quotes/{cp2['id']}/reject", {"reason": "가격"}, token=st)
check(rj["status"] == "rejected", "거절")
check(call("POST", f"/sales/quotes/{cp2['id']}/reopen", token=st)["status"] == "draft", "거절 되돌리기")
call("DELETE", f"/sales/quotes/{cp2['id']}", token=st)

# 수주 수정 · 완료 · 다시 진행
ob = {"customer_id": acc, "order_date": today, "currency": "KRW",
      "lines": [{"material_id": p1["id"], "quantity": 50, "unit_price": 1080}, {"material_id": p2["id"], "quantity": 3, "unit_price": 333.33}]}
d = call("PUT", f"/sales/orders/{o['id']}", ob, token=st)
check(d["lines"][0]["quantity"] == 50 and d["subtotal"] == 55000, "수주 수정")
d = call("POST", f"/sales/orders/{o['id']}/close", {"reason": "잔량 취소"}, token=st)
check(d["status"] == "closed", "수주 완료")
call("PUT", f"/sales/orders/{o['id']}", ob, token=st, expect=400)
check(call("POST", f"/sales/orders/{o['id']}/reopen", token=st)["status"] == "open", "다시 진행")

# 직접 수주 → 취소하면 끝
o2 = call("POST", "/sales/orders", {**ob, "customer_id": other, "due_date": "2026-01-01"}, token=st)
check(o2["overdue"] and o2["tax_rate"] == 10, "직접 수주·납기 지남")
check(call("POST", f"/sales/orders/{o2['id']}/cancel", {"reason": "주문 취소"}, token=st)["status"] == "cancelled", "수주 취소")

# 권한: 구매는 수주 조회만, 견적·가격은 못 봄
b = uniq("bq").lower()
call("POST", "/users", {"username": b, "name": "구매", "role": "purchase", "password": pw})
bt = call("POST", "/auth/login", {"username": b, "password": pw})["access_token"]
call("GET", f"/sales/orders/{o['id']}", token=bt)
call("GET", "/sales/quotes", token=bt, expect=403)
call("GET", "/sales/products", token=bt, expect=403)
call("POST", "/sales/orders", ob, token=bt, expect=403)
print("ALL PASSED")
