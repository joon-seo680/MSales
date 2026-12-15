"""M.SALES: 휴면 거래처(수주 기준), 지난 판매 단가, 알림."""
from datetime import timedelta

from common import call, check, login, material, today_kst, uniq

login()
pw = "salespass1"
s1 = uniq("si").lower()
u1 = call("POST", "/users", {"username": s1, "name": uniq("영업"), "role": "sales", "password": pw, "email": "si@ex.com"})
st = call("POST", "/auth/login", {"username": s1, "password": pw})["access_token"]
s2 = uniq("si2").lower()
call("POST", "/users", {"username": s2, "name": uniq("영업"), "role": "sales", "password": pw})
st2 = call("POST", "/auth/login", {"username": s2, "password": pw})["access_token"]
today = today_kst()
ts = today.isoformat()
p1 = material(mtype="FG")
p2 = material(mtype="FG")


def acc(name, foreign=False):
    body = {"name": name, "is_foreign": foreign, "currency": "USD" if foreign else "KRW"}
    if foreign:
        body["country"] = "JP"
    return call("POST", "/sales/accounts", {"customer": body}, token=st)["id"]


def order(cid, d, lines, cur="KRW"):
    return call("POST", "/sales/orders", {"customer_id": cid, "order_date": d, "currency": cur,
                                          "lines": [{"material_id": m, "quantity": q, "unit_price": p} for m, q, p in lines]}, token=st)


active = acc(uniq("활발상사"))
sleepy = acc(uniq("잠든상사"))
foreign = acc(uniq("FOREIGN"), True)
order(active, (today - timedelta(days=9)).isoformat(), [(p1["id"], 10, 1000), (p2["id"], 2, 500)])
old = (today - timedelta(days=400)).isoformat()
order(sleepy, old, [(p1["id"], 100, 900)])  # 90,000, 400일 전
order(foreign, ts, [(p1["id"], 3, 10)], "USD")
c = order(active, ts, [(p1["id"], 99, 99999)])
call("POST", f"/sales/orders/{c['id']}/cancel", {"reason": "시험"}, token=st)  # 취소는 빠짐

# ---------- 휴면 ----------
dm = call("GET", "/sales/dormant", token=st)
ids = [r["id"] for r in dm["rows"]]
check(sleepy in ids and active not in ids and foreign not in ids, "휴면 거래처 = 6개월 넘게 거래 없음")
r = [x for x in dm["rows"] if x["id"] == sleepy][0]
check(r["total"] == {"KRW": 90000.0} and r["order_count"] == 1 and r["idle_days"] == 400 and r["owner_id"] == u1["id"], "휴면: 그동안 수주·쉰 날·담당")
check(sleepy not in [x["id"] for x in call("GET", "/sales/dormant?months=24", token=st)["rows"]], "기준 개월 바꾸기")
check(call("GET", f"/sales/dormant?owner_id={u1['id'] + 999}", token=st)["rows"] == [], "담당자 거르기")

# ---------- 지난 판매 단가 ----------
o = call("POST", "/sales/orders", {"customer_id": active, "order_date": (today - timedelta(days=3)).isoformat(), "currency": "KRW",
                                   "lines": [{"material_id": p1["id"], "quantity": 1, "unit_price": 950}]}, token=st)
lp = call("GET", f"/sales/last-prices?customer_id={active}&material_ids={p1['id']},{p2['id']},{material()['id']}", token=st)
a = lp[str(p1["id"])]
check(a["order"]["unit_price"] == 950 and a["order"]["no"] == o["order_no"], "마지막 수주 단가")
check(a["latest"]["unit_price"] == 950, "취소한 수주의 단가는 빠짐")
check(lp[str(p2["id"])]["order"]["unit_price"] == 500, "품목마다 마지막 수주")
check(all(v["latest"] is None for k, v in lp.items() if k not in (str(p1["id"]), str(p2["id"]))), "판 적 없는 품목")
call("GET", f"/sales/last-prices?customer_id={active}&material_ids=x", token=st, expect=400)

# ---------- 알림 ----------
yest = (today - timedelta(days=1)).isoformat()
t1 = call("POST", "/sales/activities", {"kind": "task", "subject": "지난 할 일", "activity_date": yest, "customer_id": active}, token=st)
call("POST", "/sales/activities", {"kind": "task", "subject": "오늘 할 일", "activity_date": ts, "customer_id": active}, token=st)
call("POST", "/sales/activities", {"kind": "task", "subject": "다음 주", "activity_date": (today + timedelta(days=7)).isoformat(), "customer_id": active}, token=st)
op = call("POST", "/sales/opportunities", {"name": "지난 건", "customer_id": active, "amount": 1, "close_date": yest}, token=st)
k = call("POST", "/sales/cases", {"customer_id": active, "subject": "새 문의", "owner_id": u1["id"]}, token=st2)
q = call("POST", "/sales/quotes", {"customer_id": active, "quote_date": ts, "currency": "KRW",
                                   "lines": [{"material_id": p1["id"], "quantity": 1, "unit_price": 1000, "discount_pct": 30}]}, token=st)
call("POST", f"/sales/quotes/{q['id']}/request-approval", {"note": "대량"}, token=st)
n = call("GET", "/sales/notifications", token=st)
kinds = {x["key"].split(":")[0] for x in n["items"]}
titles = [x["title"] for x in n["items"]]
check("지난 할 일" in titles and "오늘 할 일" in titles and "다음 주" not in titles, "할 일 알림 (오늘·지남만)")
check(f"opp:{op['id']}" in [x["key"] for x in n["items"]] and f"case:{k['id']}" in [x["key"] for x in n["items"]], "영업기회 마감 지남·배정된 문의")
check("approval" not in kinds, "영업은 승인 요청 알림 없음")
na = call("GET", "/sales/notifications")
check(any(x["key"] == f"approval:{q['id']}" for x in na["items"]), "관리자: 할인 승인 요청")
call("POST", f"/sales/quotes/{q['id']}/approve", {"note": "OK"})
n = call("GET", "/sales/notifications", token=st)
check(any(x["kind"] == "approval_result" and "승인됨" in x["title"] for x in n["items"]), "요청자: 승인 결과")
call("POST", f"/sales/activities/{t1['id']}/done", {"is_done": True}, token=st)
check("지난 할 일" not in [x["title"] for x in call("GET", "/sales/notifications", token=st)["items"]], "끝낸 할 일은 빠짐")

print("ALL PASSED")
