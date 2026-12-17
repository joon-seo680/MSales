"""계정 상세(Salesforce 처럼): 편집·삭제·팔로우·노트·중복 찾기·일정·예전 파일 목록."""
import json

from common import call, check, login, uniq, user

login()
s1, t1 = user("상세영업")
_, t2 = user("다른영업")
_, acct = user("회계", "accounting")
name = uniq("상세")
new = lambda n, tok=t1, **c: call("POST", "/sales/accounts", {"customer": {"name": n} | c, "profile": {}}, token=tok)["id"]  # noqa: E731
cid = new(f"{name} Co., Ltd.", is_foreign=True, currency="USD", country="프랑스", phone="+33 1 99 00 12 34")
get = lambda tok=t1: call("GET", f"/sales/accounts/{cid}", token=tok)  # noqa: E731

# 편집: 영업이 기본정보까지. 안 보낸 칸·결제조건은 그대로
call("PUT", f"/customers/{cid}", {"name": f"{name} Co., Ltd.", "is_foreign": True, "currency": "USD", "country": "프랑스", "phone": "+33 1 99 00 12 34",
                                  "payment_terms": "T/T 30일", "broker_list": False})
prof = {"owner_id": get()["owner_id"], "website": "www.example.com", "industry": "전장"}
call("PUT", f"/sales/accounts/{cid}", {"customer": {"name": f"{name} SA", "address": "1 Rue A", "payment_terms": "몰래 바꿈"}, "profile": prof}, token=t1)
a = get()
check((a["name"], a["address"], a["website"], a["customer"]["payment_terms"], a["phone"], a["customer"]["currency"]) ==
      (f"{name} SA", "1 Rue A", "www.example.com", "T/T 30일", "+33 1 99 00 12 34", "USD"), f"편집: {a['customer']}")
check(call("GET", f"/customers/{cid}")["broker_list"] is False, "서류 설정 그대로")
call("PUT", f"/sales/accounts/{cid}", {"customer": {"name": "x"}, "profile": prof}, token=acct, expect=403)
call("PUT", "/sales/accounts/999999", {"customer": {"name": "x"}, "profile": {}}, token=t1, expect=404)

# 중복: 이름(회사 꼬리말·띄어쓰기 무시)·전화
check(a["duplicates"] == [], "중복 없음")
d1 = new(f"{name.upper()}-SA")
d2 = new(uniq("전화같음"), phone="33-199-001234")
dup = {x["id"]: x["why"] for x in get()["duplicates"]}
check(dup == {d1: ["업체명"], d2: ["전화"]}, f"중복: {dup}")
call("PUT", f"/sales/accounts/{d1}", {"customer": {"name": f"{name} SA"}, "profile": {}}, token=t1, expect=409)

# 팔로우: 사용자마다 따로, 두 번 눌러도 하나. Chatter 에서 모아 보기
check((a["following"], a["follower_count"]) == (False, 0), "처음")
for _ in range(2):
    call("POST", f"/sales/accounts/{cid}/follow", token=t1)
check((get()["following"], get(t2)["following"], get()["follower_count"]) == (True, False, 1), "팔로우")
p = call("POST", "/sales/posts", {"body": "계정 글", "target_type": "account", "target_id": cid}, token=t2)
call("POST", "/sales/posts", {"body": "다른 글", "target_type": "account", "target_id": d1}, token=t2)
check([x["id"] for x in call("GET", "/sales/posts?following=true", token=t1)["rows"]] == [p["id"]], "팔로우한 계정의 글")
check(call("GET", "/sales/posts?following=true", token=t2)["rows"] == [], "안 하면 없음")
call("DELETE", f"/sales/accounts/{cid}/follow", token=t1)
check(get()["follower_count"] == 0, "팔로우 취소")
call("POST", f"/sales/accounts/{cid}/follow", token=acct, expect=403)
call("POST", "/sales/accounts/999999/follow", token=t1, expect=404)

# 노트: 쓴 사람과 관리자만 고치고 지움
n = call("POST", f"/sales/notes/account/{cid}", {"title": " 결제 조건 ", "body": "선적 후 60일"}, token=t1)
check((n["title"], n["by"], n["can_edit"]) == ("결제 조건", "상세영업", True) and get(t2)["notes"][0]["can_edit"] is False, "노트")
call("PUT", f"/sales/note/{n['id']}", {"title": "x"}, token=t2, expect=403)
call("DELETE", f"/sales/note/{n['id']}", token=t2, expect=403)
n = call("PUT", f"/sales/note/{n['id']}", {"title": "결제", "body": "90일"}, token=t1)
check(n["body"] == "90일" and n["updated_at"], "노트 수정")
call("POST", f"/sales/notes/account/{cid}", {"title": "  "}, token=t1, expect=400)
call("POST", "/sales/notes/user/1", {"title": "x"}, token=t1, expect=400)
call("POST", "/sales/notes/account/999999", {"title": "x"}, token=t1, expect=404)

# 일정
ev = call("POST", "/sales/events", {"title": "방문", "all_day": True, "start_date": "2026-12-20", "customer_id": cid}, token=t1)
check([x["id"] for x in call("GET", f"/sales/events?customer_id={cid}", token=t1)] == [ev["id"]], "계정 일정")

# 삭제: 연결된 자료가 있으면 무엇이 몇 건인지 알려 주고 막음
call("POST", "/sales/contacts", {"customer_id": cid, "name": "담당"}, token=t1)
r = call("DELETE", f"/sales/accounts/{cid}", token=t1, expect=409)
check(all(w in json.dumps(r, ensure_ascii=False) for w in ("연락처 1건", "일정 1건", "노트 1건")), f"막는 까닭: {r}")
call("DELETE", f"/sales/accounts/{d1}", token=acct, expect=403)
call("POST", f"/sales/accounts/{d1}/viewed", token=t1)
call("POST", f"/sales/accounts/{d1}/follow", token=t1)
call("DELETE", f"/sales/accounts/{d1}", token=t1)
call("GET", f"/sales/accounts/{d1}", token=t1, expect=404)
check(d1 not in [x["id"] for x in call("GET", "/sales/accounts?view=recent", token=t1)], "최근 조회에서도 빠짐")
print("ALL PASSED")
