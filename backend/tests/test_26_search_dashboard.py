"""전역 검색(특수문자·권한)과 홈 대시보드 숫자."""
from common import call, check, customer, login, material, today_kst, uniq, user

login()
uid, st = user("검색영업")
_, acct = user("회계", "accounting")
today = today_kst().isoformat()
key = uniq("찾기%_")
c = customer(f"{key} 상사")
customer(key.replace("%_", "xx"))
m = material(f"{key} 모터", mtype="FG")
ld = call("POST", "/sales/leads", {"name": "홍", "company": f"{key} 리드"}, token=st)
op = call("POST", "/sales/opportunities", {"name": f"{key} 건", "customer_id": c["id"], "amount": 500, "close_date": today}, token=st)
call("POST", "/sales/activities", {"kind": "call", "subject": f"{key} 통화", "activity_date": today, "customer_id": c["id"]}, token=st)
call("POST", "/sales/contacts", {"customer_id": c["id"], "name": "담당"}, token=st)
call("POST", "/sales/quotes", {"customer_id": c["id"], "quote_date": today, "lines": [{"material_id": m["id"], "quantity": 1, "unit_price": 1}]}, token=st)
call("POST", "/sales/orders", {"customer_id": c["id"], "order_date": today, "lines": [{"material_id": m["id"], "quantity": 1, "unit_price": 1}]}, token=st)
from urllib.parse import quote  # noqa: E402
r = call("GET", f"/sales/search?q={quote(key, safe='')}", token=st)
got = {g["key"]: g["total"] for g in r["groups"]}
check(got == {"account": 1, "lead": 1, "contact": 1, "opportunity": 1, "quote": 1, "order": 1, "product": 1, "activity": 1}, f"종류별 결과 (%·_ 는 글자 그대로) {got}")
check([g for g in r["groups"] if g["key"] == "activity"][0]["rows"][0]["link"] == f"/sales/accounts/{c['id']}", "활동은 붙은 자료로 연결")
call("GET", "/sales/search?q=a", token=st, expect=400)
call("GET", "/sales/search?q=aaa", token=acct, expect=403)

d = call("GET", "/sales/dashboard", token=st)
check(d["date_to"] == today and d["leads_new"] == 1 and d["quotes"] == 1 and d["orders"] == 1 and d["open_opportunities"] == 1 and d["win_rate"] is None, "이번 달 숫자")
call("POST", f"/sales/opportunities/{op['id']}/stage", {"stage": "won"}, token=st)
d = call("GET", f"/sales/dashboard?owner_id={uid}", token=st)
check(d["won_count"] == 1 and d["won_amount"] == {"KRW": 500.0} and d["win_rate"] == 100 and d["top_owners"][0]["owner_name"] == "검색영업", "수주·순위")
call("GET", "/sales/dashboard?date_from=2026-02-01&date_to=2026-01-01", token=st, expect=400)
print("ALL PASSED")
