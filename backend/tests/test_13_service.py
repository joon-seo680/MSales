"""M.SALES 4단계: 고객 문의(케이스), 영업 메일(활동 자동 기록), 엑셀 가져오기."""
import base64
import io
import json
import os
from datetime import timedelta
from pathlib import Path

from openpyxl import Workbook, load_workbook

from common import call, check, login, material, today_kst, uniq

login()
pw = "salespass1"
s1 = uniq("sv").lower()
u1 = call("POST", "/users", {"username": s1, "name": uniq("영업"), "role": "sales", "password": pw, "email": "s1@ex.com"})
st = call("POST", "/auth/login", {"username": s1, "password": pw})["access_token"]
ts = today_kst().isoformat()

acc_name = uniq("문의고객")
cid = call("POST", "/sales/accounts", {"customer": {"name": acc_name}}, token=st)["id"]
ct = call("POST", "/sales/contacts", {"customer_id": cid, "name": "김구매", "email": "buyer@cust.com"}, token=st)
other = call("POST", "/sales/accounts", {"customer": {"name": uniq("남의고객")}}, token=st)["id"]
other_ct = call("POST", "/sales/contacts", {"customer_id": other, "name": "x"}, token=st)
prod = material(mtype="FG")

# ---------- 고객 문의 ----------
k = call("POST", "/sales/cases", {"customer_id": cid, "contact_id": ct["id"], "subject": "불량 문의", "case_type": "complaint",
                                  "priority": "high", "origin": "phone", "material_id": prod["id"],
                                  "due_date": (today_kst() - timedelta(days=1)).isoformat()}, token=st)
check(k["case_no"].startswith("CS-") and k["status"] == "new" and k["owner_id"] == u1["id"], "문의 접수 (번호·담당 = 나)")
check(k["overdue"] and k["type_label"] == "불만·클레임" and k["material"]["id"] == prod["id"], "기한 지남·유형·제품")
call("POST", "/sales/cases", {"customer_id": cid, "contact_id": other_ct["id"], "subject": "x"}, token=st, expect=400)
call("POST", "/sales/cases", {"customer_id": cid, "subject": "x", "priority": "urgent"}, token=st, expect=400)
low = call("POST", "/sales/cases", {"customer_id": cid, "subject": "자료 요청", "priority": "low", "case_type": "request"}, token=st)
lst = call("GET", "/sales/cases", token=st)
check([x["id"] for x in lst if x["id"] in (k["id"], low["id"])] == [k["id"], low["id"]], "열린 문의: 중요도 높은 것 먼저")
check(any(x["id"] == k["id"] for x in call("GET", "/sales/cases?q=불량", token=st)), "문의 검색")

a = call("POST", "/sales/activities", {"kind": "call", "subject": "원인 확인 중", "activity_date": ts, "case_id": k["id"]}, token=st)
check(a["customer_id"] == cid and a["case_label"].startswith(k["case_no"]), "문의 처리 기록 (거래처 자동)")
call("POST", "/sales/activities", {"kind": "call", "subject": "x", "activity_date": ts, "case_id": k["id"], "customer_id": other},
     token=st, expect=400)
check([x["id"] for x in call("GET", f"/sales/activities?case_id={k['id']}", token=st)] == [a["id"]], "문의별 활동")

call("POST", f"/sales/cases/{k['id']}/status", {"status": "working"}, token=st)
call("POST", f"/sales/cases/{k['id']}/status", {"status": "closed"}, token=st, expect=400)  # 종료는 [종료]로
call("POST", f"/sales/cases/{k['id']}/close", {"resolution": ""}, token=st, expect=422)
summ = call("GET", "/sales/cases-summary", token=st)
check(summ["open"] >= 2 and summ["high"] >= 1 and summ["overdue"] >= 1, "홈 요약")
c2 = call("POST", f"/sales/cases/{k['id']}/close", {"resolution": "교체품 발송"}, token=st)
check(c2["status"] == "closed" and c2["closed_at"] and not c2["overdue"], "종료")
call("PUT", f"/sales/cases/{k['id']}", {"customer_id": cid, "subject": "고침"}, token=st, expect=400)
check(all(x["id"] != k["id"] for x in call("GET", "/sales/cases", token=st)), "종료 건은 기본 목록에서 빠짐")
r = call("POST", f"/sales/cases/{k['id']}/reopen", token=st)
check(r["status"] == "working" and r["resolution"] == "교체품 발송", "다시 열기")
call("DELETE", f"/sales/cases/{k['id']}", token=st, expect=400)  # 활동 있음
call("DELETE", f"/sales/cases/{low['id']}", token=st)
hist = call("GET", f"/logs?entity=sales_case&entity_id={k['id']}")
check(len(hist) >= 4, "문의 변경이력")

# ---------- 영업 메일 ----------
check(call("GET", "/sales/mail/status", token=st)["ready"], "메일 설정 있음 (시험: 폴더)")
rc = call("GET", f"/sales/mail/recipients?customer_id={cid}", token=st)
check([x["email"] for x in rc] == ["buyer@cust.com"], "받는 사람 후보 = 연락처 이메일")
call("POST", "/sales/mail", {"to": ["buyer@cust.com"], "subject": "x", "body": "y"}, token=st, expect=400)  # 기록할 곳 없음
call("POST", "/sales/mail", {"to": ["bad"], "subject": "x", "body": "y", "customer_id": cid}, token=st, expect=400)
att = base64.b64encode(b"hello").decode()
m = call("POST", "/sales/mail", {"to": ["buyer@cust.com"], "cc": ["BUYER@cust.com", "boss@cust.com"], "subject": "회신드립니다",
                                 "body": "원인 분석 결과입니다.", "case_id": k["id"], "contact_id": ct["id"],
                                 "attachments": [{"name": "분석.txt", "content_b64": att}]}, token=st)
check(m["kind"] == "email" and m["customer_id"] == cid and m["case_id"] == k["id"] and m["email_to"] == "buyer@cust.com"
      and m["email_cc"] == "boss@cust.com" and "[첨부] 분석.txt" in m["body"], "메일 → 메일 활동 기록 (참조 중복 제거)")
box = Path(os.environ["MAIL_OUTBOX"]) if os.environ.get("MAIL_OUTBOX") else None
if box:
    sent = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(box.glob("*.json"))]
    last = sent[-1]
    check(last["subject"] == "회신드립니다" and last["reply_to"] == "s1@ex.com", "실제 발송 (회신 = 내 메일)")

# 견적 메일도 활동으로 남음
q = call("POST", "/sales/quotes", {"customer_id": cid, "contact_id": ct["id"], "quote_date": ts, "currency": "KRW",
                                   "lines": [{"material_id": prod["id"], "quantity": 1, "unit_price": 1000}]}, token=st)
call("POST", f"/sales/quotes/{q['id']}/send-email", {"to": ["buyer@cust.com"]}, token=st)
acts = call("GET", f"/sales/activities?customer_id={cid}&kind=email", token=st)
check(any(q["quote_no"] in (x["body"] or "") for x in acts), "견적 메일도 활동으로 기록")


# ---------- 엑셀 가져오기 ----------
def xlsx(rows):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return base64.b64encode(b.getvalue()).decode()


tpl = call("GET", "/sales/import/contacts/template", token=st, raw=True)
check(load_workbook(io.BytesIO(tpl)).worksheets[0]["A1"].value == "거래처명 *", "양식 내려받기")
call("GET", "/sales/import/products/template", token=st, expect=404)
call("POST", "/sales/import/accounts", {"content_b64": xlsx([["아무거나"], ["x"]])}, token=st, expect=400)  # 제목 줄 없음

newco = uniq("가져온상사")
accounts = xlsx([["안내: 이 줄은 무시"], ["거래처명 *", "국내/해외", "구분", "등급", "업종", "담당자"],
                 [newco, "국내", "고객", "상", "자동차", ""],
                 [acc_name, "", "", "중", "전자", s1],
                 ["", "", "", "", "", ""],
                 [uniq("오류"), "", "", "최고", "", ""],
                 [newco, "", "", "", "", ""]])
pv = call("POST", "/sales/import/accounts", {"filename": "a.xlsx", "content_b64": accounts}, token=st)
check(pv["summary"] == {"total": 4, "new": 1, "update": 1, "same": 0, "error": 2, "warnings": 0}, f"거래처 미리보기 {pv['summary']}")
check(pv["items"][0]["row"] == 3 and "rating" in pv["items"][1]["changes"], "줄 번호·바뀌는 칸")
check(not any(x["name"] == newco for x in call("GET", f"/sales/accounts?q={newco}", token=st)), "미리보기는 저장 안 함")
ap = call("POST", "/sales/import/accounts", {"filename": "a.xlsx", "content_b64": accounts, "apply": True}, token=st)
check(ap["applied"] and ap["summary"]["new"] == 1, "거래처 확정")
na = [x for x in call("GET", f"/sales/accounts?q={newco}", token=st) if x["name"] == newco][0]
check(na["account_type"] == "customer" and na["rating"] == "hot" and na["owner_id"] == u1["id"], "새 거래처 영업정보")
check(call("GET", f"/sales/accounts/{cid}", token=st)["industry"] == "전자", "기존 거래처 영업정보 갱신")
again = call("POST", "/sales/import/accounts", {"content_b64": accounts}, token=st)
check(again["summary"]["same"] == 2 and again["summary"]["new"] == 0, "다시 올리면 변경없음")

contacts = xlsx([["거래처명", "이름", "이메일", "주 담당자", "직책"],
                 [newco, "박부장", "park@new.com", "Y", "부장"],
                 [acc_name, "김구매", "buyer@cust.com", "", "과장"],
                 ["없는회사", "누구", "", "", ""]])
r = call("POST", "/sales/import/contacts", {"content_b64": contacts, "apply": True}, token=st)
check(r["summary"]["new"] == 1 and r["summary"]["update"] == 1 and r["summary"]["error"] == 1, f"연락처 가져오기 {r['summary']}")
check(call("GET", f"/sales/contacts/{ct['id']}", token=st)["title"] == "과장", "같은 이메일 연락처 갱신")

leads = xlsx([["이름", "회사", "이메일", "경로", "등급"],
              ["이리드", uniq("리드사"), "lee@lead.com", "전시회", "하"],
              ["최리드", uniq("리드사"), "nomail", "", ""]])
r = call("POST", "/sales/import/leads", {"content_b64": leads, "apply": True}, token=st)
check(r["summary"]["new"] == 1 and r["summary"]["error"] == 1, "리드 가져오기 (이메일 오류 제외)")
check(any(x["email"] == "lee@lead.com" and x["rating"] == "cold" for x in call("GET", "/sales/leads?q=이리드", token=st)), "리드 등록됨")

close = (today_kst() + timedelta(days=60)).isoformat()
opps = xlsx([["영업기회명", "거래처명", "단계", "금액", "마감 예정일", "확률"],
             ["신규 라인", newco, "견적", "12,000,000", close, ""],
             ["신규 라인", newco, "", "1", close, ""],
             ["날짜 오류", newco, "", "1", "내일", ""],
             ["단계 오류", newco, "수주", "1", close, ""]])
r = call("POST", "/sales/import/opportunities", {"content_b64": opps, "apply": True}, token=st)
check(r["summary"]["new"] == 1 and r["summary"]["error"] == 3, f"영업기회 가져오기 {r['summary']}")
o = [x for x in call("GET", f"/sales/opportunities?customer_id={na['id']}", token=st) if x["name"] == "신규 라인"][0]
check(float(o["amount"]) == 12000000 and o["stage"] == "quote" and o["probability"] == 50, "영업기회 값 (확률 = 단계 기본)")
r = call("POST", "/sales/import/opportunities", {"content_b64": opps}, token=st)
check(r["items"][0]["status"] == "error", "같은 이름 영업기회는 다시 못 올림")
print("ALL PASSED")
