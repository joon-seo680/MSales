"""삭제 공통: 다른 자료가 쓰고 있으면 지우지 않고 이유를 알려 준다 (DB 외래키로 판정). 지우기 전 내용은 변경이력에."""
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .audit import log_change
from .models import User

IN_USE_MSG = "다른 자료에서 사용 중이라 삭제할 수 없습니다. 대신 [사용중지]를 이용하세요."


def hard_delete(db: Session, me: User, obj, entity: str, before: dict | None, in_use_msg: str = IN_USE_MSG) -> None:
    log_change(db, me, entity, obj.id, "delete", before, None)
    db.delete(obj)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, in_use_msg)
    db.commit()
