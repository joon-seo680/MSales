"""영업·경영지원 흐름(docs/12): PI → 생산지시 → 공장 출하 → 선적 → 입금 → 자동 종결, 회차 금액·기한, 되돌리기, 부서별 권한."""
from datetime import timedelta

from common import call, check, customer, login, material, today_kst, uniq, user

login()
uid, sales = user("흐름영업")
_, sales2 = user("다른영업")
_, acct = user("회계담당", "accounting")
_, prod = user("생산담당", "production")
_, buy = user("구매담당", "purchase")
today = today_kst()
day = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
m = material(mtype="FG")
m2 = material(mtype="FG")
cust = customer(uniq("FLOW INC"), is_foreign=True, currency="USD", country="US")

# 결제조건: 합계 100%, 기준일 검사
T = {"name": uniq("30/70"), "lines": [{"label": "선금", "pct": 30, "basis": "pi", "days": 7}, {"label": "잔금", "pct": 70, "basis": "shipped", "days": 30}]}
call("POST", "/sales/payment-terms", {**T, "lines": T["lines"][:1]}, token=sales, expect=400)
call("POST", "/sales/payment-terms", {**T, "lines": [{**T["lines"][0], "pct": 100, "basis": "x"}]}, token=sales, expect=400)
call("POST", "/sales/payment-terms", T, token=acct, expect=403)
term = call("POST", "/sales/payment-terms", T, token=sales)
call("POST", "/sales/payment-terms", T, token=sales, expect=409)

# 견적 → 발송 → 수주 (견적에서 이어지는 흐름)
q = call("POST", "/sales/quotes", {"customer_id": cust["id"], "quote_date": day(0), "currency": "USD",
                                   "lines": [{"material_id": m["id"], "quantity": 3, "unit_price": 33.335}]}, token=sales)
call("POST", f"/sales/quotes/{q['id']}/mark-sent", token=sales)
o = call("POST", f"/sales/quotes/{q['id']}/accept", {"order_date": day(0)}, token=sales)["order"]
oid = o["id"]
d = call("GET", f"/sales/deals/{oid}", token=sales)
check(d["stage"] == "new" and d["total"] == 100.01 and d["can"] == {"pi": True, "ship": False, "paid": False, "production": False}, "PI 발행 전")

# PI
call("POST", f"/sales/deals/{oid}/ship", {"shipped_date": day(0)}, token=acct, expect=400)  # PI 먼저
call("POST", f"/sales/deals/{oid}/pi", {"pi_date": day(1), "payment_term_id": term["id"]}, token=sales, expect=400)  # 앞날
call("POST", f"/sales/deals/{oid}/pi", {"pi_date": day(0), "payment_term_id": term["id"]}, token=prod, expect=403)
d = call("POST", f"/sales/deals/{oid}/pi", {"pi_date": day(0), "payment_term_id": term["id"]}, token=sales)
i1, i2 = d["installments"]
check(d["stage"] == "pi" and d["pi_no"].startswith(f"PI-{today:%Y%m}-"), f"PI 번호 {d['pi_no']}")
check((i1["amount"], i2["amount"]) == (30.0, 70.01) and i1["due_date"] == day(7) and i2["due_date"] is None, "회차 금액(끝전은 마지막)·기한")
call("POST", f"/sales/deals/{oid}/pi", {"pi_date": day(0), "payment_term_id": term["id"]}, token=sales, expect=400)

# 생산지시: 사양서·완료 예정일이 있어야 발주 완료
call("POST", "/sales/production-orders", {"material_id": m2["id"], "quantity": 1, "planned_start": day(0), "sales_order_id": oid}, token=prod, expect=400)
call("POST", "/sales/production-orders", {"material_id": m["id"], "quantity": 3, "planned_start": day(0)}, token=sales, expect=403)
p0 = call("POST", "/sales/production-orders", {"material_id": m["id"], "quantity": 1, "planned_start": day(0), "sales_order_id": oid}, token=prod)
check(call("GET", f"/sales/deals/{oid}", token=buy)["stage"] == "pi", "사양서 없는 지시만 있으면 아직 PI 발행")
call("POST", f"/sales/production-orders/{p0['id']}/link", {"sales_order_id": None}, token=prod)
p1 = call("POST", "/sales/production-orders", {"material_id": m["id"], "quantity": 3, "planned_start": day(0), "planned_end": day(20),
                                               "spec_note": "사양서 A"}, token=prod)
check(p1["id"] in [x["id"] for x in call("GET", "/sales/production-orders?unlinked=true", token=prod)], "연결 안 된 지시 목록")
call("POST", f"/sales/production-orders/{p1['id']}/link", {"sales_order_id": oid}, token=prod)
check(call("GET", f"/sales/deals/{oid}", token=sales)["stage"] == "ordered", "발주 완료")
call("POST", f"/sales/production-orders/{p1['id']}/complete", token=prod)
check(call("GET", f"/sales/deals/{oid}", token=sales)["stage"] == "produced", "공장 출하 (생산완료로 자동)")

# 입금·선적: 회계만, 선적일 기준 회차는 선적 뒤에
call("POST", f"/sales/deals/{oid}/installments/{i1['id']}/paid", {"paid_date": day(0)}, token=sales, expect=403)
call("POST", f"/sales/deals/{oid}/installments/{i1['id']}/paid", {"paid_date": day(1)}, token=acct, expect=400)
d = call("POST", f"/sales/deals/{oid}/installments/{i1['id']}/paid", {"paid_date": day(0)}, token=acct)
check(d["installments"][0]["state"] == "paid" and d["stage"] == "produced", "선금 입금")
call("POST", f"/sales/deals/{oid}/installments/{i2['id']}/paid", {"paid_date": day(0)}, token=acct, expect=400)
call("POST", f"/sales/deals/{oid}/term", {"payment_term_id": term["id"]}, token=sales, expect=400)  # 입금 뒤 조건 변경 불가
call("POST", f"/sales/orders/{oid}/cancel", {"reason": "x"}, token=sales, expect=400)
body = {"customer_id": cust["id"], "order_date": day(0), "currency": "USD", "lines": [{"material_id": m["id"], "quantity": 5, "unit_price": 33.335}]}
call("PUT", f"/sales/orders/{oid}", body, token=sales, expect=400)  # 입금된 회차 금액이 달라짐
check(call("GET", f"/sales/deals/{oid}", token=sales)["total"] == 100.01, "막힌 수정은 저장되지 않음")
call("POST", f"/sales/deals/{oid}/ship", {"shipped_date": day(0)}, token=sales, expect=403)
d = call("POST", f"/sales/deals/{oid}/ship", {"shipped_date": day(0)}, token=acct)
check(d["stage"] == "shipped" and d["installments"][1]["due_date"] == day(30), "선적 완료 → 잔금 기한")
call("PUT", f"/sales/orders/{oid}", body, token=sales, expect=400)  # 선적 뒤 수정 불가
d = call("POST", f"/sales/deals/{oid}/installments/{i2['id']}/paid", {"paid_date": day(0)}, token=acct)
check(d["stage"] == "done" and d["status"] == "closed", "선적 + 모든 입금 = 자동 종결")
call("POST", f"/sales/orders/{oid}/reopen", token=sales, expect=400)
call("POST", f"/sales/deals/{oid}/unship", token=acct, expect=400)  # 선적 기준 입금이 있음
d = call("POST", f"/sales/deals/{oid}/installments/{i2['id']}/unpaid", token=acct)
check(d["stage"] == "shipped" and d["status"] == "open", "입금 확인 취소 → 다시 진행")
d = call("POST", f"/sales/deals/{oid}/unship", token=acct)
check(d["stage"] == "produced" and d["installments"][1]["due_date"] is None, "선적 취소 → 공장 출하로, 잔금 기한 비움")
check({"PI 발행", "선적 완료", "선적 완료 취소", "입금 확인"} <= {t["label"] for t in d["timeline"]}, "이력")

# 기한 지난 건: 보드·알림 (영업은 내 것만)
o2 = call("POST", "/sales/orders", {"customer_id": cust["id"], "order_date": day(-20), "currency": "KRW",
                                    "lines": [{"material_id": m["id"], "quantity": 1, "unit_price": 1000}]}, token=sales)
call("POST", f"/sales/deals/{o2['id']}/pi", {"pi_date": day(-20), "payment_term_id": term["id"]}, token=sales)
b = call("GET", "/sales/deals?overdue=true", token=acct)
check([r["id"] for r in b["rows"]] == [o2["id"]] and b["overdue_count"] == 1 and b["rows"][0]["next_due"]["text"] == "기한 경과 13일", "기한 지난 건")
check(b["counts"]["produced"] == 1 and b["counts"]["pi"] == 1, "단계별 건수")
has = lambda t: any(x["key"].startswith("deal_pay:") for x in call("GET", "/sales/notifications", token=t)["items"])  # noqa: E731
check(has(sales) and has(acct) and not has(sales2), "기한 알림: 담당 영업·회계만")
# 직접 완료·취소한 건은 보드 기본 목록에서 빠짐
call("POST", f"/sales/orders/{o2['id']}/cancel", {"reason": "고객 취소"}, token=sales)
check(o2["id"] not in [r["id"] for r in call("GET", "/sales/deals", token=sales)["rows"]], "취소한 건은 숨김")
check(o2["id"] in [r["id"] for r in call("GET", "/sales/deals?include_done=true", token=sales)["rows"]], "끝난 건 함께 보기")
# 다른 부서는 흐름만 보고 영업 자료는 못 봄
call("GET", "/sales/quotes", token=acct, expect=403)
call("GET", "/sales/accounts", token=prod, expect=403)
print("ALL PASSED")
