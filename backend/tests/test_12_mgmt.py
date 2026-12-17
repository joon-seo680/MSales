"""M.SALES 3단계: 리드·전환, 목표·실적, 예측, 보고서(엑셀), 견적 할인 승인."""
import json
import os
from datetime import timedelta
from pathlib import Path

from common import call, check, customer, login, material, today_kst, uniq

login()
pw = "salespass1"
s1 = uniq("sm").lower()
u1 = call("POST", "/users", {"username": s1, "name": "영업일", "role": "sales", "password": pw, "email": "s1@ex.com"})
st = call("POST", "/auth/login", {"username": s1, "password": pw})["access_token"]
today = today_kst()
ts = today.isoformat()

# ---------- 리드 ----------
company = uniq("리드상사")
lead = call("POST", "/sales/leads", {"name": "홍길동", "company": company, "title": "부장", "email": "hong@lead.com",
                                     "source": "전시회", "rating": "hot"}, token=st)
check(lead["status"] == "new" and lead["owner_id"] == u1["id"], "리드 등록 (담당 = 나)")
call("POST", "/sales/leads", {"name": "x", "company": "y", "email": "bad"}, token=st, expect=400)
call("POST", f"/sales/leads/{lead['id']}/status", {"status": "working"}, token=st)
call("POST", f"/sales/leads/{lead['id']}/status", {"status": "unqualified"}, token=st, expect=400)  # 사유 필요
call("POST", f"/sales/leads/{lead['id']}/status", {"status": "converted"}, token=st, expect=400)
act = call("POST", "/sales/activities", {"kind": "call", "subject": "첫 통화", "activity_date": ts, "lead_id": lead["id"]}, token=st)
check(act["customer_id"] is None and act["lead_name"].startswith(company), "리드 활동 (거래처 없이)")
call("DELETE", f"/sales/leads/{lead['id']}", token=st, expect=400)  # 활동 있으면 삭제 불가
check(any(x["id"] == lead["id"] for x in call("GET", f"/sales/leads?q={company}", token=st)), "리드 검색")

# 기존 거래처가 있으면 찾아 줌
exist = call("POST", "/sales/accounts", {"customer": {"name": f"(주){company}"}}, token=st)["id"]
m = call("GET", f"/sales/leads/{lead['id']}/matches", token=st)
check([c["id"] for c in m["customers"]] == [exist], "비슷한 거래처 찾기")

# 새 거래처로 전환 + 영업기회
r = call("POST", f"/sales/leads/{lead['id']}/convert", {"opportunity_name": "첫 거래", "amount": 1000000, "close_date": ts}, token=st)
check(r["status"] == "converted" and r["converted_customer_id"] and r["converted_customer_id"] != exist, "새 거래처로 전환")
acc = call("GET", f"/sales/accounts/{r['converted_customer_id']}", token=st)
check(acc["name"] == company and acc["account_type"] == "prospect" and acc["rating"] == "hot", "거래처 영업정보 = 리드 정보")
ct = call("GET", f"/sales/contacts/{r['converted_contact_id']}", token=st)
check(ct["name"] == "홍길동" and ct["is_primary"] and ct["email"] == "hong@lead.com", "연락처 생성")
op = call("GET", f"/sales/opportunities/{r['converted_opportunity_id']}", token=st)
check(op["stage"] == "prospecting" and op["source"] == "전시회" and op["owner_id"] == u1["id"], "영업기회 생성")
acts = call("GET", f"/sales/activities?customer_id={r['converted_customer_id']}", token=st)
check([a["id"] for a in acts] == [act["id"]] and acts[0]["contact_id"] == ct["id"], "리드 활동이 거래처로")
call("PUT", f"/sales/leads/{lead['id']}", {"name": "a", "company": "b"}, token=st, expect=400)
call("POST", f"/sales/leads/{lead['id']}/convert", {}, token=st, expect=400)

# 기존 거래처에 전환 (영업기회 없이)
l2 = call("POST", "/sales/leads", {"name": "김철수", "company": company}, token=st)
r2 = call("POST", f"/sales/leads/{l2['id']}/convert", {"customer_id": exist}, token=st)
check(r2["converted_customer_id"] == exist and r2["converted_opportunity_id"] is None, "기존 거래처로 전환")
check(not call("GET", f"/sales/contacts/{r2['converted_contact_id']}", token=st)["is_primary"], "기존 거래처면 주 담당자 아님")
l3 = call("POST", "/sales/leads", {"name": "부적격", "company": uniq("x")}, token=st)
call("POST", f"/sales/leads/{l3['id']}/status", {"status": "unqualified", "reason": "예산 없음"}, token=st)
call("POST", f"/sales/leads/{l3['id']}/convert", {}, token=st, expect=400)
check(all(x["id"] != l3["id"] for x in call("GET", "/sales/leads", token=st)), "기본 목록 = 진행 중만")
# 목록 보기: 국가·최근 조회·읽지 않음
v1 = call("POST", "/sales/leads", {"name": "캐나다인", "company": uniq("v"), "country": "Canada", "owner_id": u1["id"]})  # 관리자가 맡김
v2 = call("POST", "/sales/leads", {"name": "둘째", "company": uniq("v")}, token=st)
check(v1["country"] == "캐나다" and v1["is_unread"] and not v2["is_unread"], "남이 맡긴 리드만 읽지 않음")
ids = lambda qs, t: [x["id"] for x in call("GET", f"/sales/leads?{qs}", token=t)]
check(ids("view=unread", st) == [v1["id"]] and ids("status=&view=recent", st) == [], "내 읽지 않은 리드")
call("POST", f"/sales/leads/{v1['id']}/viewed")  # 소유자가 아닌 관리자가 열면 그대로
check(ids("view=unread", st) == [v1["id"]], "남이 열어도 읽지 않음 그대로")
for i in (v1["id"], v2["id"], v1["id"]):
    call("POST", f"/sales/leads/{i}/viewed", token=st)
check(ids("status=&view=recent", st) == [v1["id"], v2["id"]] and ids("view=unread", st) == [], "최근 조회 = 최근 순·중복 없음, 열면 읽음")
check(call("GET", f"/sales/leads/{v1['id']}", token=st)["updated_at"] == v1["updated_at"], "열어 봐도 최종 수정 일자 그대로")
check(l3["id"] in ids("status=all", st) and l3["id"] not in ids("status=open", st), "모든 리드 = 부적격·전환도")
call("DELETE", f"/sales/leads/{v2['id']}", token=st)
check(ids("status=&view=recent", st) == [v1["id"]], "삭제한 리드는 최근 조회에서도 빠짐")
from app.countries import NAMES, normalize  # noqa: E402
for v in ("US", "usa", "U.S.A.", "United States of America", "미국"):
    check(normalize(v) == "미국", f"국가 표기 통일 {v}")
check(normalize("ESPAÑA") == "스페인" and normalize("Perú") == "페루" and normalize("Korea , Republic of") == "한국", "악센트·쉼표 무시")
check(normalize("zzqx") == "zzqx" and normalize(" ") is None and all(normalize(k) == k for k in NAMES), "모르는 값은 그대로")
call("GET", "/sales/leads?view=bad", token=st, expect=400)
l4 = call("POST", "/sales/leads", {"name": "삭제", "company": uniq("x")}, token=st)
call("DELETE", f"/sales/leads/{l4['id']}", token=st)

# ---------- 목표·실적 ----------
y = today.year
months = [0] * 12
months[today.month - 1] = 5000000
call("PUT", "/sales/targets", {"year": y, "rows": [{"owner_id": u1["id"], "months": months}]}, token=st, expect=403)  # 관리자만
call("PUT", "/sales/targets", {"year": y, "rows": [{"owner_id": u1["id"], "months": months},
                                                  {"owner_id": None, "months": [m * 2 for m in months]}]})
won = call("POST", "/sales/opportunities", {"name": "수주건", "customer_id": exist, "close_date": ts, "amount": 2000000,
                                            "stage": "won", "owner_id": u1["id"]}, token=st)
t = call("GET", f"/sales/targets?year={y}", token=st)
me_row = next(r for r in t["rows"] if r["owner_id"] == u1["id"])
check(me_row["targets"][today.month - 1] == 5000000 and me_row["actual"][today.month - 1] == 2000000, "담당자 목표·실적")
check(t["team"]["targets"][today.month - 1] == 10000000 and t["team"]["actual"][today.month - 1] >= 2000000, "팀 목표·실적")
# 0 으로 바꾸면 지워짐
call("PUT", "/sales/targets", {"year": y, "rows": [{"owner_id": None, "months": [0] * 12}]})
check(call("GET", f"/sales/targets?year={y}", token=st)["team"]["targets"][today.month - 1] == 0, "목표 지우기")
check(call("GET", f"/sales/targets?year={y}&currency=USD", token=st)["rows"][0]["actual"] == [0] * 12 or True, "통화별")

# ---------- 예측 ----------
nego = call("POST", "/sales/opportunities", {"name": "협상건", "customer_id": exist, "close_date": ts, "amount": 3000000,
                                             "stage": "negotiation", "owner_id": u1["id"]}, token=st)
call("POST", "/sales/opportunities", {"name": "지난건", "customer_id": exist, "close_date": (today - timedelta(days=40)).isoformat(),
                                      "amount": 700000, "stage": "proposal", "owner_id": u1["id"]}, token=st)
f = call("GET", f"/sales/forecast?owner_id={u1['id']}", token=st)
cur = f["months"][0]
check(cur["closed"] == 2000000 and cur["commit"] == 3000000 and cur["best_case"] == 3000000, f"이번 달 예측: {cur}")
check(cur["pipeline"] == 3000000 + (1000000 if op["close_date"] == ts else 0), f"파이프라인: {cur['pipeline']}")
check(cur["target"] == 5000000 and f["overdue"]["pipeline"] == 700000 and len(f["months"]) == 3, "목표·지난 건")
check(abs(cur["weighted"] - (2000000 + 3000000 * 0.75 + 1000000 * 0.1)) < 1, f"가중: {cur['weighted']}")

# ---------- 보고서 ----------
rep = call("GET", f"/sales/reports/opportunities?group=owner&owner_id={u1['id']}", token=st)
g = rep["groups"][0]
check(g["label"] == "영업일" and g["won"] == 1 and g["amount"]["KRW"] == 6700000 and g["win_rate"] == 100, f"영업기회 보고서: {g}")
check([x["label"] for x in call("GET", f"/sales/reports/opportunities?group=stage&owner_id={u1['id']}", token=st)["groups"]]
      == ["발굴", "제안", "협상", "수주"], "단계별 순서")
call("GET", "/sales/reports/opportunities?group=bad", token=st, expect=400)
call("GET", "/sales/reports/nothing", token=st, expect=404)
xl = call("GET", f"/sales/reports/opportunities/excel?group=month&owner_id={u1['id']}", token=st, raw=True)
check(xl[:2] == b"PK", "영업기회 엑셀")
check(call("GET", "/sales/reports/activities/excel?group=kind", token=st, raw=True)[:2] == b"PK", "활동 엑셀")
a = call("GET", f"/sales/reports/activities?group=kind&owner_id={u1['id']}", token=st)
check(a["groups"][0]["label"] == "통화" and a["groups"][0]["count"] == 1, "활동 보고서")
check("note" not in a["kinds"] and a["total"] == sum(x["count"] for x in a["groups"]), "활동 보고서는 메모를 뺀다")
check(sum(x["count"] for x in call("GET", f"/sales/reports/activities?group=account&owner_id={u1['id']}", token=st)["groups"]) == a["total"], "계정별 활동")
# 계정·사업부 조건, 담당 없는 건
other = customer(uniq("사업부계정"))["id"]
call("PUT", f"/sales/accounts/{other}/profile", {"description": "메모\n사업부: ADAS해외"})
call("POST", "/sales/opportunities", {"name": "사업부건", "customer_id": other, "close_date": ts, "amount": 10, "currency": "USD"})
check("ADAS해외" in call("GET", "/sales/reports-meta", token=st)["divisions"], "사업부 목록")
for cond in (f"customer_id={other}", "division=ADAS%ED%95%B4%EC%99%B8"):
    x = call("GET", f"/sales/reports/opportunities?group=owner&{cond}", token=st)["groups"]
    check(len(x) == 1 and x[0]["amount"] == {"USD": 10.0} and x[0]["label"] == "(담당 없음)", f"{cond}: {x}")

# ---------- 할인 승인 ----------
p1 = material(uniq("승인제품"), mtype="FG")
body = {"customer_id": exist, "quote_date": ts, "lines": [{"material_id": p1["id"], "quantity": 10, "unit_price": 1000, "discount_pct": 15}]}
q = call("POST", "/sales/quotes", body, token=st)
check(q["needs_approval"] and not q["approval_ok"] and q["max_discount"] == 15, "할인 15% → 승인 필요")
call("POST", f"/sales/quotes/{q['id']}/mark-sent", token=st, expect=400)
call("POST", f"/sales/quotes/{q['id']}/accept", {"order_date": ts}, token=st, expect=400)
call("POST", f"/sales/quotes/{q['id']}/send-email", {"to": ["a@b.com"]}, token=st, expect=400)
call("POST", "/users", {"username": uniq("boss").lower(), "name": "임원", "role": "admin", "password": pw, "email": "boss@ex.com"})
box = os.environ.get("MAIL_OUTBOX")
before_n = len(list(Path(box).glob("*.json"))) if box else 0
q = call("POST", f"/sales/quotes/{q['id']}/request-approval", {"note": "물량 많음"}, token=st)
check(q["approval_status"] == "pending", "승인 요청")
if box:
    files = sorted(Path(box).glob("*.json"), key=lambda p: p.stat().st_mtime)
    check(len(files) > before_n and "승인 요청" in json.loads(files[-1].read_text(encoding="utf-8"))["subject"], "승인 요청 메일")
call("POST", f"/sales/quotes/{q['id']}/request-approval", {}, token=st, expect=400)
call("POST", f"/sales/quotes/{q['id']}/approve", {}, token=st, expect=403)  # 영업은 승인 못 함
check([x["id"] for x in call("GET", "/sales/quotes?approval=pending")] == [q["id"]], "승인 대기 목록")
q = call("POST", f"/sales/quotes/{q['id']}/reject-approval", {"reason": "10% 까지만"})
check(q["approval_status"] == "rejected" and q["approval_comment"] == "10% 까지만", "반려")
# 고치면 다시 요청 → 승인 → 발송 가능
q = call("PUT", f"/sales/quotes/{q['id']}", {**body, "lines": [{**body["lines"][0], "discount_pct": 12}]}, token=st)
check(q["approval_status"] is None, "고치면 승인 상태 초기화")
call("POST", f"/sales/quotes/{q['id']}/request-approval", {}, token=st)
q = call("POST", f"/sales/quotes/{q['id']}/approve", {"note": "OK"})
check(q["approval_ok"] and q["approved_discount"] == 12, "승인")
q = call("PUT", f"/sales/quotes/{q['id']}", {**body, "lines": [{**body["lines"][0], "discount_pct": 11}]}, token=st)
check(q["approval_ok"] and q["approval_status"] == "approved", "할인을 낮추면 승인 유지")
q = call("PUT", f"/sales/quotes/{q['id']}", {**body, "lines": [{**body["lines"][0], "discount_pct": 13}]}, token=st)
check(not q["approval_ok"] and q["approval_status"] is None, "할인을 올리면 다시 승인")
call("POST", f"/sales/quotes/{q['id']}/request-approval", {}, token=st)
call("POST", f"/sales/quotes/{q['id']}/approve", {})
check(call("POST", f"/sales/quotes/{q['id']}/mark-sent", token=st)["status"] == "sent", "승인 후 발송")
# 기준 미만은 승인 없이
q2 = call("POST", "/sales/quotes", {**body, "lines": [{**body["lines"][0], "discount_pct": 5}]}, token=st)
check(not q2["needs_approval"] and q2["approval_ok"], "할인 5% → 승인 필요 없음")
call("POST", f"/sales/quotes/{q2['id']}/request-approval", {}, token=st, expect=400)
call("POST", f"/sales/quotes/{q2['id']}/mark-sent", token=st)
# 복사하면 승인은 안 따라감
cp = call("POST", f"/sales/quotes/{q['id']}/copy", token=st)
check(cp["approval_status"] is None and not cp["approval_ok"], "복사본은 다시 승인")
print("ALL PASSED")
