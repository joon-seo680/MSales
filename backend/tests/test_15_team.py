"""M.SALES: 영업기회 제품 품목, 담당자 일괄 변경, 주간 영업 보고."""
from datetime import timedelta

from common import call, check, login, material, today_kst, uniq

login()
pw = "salespass1"


def user(prefix, role="sales"):
    name = uniq(prefix).lower()
    u = call("POST", "/users", {"username": name, "name": uniq("영업"), "role": role, "password": pw})
    return u, call("POST", "/auth/login", {"username": name, "password": pw})["access_token"]


u1, t1 = user("tm1")
u2, t2 = user("tm2")
v, tv = user("tmv", "purchase")
today = today_kst()
ts = today.isoformat()
p1 = material(mtype="FG")
p2 = material(mtype="FG")
cid = call("POST", "/sales/accounts", {"customer": {"name": uniq("팀상사")}}, token=t1)["id"]
call("PUT", f"/sales/accounts/{cid}/profile", {"owner_id": u1["id"]}, token=t1)

# ---------- 영업기회 제품 품목 ----------
o = call("POST", "/sales/opportunities", {"name": "품목 기회", "customer_id": cid, "close_date": ts, "amount": 1,
                                         "lines": [{"material_id": p1["id"], "quantity": 10, "unit_price": 1500.4},
                                                   {"material_id": p2["id"], "quantity": 3, "unit_price": 200, "note": "샘플"}]}, token=t1)
check(o["amount"] == 15604 and len(o["lines"]) == 2, f"품목이 있으면 금액 = 품목 합계 (원 단위 반올림) {o['amount']}")
check(o["lines"][1]["note"] == "샘플" and o["lines"][0]["material"]["id"] == p1["id"], "품목 내용")
g = call("GET", f"/sales/opportunities/{o['id']}", token=t1)
check([l["material_id"] for l in g["lines"]] == [p1["id"], p2["id"]], "품목 순서")
body = {k: g[k] for k in ("name", "customer_id", "stage", "currency", "close_date", "owner_id")}
u = call("PUT", f"/sales/opportunities/{o['id']}", {**body, "amount": 999}, token=t1)
check(len(u["lines"]) == 2 and u["amount"] == 15604, "lines 를 안 보내면 품목·금액 그대로")
u = call("PUT", f"/sales/opportunities/{o['id']}", {**body, "currency": "USD", "amount": 0,
                                                     "lines": [{"material_id": p1["id"], "quantity": 3, "unit_price": 1.005}]}, token=t1)
check(len(u["lines"]) == 1 and u["amount"] == 3.02, f"품목 바꾸기·외화는 0.01 단위 {u['amount']}")
u = call("PUT", f"/sales/opportunities/{o['id']}", {**body, "amount": 777, "lines": []}, token=t1)
check(u["lines"] == [] and u["amount"] == 777, "품목을 모두 지우면 금액은 적은 그대로")
call("PUT", f"/sales/opportunities/{o['id']}", {**body, "lines": [{"material_id": 999999, "quantity": 1}]}, token=t1, expect=400)
call("PUT", f"/sales/opportunities/{o['id']}", {**body, "lines": [{"material_id": p1["id"], "quantity": 0}]}, token=t1, expect=422)
call("PUT", f"/sales/opportunities/{o['id']}", {**body, "lines": [{"material_id": p1["id"], "quantity": 5, "unit_price": 100},
                                                                  {"material_id": p2["id"], "quantity": 1, "unit_price": 50}]}, token=t1)
logs = call("GET", f"/logs?entity=sales_opportunity&entity_id={o['id']}")
check(any(l["after"] and "lines" in l["after"] for l in (logs if isinstance(logs, list) else logs.get("items", []))), "품목 변경도 변경이력에")
o2 = call("POST", "/sales/opportunities", {"name": "품목 없는 기회", "customer_id": cid, "close_date": ts, "amount": 3000}, token=t1)
rp = call("GET", f"/sales/reports/opportunities?group=product&date_from={ts}&date_to={ts}&owner_id={u1['id']}", token=t1)
by = {x["key"]: x for x in rp["groups"]}
check(by[p1["id"]]["amount"] == {"KRW": 500} and by[p1["id"]]["quantity"] == 5 and by[p2["id"]]["amount"] == {"KRW": 50},
      "보고서 제품별: 품목마다 금액·수량")
check(by[0]["label"] == "(품목 없음)" and by[0]["amount"] == {"KRW": 3000}, "품목 없는 영업기회")
call("GET", f"/sales/reports/opportunities/excel?group=product&date_from={ts}&date_to={ts}", token=t1, raw=True)
call("DELETE", f"/sales/opportunities/{o2['id']}", token=t1)

# ---------- 담당자 일괄 변경 ----------
closed = call("POST", "/sales/opportunities", {"name": "끝난 기회", "customer_id": cid, "close_date": ts, "stage": "lost",
                                              "lost_reason": "가격"}, token=t1)
task = call("POST", "/sales/activities", {"kind": "task", "subject": "다음 주 방문", "activity_date": (today + timedelta(days=8)).isoformat(),
                                          "customer_id": cid}, token=t1)
done = call("POST", "/sales/activities", {"kind": "call", "subject": "통화함", "activity_date": ts, "customer_id": cid}, token=t1)
call("GET", "/sales/owner-transfer/preview?from_owner_id=1", token=t1, expect=403)
call("POST", "/sales/owner-transfer", {"from_owner_id": u1["id"], "to_owner_id": u2["id"], "kinds": ["accounts"]}, token=t1, expect=403)
pv = call("GET", f"/sales/owner-transfer/preview?from_owner_id={u1['id']}")
check(pv["opportunities"]["open"] == 1 and pv["opportunities"]["all"] == 2 and pv["accounts"]["open"] == 1, f"미리보기 {pv['opportunities']}")
check(pv["tasks"]["open"] == 1, "할 일은 kind=task 만 (끝난 통화 제외)")
owners = {x["id"]: x for x in call("GET", "/sales/owner-transfer/owners")}
check(owners[u1["id"]]["has_items"] and owners[u2["id"]]["can_receive"] and v["id"] not in owners, "옮길 사람·받을 사람 목록")
call("POST", "/sales/owner-transfer", {"from_owner_id": u1["id"], "to_owner_id": u1["id"], "kinds": ["accounts"]}, expect=400)
call("POST", "/sales/owner-transfer", {"from_owner_id": u1["id"], "to_owner_id": v["id"], "kinds": ["accounts"]}, expect=400)
call("POST", "/sales/owner-transfer", {"from_owner_id": u1["id"], "to_owner_id": u2["id"], "kinds": ["x"]}, expect=400)
r = call("POST", "/sales/owner-transfer", {"from_owner_id": u1["id"], "to_owner_id": u2["id"],
                                           "kinds": ["accounts", "opportunities", "tasks"]})
check(r["moved"] == {"accounts": 1, "opportunities": 1, "tasks": 1}, f"진행 중인 것만 옮김 {r}")
check(call("GET", f"/sales/opportunities/{o['id']}", token=t1)["owner_id"] == u2["id"], "진행 영업기회 담당 바뀜")
check(call("GET", f"/sales/opportunities/{closed['id']}", token=t1)["owner_id"] == u1["id"], "종료 영업기회는 그대로")
check(call("GET", f"/sales/accounts/{cid}", token=t1)["owner_id"] == u2["id"], "거래처 담당 바뀜")
lg = call("GET", f"/logs?entity=sales_account&entity_id={cid}")
lg = lg if isinstance(lg, list) else lg.get("items", [])
check(any(l["action"] == "owner" and "일괄 변경" in (l.get("reason") or "") for l in lg), "변경이력 (사유: 담당자 일괄 변경)")
r = call("POST", "/sales/owner-transfer", {"from_owner_id": u1["id"], "to_owner_id": u2["id"], "kinds": ["opportunities"],
                                           "include_closed": True})
check(r["moved"]["opportunities"] == 1 and call("GET", f"/sales/opportunities/{closed['id']}", token=t1)["owner_id"] == u2["id"],
      "종료된 것까지 옮기기")

# ---------- 주간 영업 보고 ----------
wk = call("GET", f"/sales/reports-weekly?week_start={ts}", token=t2)
monday = today - timedelta(days=today.weekday())
check(wk["week_start"] == monday.isoformat() and wk["week_end"] == (monday + timedelta(days=6)).isoformat(), "아무 날짜 → 그 주 월~일")
me = [x for x in wk["owners"] if x["owner_id"] == u2["id"]][0]
check(me["activities"]["call"] >= 0 and me["new_opps"] >= 2, f"새 영업기회 (지금 담당 기준) {me['new_opps']}")
check(me["lost"] == 1 and any(x["id"] == closed["id"] and x["lost_reason"] == "가격" for x in wk["closed"]), "이번 주 실주와 사유")
mine1 = [x for x in wk["owners"] if x["owner_id"] == u1["id"]][0]
check(mine1["activities"]["call"] == 1 and mine1["activity_total"] == 1, "활동 건수 (미완료 할 일 제외)")
call("POST", f"/sales/opportunities/{o['id']}/stage", {"stage": "proposal"}, token=t2)
wk = call("GET", f"/sales/reports-weekly?owner_id={u2['id']}", token=t2)
check([x["owner_id"] for x in wk["owners"]] == [u2["id"]], "담당자 거르기")
check(any(x["id"] == o["id"] and x["to_stage"] for x in wk["stage_changes"]), "단계 변경 (변경이력에서)")
nx = today + timedelta(days=8)
in_next = nx <= monday + timedelta(days=13)
check(any(x["id"] == task["id"] for x in wk["tasks"]) == in_next, "다음 주까지 할 일")
last = call("GET", f"/sales/reports-weekly?week_start={(monday - timedelta(days=7)).isoformat()}&owner_id={u2['id']}", token=t2)
check(last["new_opportunities"] == [] and last["closed"] == [], "지난주에는 없음")
x = call("GET", f"/sales/reports-weekly/excel?owner_id={u2['id']}", token=t2, raw=True)
check(x[:2] == b"PK", "주간 보고 엑셀")
print("ALL PASSED")
