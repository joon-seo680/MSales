"""보고서 작성기: 화이트리스트, 조건·기간·묶기, 통화별 합계, 저장·공유·홈."""
from datetime import timedelta

from common import call, check, customer, login, material, today_kst, uniq, user

login()
uid, st = user("보고영업")
_, st2 = user("다른사람")
today = today_kst()
day = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
c1, c2 = customer(uniq("가나_상사")), customer(uniq("가나X상사"))
for name, c, amt, cur, d in (("A", c1, 100, "KRW", 0), ("B", c1, 50, "USD", 0), ("C", c2, 7, "KRW", -400)):
    call("POST", "/sales/opportunities", {"name": name, "customer_id": c["id"], "amount": amt, "currency": cur, "close_date": day(d),
                                          "owner_id": uid if name != "C" else None}, token=st if name != "C" else None)  # C 는 담당 없음 (관리자가 등록)
run = lambda t, cfg, tok=st: call("POST", "/sales/report-builder/run", {"report_type": t, "config": cfg}, token=tok)  # noqa: E731

ty = call("GET", "/sales/report-builder/types", token=st)
check(len(ty["types"]) == 8, "종류 8개")
for t in ty["types"]:  # 모든 필드를 열·정렬·묶기로 한 번씩 (잘못 이은 컬럼이 있으면 여기서 걸림)
    cols = [f["key"] for f in t["fields"]]
    for f in t["fields"]:
        run(t["key"], {"columns": cols, "sort": {"field": f["key"], "dir": "asc"}, "group_by": f["key"],
                       "filters": [{"field": f["key"], "op": op, "value": "1"} for op in f["ops"] if op not in ("empty", "not_empty")]})
        for op in ("empty", "not_empty"):
            run(t["key"], {"filters": [{"field": f["key"], "op": op}]})
r = run("opportunity", {})
check(r["total"] == 3 and r["amount"] == {"KRW": 107.0, "USD": 50.0}, "통화별로 따로 합계")
r = run("opportunity", {"columns": ["name", "password_hash", "id; drop"], "filters": [{"field": "nope", "op": "eq", "value": "1"}, {"field": "name", "op": "xx"}],
                        "group_by": "amount", "sort": {"field": "nope", "dir": "asc"}, "chart": "bar"})
check([c["key"] for c in r["columns"]] == ["name"] and r["total"] == 3 and r["config"]["group_by"] is None and r["config"]["chart"] == "none", "모르는 필드는 버림")
call("POST", "/sales/report-builder/run", {"report_type": "user", "config": {}}, token=st, expect=400)
f = lambda field, op, v="": run("opportunity", {"filters": [{"field": field, "op": op, "value": v}]})["total"]  # noqa: E731
check(f("customer", "contains", "나_상") == 2, "_ 는 글자 그대로")
check(f("owner", "eq", "__me__") == 2 and f("owner", "empty") == 1 and f("owner", "neq", "__me__") == 1, "담당자 (나·없음)")
check(f("amount", "gte", "50") == 2 and f("stage", "eq", "prospecting") == 3 and f("amount", "gte", "abc") == 3, "숫자·선택")
check(run("opportunity", {"period": {"field": "close_date", "key": "this_month"}})["total"] == 2, "기간")
check(run("opportunity", {"period": {"field": "created_at", "key": "custom", "from": day(0), "to": day(0)}})["total"] == 3, "등록일은 한국 날짜로")
r = run("opportunity", {"group_by": "customer"})
check({g["label"]: g["count"] for g in r["groups"]} == {c1["name"]: 2, c2["name"]: 1} and r["groups"][0]["amount"] == {"KRW": 100.0, "USD": 50.0}, "묶기")
# 견적 금액 = 품목 합계 (할인·반올림)
m = material(mtype="FG")
q = call("POST", "/sales/quotes", {"customer_id": c1["id"], "quote_date": day(0), "currency": "KRW",
                                   "lines": [{"material_id": m["id"], "quantity": 3, "unit_price": 333.4, "discount_pct": 5}]}, token=st)
r = run("quote", {"columns": ["quote_no", "amount"]})
check(r["rows"][0]["cells"] == [q["quote_no"], q["subtotal"]] and r["rows"][0]["link"] == f"/sales/quotes/{q['id']}", f"견적 금액 {r['rows'][0]['cells']}")

S = {"name": "내 보고서", "report_type": "opportunity", "config": {"group_by": "stage", "chart": "bar"}}
s = call("POST", "/sales/report-builder/saved", {**S, "on_home": True}, token=st)
check(len(call("GET", "/sales/report-builder/home", token=st)) == 1 and call("GET", "/sales/report-builder/home", token=st2) == [], "홈 차트는 내 것만")
call("GET", f"/sales/report-builder/saved/{s['id']}", token=st2, expect=404)
call("PUT", f"/sales/report-builder/saved/{s['id']}", {**S, "is_shared": True}, token=st)
check(call("GET", f"/sales/report-builder/saved/{s['id']}", token=st2)["mine"] is False, "공유")
call("PUT", f"/sales/report-builder/saved/{s['id']}", S, token=st2, expect=403)
call("DELETE", f"/sales/report-builder/saved/{s['id']}", token=st2, expect=403)
call("POST", "/sales/report-builder/saved", {**S, "config": {}, "on_home": True}, token=st, expect=400)
for i in range(4):
    call("POST", "/sales/report-builder/saved", {**S, "name": f"h{i}", "on_home": True}, token=st)
call("POST", "/sales/report-builder/saved", {**S, "name": "h5", "on_home": True}, token=st, expect=400)
call("DELETE", f"/sales/report-builder/saved/{s['id']}", token=st)
print("ALL PASSED")
