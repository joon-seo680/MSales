import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import log_change, snapshot
from ..database import get_db
from ..deletion import hard_delete
from ..deps import require
from ..models import POSITIONS, ROLES, AppSetting, User
from ..schemas import SessionSettings, UserCreate, UserOut, UserUpdate
from ..security import hash_password

router = APIRouter(prefix="/users", tags=["사용자"])

FIELDS = ["name", "department", "email", "role", "position", "is_active"]
EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")


def _clean_email(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    if not EMAIL_RE.match(v):
        raise HTTPException(400, "이메일 주소 형식이 올바르지 않습니다.")
    return v


@router.get("/roles")
def roles():
    return ROLES


@router.get("/positions")
def positions():
    return POSITIONS


@router.get("/session-settings")
def read_session_settings(db: Session = Depends(get_db), _: User = Depends(require("user.manage"))):
    from .. import config
    from .auth import idle_minutes
    return {"idle_minutes": idle_minutes(db), "max_hours": config.TOKEN_EXPIRE_HOURS}


@router.put("/session-settings")
def save_session_settings(data: SessionSettings, db: Session = Depends(get_db), me: User = Depends(require("user.manage"))):
    """자동 로그아웃(화면 잠금) 시간. 사용자가 다음에 화면을 새로 열거나 다시 로그인할 때부터 적용."""
    from .auth import IDLE_KEY, idle_minutes
    before = idle_minutes(db)
    row = db.get(AppSetting, IDLE_KEY) or AppSetting(key=IDLE_KEY)
    row.value, row.updated_by = str(data.idle_minutes), me.id
    db.add(row)
    log_change(db, me, "session_settings", 1, "update", {"idle_minutes": before}, {"idle_minutes": data.idle_minutes})
    db.commit()
    return read_session_settings(db, me)


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require("user.manage"))):
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("", response_model=UserOut)
def create_user(data: UserCreate, db: Session = Depends(get_db), me: User = Depends(require("user.manage"))):
    if data.role not in ROLES:
        raise HTTPException(400, "알 수 없는 역할입니다.")
    if data.position not in POSITIONS:
        raise HTTPException(400, "알 수 없는 직급입니다.")
    if db.scalar(select(User).where(User.username == data.username)):
        raise HTTPException(409, "이미 사용 중인 아이디입니다.")
    user = User(username=data.username, name=data.name, department=data.department,
                email=_clean_email(data.email), role=data.role, position=data.position, password_hash=hash_password(data.password))
    db.add(user)
    db.flush()
    log_change(db, me, "user", user.id, "create", after=snapshot(user, ["username", *FIELDS]))
    db.commit()
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, db: Session = Depends(get_db),
                me: User = Depends(require("user.manage"))):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "사용자를 찾을 수 없습니다.")
    if data.role is not None and data.role not in ROLES:
        raise HTTPException(400, "알 수 없는 역할입니다.")
    if data.position is not None and data.position not in POSITIONS:
        raise HTTPException(400, "알 수 없는 직급입니다.")
    if user.id == me.id and (data.is_active is False or (data.role and data.role != "admin")):
        raise HTTPException(400, "본인 계정의 관리자 권한/사용여부는 변경할 수 없습니다.")
    before = snapshot(user, FIELDS)
    for k in FIELDS:
        v = getattr(data, k)
        if k == "email":
            if v is not None:
                user.email = _clean_email(v)
        elif v is not None:
            setattr(user, k, v)
    if data.password:
        user.password_hash = hash_password(data.password)
        user.failed_logins, user.locked_until = 0, None  # 로그인 실패로 막힌 계정도 풀림
        log_change(db, me, "user", user.id, "password_reset")
    log_change(db, me, "user", user.id, "update", before, snapshot(user, FIELDS))
    db.commit()
    return user


@router.delete("/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db), me: User = Depends(require("user.manage"))):
    """작업 이력이 없는 계정만 삭제 (이력이 있으면 사용중지)."""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "사용자를 찾을 수 없습니다.")
    if user.id == me.id:
        raise HTTPException(400, "본인 계정은 삭제할 수 없습니다.")
    hard_delete(db, me, user, "user", snapshot(user, ["username", *FIELDS]),
                f"{user.name}: 등록·승인 등 작업 이력이 있어 삭제할 수 없습니다. 대신 [사용중지]로 로그인을 막으세요.")
    return {"ok": True}
