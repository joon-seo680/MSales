"""캘린더 일정(한국 날짜 경계)·할 일, 프로젝트."""
from datetime import timedelta

from common import call, check, customer, login, today_kst, uniq, user

login()
uid, st = user("일정영업")
today = today_kst()
day = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
c = customer()
other = customer()
op = call("POST", "/sales/opportunities", {"name": "건", "customer_id": c["id"], "amount": 1, "close_date": day(5)}, token=st)

e = call("POST", "/sales/events", {"title": "전시회", "all_day": True, "start_date": day(0), "end_date": day(2), "opportunity_id": op["id"]}, token=st)
check(e["start_date"] == day(0) and e["end_date"] == day(2) and e["customer_id"] == c["id"] and e["owner_id"] == uid, "종일 일정·거래처는 영업기회 따라")
check(e["start_at"].endswith(("+00:00", "Z")), "시각은 UTC 로 내보냄")
# 한국 08:00 = UTC 전날 23:00
t = call("POST", "/sales/events", {"title": "아침 미팅", "start_at": f"{day(0)}T08:00:00+09:00", "end_at": f"{day(0)}T09:00:00+09:00"}, token=st)
check(t["start_date"] == day(0), "한국 아침 일정은 그날")
call("POST", "/sales/events", {"title": "x", "start_at": f"{day(0)}T08:00:00", "end_at": f"{day(0)}T09:00:00"}, token=st, expect=400)
call("POST", "/sales/events", {"title": "x", "start_at": f"{day(0)}T10:00:00Z", "end_at": f"{day(0)}T09:00:00Z"}, token=st, expect=400)
call("POST", "/sales/events", {"title": "x", "all_day": True, "start_date": day(0), "customer_id": other["id"], "opportunity_id": op["id"]}, token=st, expect=400)
call("POST", "/sales/activities", {"kind": "task", "subject": "견적 보내기", "activity_date": day(0), "customer_id": c["id"]}, token=st)
g = lambda a, b: call("GET", f"/sales/calendar?date_from={day(a)}&date_to={day(b)}", token=st)  # noqa: E731
check(len(g(0, 0)["events"]) == 2 and [x["subject"] for x in g(0, 0)["tasks"]] == ["견적 보내기"], "오늘")
check([x["title"] for x in g(-1, -1)["events"]] == [], "전날에는 안 보임")
check([x["title"] for x in g(2, 2)["events"]] == ["전시회"] and g(3, 3)["events"] == [], "끝 날짜까지만")
call("GET", f"/sales/calendar?date_from={day(0)}&date_to={day(200)}", token=st, expect=400)
t = call("PUT", f"/sales/events/{t['id']}", {"title": "옮김", "all_day": True, "start_date": day(10), "owner_id": uid}, token=st)
check(t["start_date"] == t["end_date"] == day(10), "일정 수정")
call("DELETE", f"/sales/events/{t['id']}", token=st)

P = {"name": uniq("구축"), "customer_id": c["id"], "start_date": day(-10), "end_date": day(-1), "progress": 40, "status": "in_progress"}
call("POST", "/sales/projects", {**P, "end_date": day(-20)}, token=st, expect=400)
call("POST", "/sales/projects", {**P, "progress": 101}, token=st, expect=422)
call("POST", "/sales/projects", {**P, "status": "x"}, token=st, expect=400)
p = call("POST", "/sales/projects", P, token=st)
check(p["delayed"] and p["owner_id"] == uid, "지연 표시")
check([x["id"] for x in call("GET", "/sales/projects?status=delayed", token=st)] == [p["id"]], "지연 목록")
p = call("PUT", f"/sales/projects/{p['id']}", {**P, "status": "completed"}, token=st)
check(p["progress"] == 100 and not p["delayed"], "완료하면 100%")
check(call("GET", "/sales/projects?status=open", token=st) == [], "진행 중 목록에서 빠짐")
call("DELETE", f"/sales/projects/{p['id']}", token=st)
print("ALL PASSED")
