"""보안 설정: 로그인 연속 실패 잠금, 관리자 비밀번호 재설정으로 풀림, API 문서(/docs) 꺼짐."""
import urllib.error
import urllib.request

from common import BASE, call, check, login, uniq

login()
name = uniq("lock").lower()
u = call("POST", "/users", {"username": name, "name": "잠금시험", "role": "purchase", "password": "rightpass1"})

for i in range(5):
    call("POST", "/auth/login", {"username": name, "password": f"wrongpass{i}"}, expect=401)
# 다섯 번 틀린 뒤에는 맞는 비밀번호도 막힘
r = call("POST", "/auth/login", {"username": name, "password": "rightpass1"}, expect=429)
check("분 뒤" in r["detail"], f"잠김 안내: {r['detail']}")

# 관리자가 비밀번호를 다시 정하면 풀림
call("PATCH", f"/users/{u['id']}", {"password": "newpass123"})
call("POST", "/auth/login", {"username": name, "password": "newpass123"})

# 중간에 맞히면 실패 횟수가 처음부터
for i in range(4):
    call("POST", "/auth/login", {"username": name, "password": "nope12345"}, expect=401)
call("POST", "/auth/login", {"username": name, "password": "newpass123"})
for i in range(4):
    call("POST", "/auth/login", {"username": name, "password": "nope12345"}, expect=401)
call("POST", "/auth/login", {"username": name, "password": "newpass123"})


# 없는 아이디는 그냥 실패
call("POST", "/auth/login", {"username": "no_such_user_x", "password": "whatever1"}, expect=401)

# API 문서는 운영에서 꺼짐 (화면 주소로 넘어가 index.html 이 나오거나 404)
root = BASE.rsplit("/api", 1)[0]
for path in ("/openapi.json", "/docs"):
    try:
        with urllib.request.urlopen(root + path, timeout=30) as resp:
            body = resp.read()
        check(b"swagger" not in body.lower() and b'"openapi"' not in body, f"{path} 공개 안 됨")
    except urllib.error.HTTPError as e:
        check(e.code == 404, f"{path} → {e.code}")
print("ALL PASSED")
