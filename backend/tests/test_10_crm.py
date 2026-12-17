"""M.SALES 1단계: 거래처 영업정보·연락처·영업기회(단계·칸반)·활동(할 일)·홈 집계, 권한."""
from datetime import timedelta

from common import call, check, login, today_kst, uniq

login()
pw = "salespass1"
s1 = uniq("sa").lower()
u1 = call("POST", "/users", {"username": s1, "name": "영업일", "role": "sales", "password": pw})
buyer = uniq("by").lower()
call("POST", "/users", {"username": buyer, "name": "구매", "role": "purchase", "password": pw})
t1 = call("POST", "/auth/login", {"username": s1, "password": pw})["access_token"]
tb = call("POST", "/auth/login", {"username": buyer, "password": pw})["access_token"]

meta = call("GET", "/sales/meta", token=t1)
check([s["key"] for s in meta["stages"]][:2] == ["prospecting", "proposal"], "단계 목록")
check(any(o["id"] == u1["id"] for o in meta["owners"]), "담당자 목록에 영업")
call("GET", "/sales/meta", token=tb)  # 단계·담당자 이름은 수주 진행 현황의 거르기에 쓰므로 볼 수 있음
call("GET", "/sales/accounts", token=tb, expect=403)  # 구매는 영업 자료를 못 봄
call("GET", "/sales/opportunities", token=tb, expect=403)

# 거래처: 영업이 새로 등록 → M.MFG 고객에도 보임, 담당 = 본인
name = uniq("영업거래처")
acc = call("POST", "/sales/accounts", {"customer": {"name": name, "biz_no": "1234567890", "phone": "02-000-0000"},
                                         "profile": {"account_type": "prospect", "rating": "hot", "industry": "자동차"}}, token=t1)
cid = acc["id"]
check(any(c["id"] == cid for c in call("GET", "/customers")), "M.MFG 고객 목록에도 있음")
call("POST", "/sales/accounts", {"customer": {"name": name}}, token=t1, expect=409)  # 같은 이름
a = call("GET", f"/sales/accounts/{cid}", token=t1)
check(a["owner_id"] == u1["id"] and a["rating"] == "hot", "담당 영업 = 등록한 사람")
check(a["biz_no"] == "123-45-67890", "사업자번호 형식")
call("PUT", f"/sales/accounts/{cid}/profile", {"owner_id": u1["id"], "rating": "warm", "employees": 120}, token=t1)
call("PUT", f"/sales/accounts/{cid}/profile", {"owner_id": None, "rating": "x"}, token=t1, expect=400)
# 구매 담당자는 영업 담당이 될 수 없음
by_id = next(u for u in call("GET", "/users") if u["username"] == buyer)["id"]
call("PUT", f"/sales/accounts/{cid}/profile", {"owner_id": by_id}, token=t1, expect=400)
# M.MFG 에서 만든 고객(영업정보 없음)도 거래처 목록에 보이고, 영업정보를 처음 저장할 수 있음
old = call("POST", "/customers", {"name": uniq("기존고객")})
check(any(x["id"] == old["id"] and x["owner_id"] is None for x in call("GET", "/sales/accounts", token=t1)), "기존 고객도 거래처")
call("PUT", f"/sales/accounts/{old['id']}/profile", {"owner_id": u1["id"]}, token=t1)
check(any(x["id"] == old["id"] for x in call("GET", f"/sales/accounts?owner_id={u1['id']}", token=t1)), "담당자로 거르기")

# 연락처: 주 담당자는 거래처마다 한 명
c1 = call("POST", "/sales/contacts", {"customer_id": cid, "name": "김부장", "title": "부장", "email": "kim@ex.com",
                                      "is_primary": True}, token=t1)
c2 = call("POST", "/sales/contacts", {"customer_id": cid, "name": "이과장", "is_primary": True}, token=t1)
cs = {x["id"]: x for x in call("GET", f"/sales/contacts?customer_id={cid}", token=t1)}
check(not cs[c1["id"]]["is_primary"] and cs[c2["id"]]["is_primary"], "주 담당자는 한 명")
call("POST", "/sales/contacts", {"customer_id": cid, "name": "x", "email": "bad"}, token=t1, expect=400)
check(len(call("GET", "/sales/contacts?q=김부", token=t1)) == 1, "연락처 검색")

# 영업기회: 기본 확률, 다른 거래처 연락처 금지
d = (today_kst() + timedelta(days=30)).isoformat()
o1 = call("POST", "/sales/opportunities", {"name": "A 모듈 공급", "customer_id": cid, "contact_id": c1["id"],
                                           "amount": 50000000, "close_date": d}, token=t1)
check(o1["stage"] == "prospecting" and o1["probability"] == 10 and o1["owner_id"] == u1["id"], "새 영업기회 기본값")
call("POST", "/sales/opportunities", {"name": "x", "customer_id": old["id"], "contact_id": c1["id"], "close_date": d},
     token=t1, expect=400)
o2 = call("POST", "/sales/opportunities", {"name": "B 샘플", "customer_id": cid, "stage": "quote", "amount": 1000,
                                           "currency": "USD", "close_date": d}, token=t1)
check(o2["probability"] == 50, "견적 단계 기본 확률")
# 칸반 이동
o1 = call("POST", f"/sales/opportunities/{o1['id']}/stage", {"stage": "negotiation"}, token=t1)
check(o1["probability"] == 75, "협상 → 75%")
call("POST", f"/sales/opportunities/{o2['id']}/stage", {"stage": "lost"}, token=t1, expect=400)  # 사유 필요
o2 = call("POST", f"/sales/opportunities/{o2['id']}/stage", {"stage": "lost", "lost_reason": "가격"}, token=t1)
check(o2["is_closed"] and o2["close_date"] == today_kst().isoformat(), "실주: 종료일 = 오늘")
o1 = call("POST", f"/sales/opportunities/{o1['id']}/stage", {"stage": "won"}, token=t1)
check(o1["probability"] == 100 and o1["closed_at"], "수주")
# 다시 열기
o1 = call("POST", f"/sales/opportunities/{o1['id']}/stage", {"stage": "negotiation"}, token=t1)
check(o1["closed_at"] is None and not o1["is_closed"], "다시 진행")
o1 = call("POST", f"/sales/opportunities/{o1['id']}/stage", {"stage": "won"}, token=t1)
# 수정 화면: 확률 직접 입력
o3 = call("POST", "/sales/opportunities", {"name": "C", "customer_id": cid, "close_date": d, "probability": 40}, token=t1)
check(o3["probability"] == 40, "확률 직접 입력")
body = {k: o3[k] for k in ("name", "customer_id", "close_date", "stage", "amount", "currency", "owner_id")} | {"name": "C 수정", "stage": "proposal"}
o3 = call("PUT", f"/sales/opportunities/{o3['id']}", body, token=t1)
check(o3["name"] == "C 수정" and o3["probability"] == 30, "단계 바꾸면 기본 확률")
check([o["id"] for o in call("GET", "/sales/opportunities?status=open", token=t1)] == [o3["id"]], "진행 중만")

# 활동: 할 일은 미완료로 시작, 영업기회에 붙이면 거래처 자동
yday = (today_kst() - timedelta(days=1)).isoformat()
t = call("POST", "/sales/activities", {"kind": "task", "subject": "견적 회신", "activity_date": yday,
                                        "opportunity_id": o3["id"]}, token=t1)
check(not t["is_done"] and t["overdue"] and t["customer_id"] == cid, "할 일: 미완료·기한 지남·거래처 자동")
n = call("POST", "/sales/activities", {"kind": "call", "subject": "통화", "activity_date": today_kst().isoformat(),
                                        "contact_id": c1["id"]}, token=t1)
check(n["is_done"] and n["contact_name"] == "김부장", "통화는 완료로")
call("POST", "/sales/activities", {"kind": "note", "subject": "x", "activity_date": yday}, token=t1, expect=400)  # 연결 없음
call("POST", "/sales/activities", {"kind": "note", "subject": "x", "activity_date": yday, "customer_id": old["id"],
                                    "contact_id": c1["id"]}, token=t1, expect=400)
check(len(call("GET", f"/sales/activities?customer_id={cid}", token=t1)) == 2, "거래처 활동")
check([a["id"] for a in call("GET", "/sales/activities?open_tasks=true", token=t1)] == [t["id"]], "열린 할 일")

# 홈
h = call("GET", f"/sales/home?owner_id={u1['id']}", token=t1)
check(h["won_month"].get("KRW") == 50000000, f"이번 달 수주: {h['won_month']}")
check(h["win_rate_quarter"] == 50, "분기 수주율")
check(next(p for p in h["pipeline"] if p["stage"] == "proposal")["count"] == 1, "파이프라인")
check([x["id"] for x in h["tasks"]] == [t["id"]], "홈 할 일")
call("POST", f"/sales/activities/{t['id']}/done", {"is_done": True}, token=t1)
check(call("GET", "/sales/home", token=t1)["tasks"] == [], "완료하면 빠짐")

# 거래처 상세: 연락처·영업기회 / 진행 중 합계
a = call("GET", f"/sales/accounts/{cid}", token=t1)
check(len(a["contacts"]) == 2 and len(a["opportunities"]) == 3 and a["open_count"] == 1, "거래처 상세")

# 계정 목록 보기 (Salesforce 목록의 열)
row = next(x for x in call("GET", "/sales/accounts?view=all", token=t1) if x["id"] == cid)
check(row["country_label"] == "한국" and "record_type" in row and row["last_activity"] and row["last_activity"] == a["last_activity"] and row["updated_at"], "목록 열: 국가·유형·마지막 활동·수정 일자")
check("record_type" not in call("GET", "/sales/accounts", token=t1)[0], "선택 칸용 목록은 기본 정보만")
call("GET", "/sales/accounts?view=x", token=t1, expect=400)
dv = call("POST", "/sales/accounts", {"customer": {"name": uniq("해외"), "is_foreign": True, "country": "USA", "currency": "USD"},
                                      "profile": {"account_type": "partner", "description": "메모\n사업부: ADAS해외\n경로: 웹"}}, token=t1)["id"]
for i in (cid, dv, cid):
    call("POST", f"/sales/accounts/{i}/viewed", token=t1)
rec = call("GET", "/sales/accounts?view=recent", token=t1)
check([x["id"] for x in rec] == [cid, dv], "최근 조회 = 최근 순·중복 없음")
check((rec[1]["country_label"], rec[1]["division"], rec[1]["record_type"], rec[1]["last_activity"]) == ("미국", "ADAS해외", "협력사", None), f"해외 계정 열: {rec[1]}")
check(call("GET", "/sales/accounts?view=recent") == [], "최근 조회는 사용자마다 따로")
call("POST", "/sales/accounts/999999/viewed", token=t1, expect=404)

# 기회 목록의 최근 조회·단계 이력
for i in (o1["id"], o3["id"], o1["id"]):
    call("POST", f"/sales/opportunities/{i}/viewed", token=t1)
check([x["id"] for x in call("GET", "/sales/opportunities?view=recent", token=t1)] == [o1["id"], o3["id"]], "기회 최근 조회")
call("GET", "/sales/opportunities?view=x", token=t1, expect=400)
hist = call("GET", f"/sales/opportunities/{o1['id']}/history", token=t1)
check(hist[-1]["from_label"] is None and hist[-1]["to_label"] == "발굴" and len(hist) > 1 and all(h["from_label"] for h in hist[:-1]), f"단계 이력 {hist}")
call("GET", f"/sales/opportunities/{o1['id']}/history", token=tb, expect=403)

# 삭제: 활동이 있으면 영업기회·연락처 삭제 불가, 활동 지우면 됨
call("DELETE", f"/sales/opportunities/{o3['id']}", token=t1, expect=409)
call("DELETE", f"/sales/activities/{t['id']}", token=t1)
call("DELETE", f"/sales/opportunities/{o3['id']}", token=t1)
call("DELETE", f"/sales/contacts/{c1['id']}", token=t1, expect=409)
call("DELETE", f"/sales/contacts/{c2['id']}", token=t1)
logs = call("GET", "/logs?entity=sales_opportunity")
check(any(l.get("action") == "stage" for l in (logs.get("rows") if isinstance(logs, dict) else logs)), "변경이력")
print("ALL PASSED")
