from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..audit import log_change
from ..clock import now_utc
from ..database import get_db
from ..deps import get_current_user, permissions_for
from ..models import AppSetting, User
from ..schemas import LoginIn, MeOut, PasswordChange, TokenOut
from ..security import create_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["인증"])


IDLE_KEY = "idle_logout_minutes"
IDLE_DEFAULT = 30


def idle_minutes(db: Session) -> int:
    """자동 로그아웃(화면 잠금) 시간 — 관리자가 사용자 화면에서 바꿈. 기본 30분."""
    row = db.get(AppSetting, IDLE_KEY)
    try:
        return int(row.value) if row and row.value else IDLE_DEFAULT
    except ValueError:
        return IDLE_DEFAULT


def to_me(user: User, db: Session) -> MeOut:
    return MeOut(**{k: getattr(user, k) for k in ("id", "username", "name", "department", "email", "role", "position", "is_active", "last_login_at")},
                 permissions=permissions_for(user.role), idle_minutes=idle_minutes(db))


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == data.username))
    now = now_utc()
    if user and user.locked_until and user.locked_until > now:
        mins = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        raise HTTPException(429, f"로그인 실패가 많아 잠시 막혔습니다. {mins}분 뒤 다시 시도하거나 관리자에게 비밀번호 초기화를 요청하세요.")
    if not user or not user.is_active or not verify_password(data.password, user.password_hash):
        if user:  # 연속 실패 횟수 기록 (이 요청은 실패로 끝나므로 여기서 저장)
            user.failed_logins = (user.failed_logins or 0) + 1
            if user.failed_logins >= config.LOGIN_MAX_FAILS:
                user.locked_until, user.failed_logins = now + timedelta(minutes=config.LOGIN_LOCK_MINUTES), 0
                log_change(db, user, "user", user.id, "login_locked", None, {"minutes": config.LOGIN_LOCK_MINUTES})
            db.commit()
        raise HTTPException(401, "아이디 또는 비밀번호가 올바르지 않습니다.")
    user.last_login_at, user.failed_logins, user.locked_until = now, 0, None
    db.commit()
    return TokenOut(access_token=create_token(user.id), user=to_me(user, db))


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return to_me(user, db)


@router.post("/password")
def change_password(data: PasswordChange, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "현재 비밀번호가 올바르지 않습니다.")
    user.password_hash = hash_password(data.new_password)
    log_change(db, user, "user", user.id, "password_change")
    db.commit()
    return {"ok": True}
