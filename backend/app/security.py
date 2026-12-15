import hashlib
import hmac
import secrets
from datetime import timedelta

import jwt

from .clock import now_utc
from .config import SECRET_KEY, TOKEN_EXPIRE_HOURS

_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _ITERATIONS).hex()
    return f"pbkdf2_sha256${_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
    except ValueError:
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
    return hmac.compare_digest(check, digest)


def create_token(user_id: int) -> str:
    exp = now_utc() + timedelta(hours=TOKEN_EXPIRE_HOURS)
    return jwt.encode({"sub": str(user_id), "exp": exp}, SECRET_KEY, algorithm="HS256")


def decode_token(token: str) -> int | None:
    try:
        # 만료는 clock 의 시각으로 직접 본다 (시각을 고정한 시험에서도 같게)
        data = jwt.decode(token, SECRET_KEY, algorithms=["HS256"], options={"verify_exp": False, "require": ["exp", "sub"]})
        return int(data["sub"]) if int(data["exp"]) > now_utc().timestamp() else None
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
