"""backend/.env 를 처음 한 번 만든다: SECRET_KEY 와 첫 관리자 비밀번호를 무작위로. 이미 있으면 건드리지 않는다.

  python tools/make_env.py
"""
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def main() -> int:
    env = HERE / ".env"
    if env.exists():
        print("backend/.env 가 이미 있습니다. 그대로 둡니다.")
        return 1
    pw = secrets.token_urlsafe(9)
    out = []
    for line in (HERE / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.startswith("SECRET_KEY="):
            line = f"SECRET_KEY={secrets.token_urlsafe(48)}"
        elif line.startswith("ADMIN_INITIAL_PASSWORD="):
            line = f"ADMIN_INITIAL_PASSWORD={pw}"
        out.append(line)
    env.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"backend/.env 를 만들었습니다. 첫 로그인: admin / {pw}  (로그인한 뒤 바꾸세요)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
