"""자동 로그아웃(화면 잠금) 시간 설정 · 마지막 로그인 기록."""
from common import call, check, login, uniq

login()
me = call("GET", "/auth/me")
check(me["idle_minutes"] == 30 and me["last_login_at"], f"기본 30분 · 마지막 로그인 기록: {me['idle_minutes']} {me['last_login_at']}")

# 설정: 관리자만, 5~480분
s = call("GET", "/users/session-settings")
check(s["idle_minutes"] == 30 and s["max_hours"] > 0, "설정 조회")
call("PUT", "/users/session-settings", {"idle_minutes": 3}, expect=422)
call("PUT", "/users/session-settings", {"idle_minutes": 481}, expect=422)
s = call("PUT", "/users/session-settings", {"idle_minutes": 15})
check(s["idle_minutes"] == 15 and call("GET", "/auth/me")["idle_minutes"] == 15, "15분으로 바꾸면 내 정보에도")

name = uniq("sess")
u = call("POST", "/users", {"username": name, "name": "세션 테스트", "role": "purchase", "password": "pw-12345678"})
check(u["last_login_at"] is None, "새 계정은 로그인 기록 없음")
tok = login(name, "pw-12345678")
call("PUT", "/users/session-settings", {"idle_minutes": 20}, token=tok, expect=403)
check(call("GET", "/auth/me", token=tok)["idle_minutes"] == 15, "일반 사용자도 잠금 시간을 받음")
login()
row = next(x for x in call("GET", "/users") if x["id"] == u["id"])
check(row["last_login_at"], "로그인하면 마지막 로그인 기록")
logs = call("GET", "/logs?entity=session_settings")
check(any(x.get("entity") == "session_settings" for x in (logs if isinstance(logs, list) else logs.get("items", []))), "설정 변경 이력")
call("PUT", "/users/session-settings", {"idle_minutes": 30})
print("ALL PASSED")
