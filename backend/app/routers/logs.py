from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import require
from ..models import ChangeLog, User
from ..schemas import ChangeLogOut

router = APIRouter(prefix="/logs", tags=["변경이력"])


@router.get("", response_model=list[ChangeLogOut])
def list_logs(entity: str | None = None, entity_id: int | None = None, limit: int = Query(200, le=2000),
              db: Session = Depends(get_db), _: User = Depends(require("log.read"))):
    stmt = select(ChangeLog).options(selectinload(ChangeLog.user)).order_by(ChangeLog.id.desc()).limit(limit)
    if entity:
        stmt = stmt.where(ChangeLog.entity == entity)
    if entity_id:
        stmt = stmt.where(ChangeLog.entity_id == entity_id)
    return [
        ChangeLogOut(id=l.id, entity=l.entity, entity_id=l.entity_id, action=l.action, before=l.before,
                     after=l.after, reason=l.reason, user_name=l.user.name if l.user else None,
                     created_at=l.created_at)
        for l in db.scalars(stmt).all()
    ]
