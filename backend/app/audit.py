import json
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from .models import ChangeLog, User


def _default(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if isinstance(o, Decimal):
        return str(o)
    raise TypeError(type(o))


def snapshot(obj, fields: list[str]) -> dict:
    return {f: getattr(obj, f) for f in fields}


def log_change(
    db: Session,
    user: User | None,
    entity: str,
    entity_id: int,
    action: str,
    before: dict | None = None,
    after: dict | None = None,
    reason: str | None = None,
) -> None:
    """변경 이력 기록. update 의 경우 실제로 바뀐 필드만 남긴다."""
    if before is not None and after is not None:
        changed = [k for k in after if before.get(k) != after.get(k)]
        if not changed and action == "update":
            return
        before = {k: before.get(k) for k in changed}
        after = {k: after[k] for k in changed}
    db.add(ChangeLog(
        entity=entity,
        entity_id=entity_id,
        action=action,
        before=json.dumps(before, ensure_ascii=False, default=_default) if before is not None else None,
        after=json.dumps(after, ensure_ascii=False, default=_default) if after is not None else None,
        reason=reason,
        user_id=user.id if user else None,
    ))
