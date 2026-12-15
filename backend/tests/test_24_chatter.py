"""글·댓글·좋아요·@부르기, 비공개 그룹은 멤버만."""
from common import call, check, customer, login, uniq, user

login()
n1, n2 = uniq("김영"), None
n2 = n1 + "희"  # 앞부분이 같은 이름
u1, a = user(n1)
u2, b = user(n2)
u3, x = user(uniq("외부"))
_, acct = user("회계", "accounting")
c = customer()
ment = lambda t: [i for i in call("GET", "/sales/notifications", token=t)["items"] if i["key"].startswith("mention")]  # noqa: E731

p = call("POST", "/sales/posts", {"body": f"@{n2} 확인 부탁", "target_type": "account", "target_id": c["id"]}, token=a)
check(p["target_name"] == c["name"] and p["target_link"] == f"/sales/accounts/{c['id']}", "거래처에 붙은 글")
check(len(ment(b)) == 1 and not ment(a) and not ment(x), "긴 이름부터 찾아 한 사람만 알림")
call("POST", "/sales/posts", {"body": "  "}, token=a, expect=400)
call("POST", "/sales/posts", {"body": "x", "target_type": "account", "target_id": 999999}, token=a, expect=404)
p = call("POST", f"/sales/posts/{p['id']}/comments", {"body": f"네 @{n1}"}, token=b)
check(len(p["comments"]) == 1 and len(ment(a)) == 1, "댓글에서 부르기")
check(call("POST", f"/sales/posts/{p['id']}/like", token=b)["likes"] == 1 and call("POST", f"/sales/posts/{p['id']}/like", token=b)["likes"] == 0, "좋아요 켜고 끄기")
call("DELETE", f"/sales/posts/{p['id']}/comments/{p['comments'][0]['id']}", token=a, expect=403)
p = call("DELETE", f"/sales/posts/{p['id']}/comments/{p['comments'][0]['id']}", token=b)
check(p["comments"] == [] and not ment(a), "댓글을 지우면 알림도")
call("DELETE", f"/sales/posts/{p['id']}", token=b, expect=403)
check(len(call("GET", f"/sales/posts?target_type=account&target_id={c['id']}", token=b)["rows"]) == 1, "자료별 글")
for i in range(22):
    call("POST", "/sales/posts", {"body": f"글 {i}"}, token=a)
r = call("GET", "/sales/posts", token=b)
r2 = call("GET", f"/sales/posts?before={r['rows'][-1]['id']}", token=b)
check(len(r["rows"]) == 20 and r["more"] and len(r2["rows"]) == 3 and not r2["more"], "20개씩 이어 보기")

# 비공개 그룹
g = call("POST", "/sales/groups", {"name": uniq("비밀"), "is_private": True}, token=a)
gid = g["id"]
call("POST", "/sales/groups", {"name": g["name"].upper()}, token=a, expect=409)
gp = call("POST", "/sales/posts", {"body": f"비밀 글 @{n2}", "target_type": "group", "target_id": gid}, token=a)
check(not [i for i in ment(b) if "비밀" in i["title"] + (i.get("detail") or "")], "멤버가 아니면 불러도 알림이 가지 않음")
for path in (f"/sales/groups/{gid}", f"/sales/posts?target_type=group&target_id={gid}"):
    call("GET", path, token=b, expect=404)
check(gp["id"] not in [q["id"] for q in call("GET", "/sales/posts", token=b)["rows"]] and call("GET", f"/sales/posts?post={gp['id']}", token=b)["rows"] == [], "전체 글에도 안 보임")
call("POST", f"/sales/posts/{gp['id']}/like", token=b, expect=404)
call("POST", f"/sales/posts/{gp['id']}/comments", {"body": "x"}, token=b, expect=404)
call("POST", f"/sales/groups/{gid}/join", token=b, expect=404)
check(gid not in [q["id"] for q in call("GET", "/sales/groups", token=b)], "그룹 목록에도 없음")
call("PUT", f"/sales/groups/{gid}/members", {"user_id": u2}, token=a)
check(len(call("GET", f"/sales/posts?target_type=group&target_id={gid}", token=b)["rows"]) == 1, "멤버가 되면 보임")
call("PUT", f"/sales/groups/{gid}/members", {"user_id": u3}, token=b, expect=403)
call("POST", f"/sales/groups/{gid}/leave", token=a, expect=400)  # 마지막 관리자
call("PUT", f"/sales/groups/{gid}/members", {"user_id": u2, "is_manager": True}, token=a)
call("POST", f"/sales/groups/{gid}/leave", token=a)
call("GET", f"/sales/groups/{gid}", token=a, expect=404)
call("DELETE", f"/sales/groups/{gid}", token=b)
check(gp["id"] not in [q["id"] for q in call("GET", "/sales/posts")["rows"]], "그룹을 지우면 글도")
# 공개 그룹: 가입해야 글쓰기
o = call("POST", "/sales/groups", {"name": uniq("공개")}, token=a)
call("POST", "/sales/posts", {"body": "x", "target_type": "group", "target_id": o["id"]}, token=b, expect=403)
call("POST", f"/sales/groups/{o['id']}/join", token=b)
call("POST", "/sales/posts", {"body": "x", "target_type": "group", "target_id": o["id"]}, token=b)
call("GET", "/sales/posts", token=acct, expect=403)
print("ALL PASSED")
