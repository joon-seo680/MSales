from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from .models import CodeSequence


def _bump(db: Session, key: str, at_least: int = 0) -> int:
    """순번을 DB 에서 한 번에 올리고 새 번호를 돌려준다 (읽고 +1 해서 저장하는 사이에 다른 요청이 끼어들 수 없음).
    at_least: 이미 쓰인 번호가 순번보다 크면 그 다음 번호부터."""
    # 아직 저장 안 된 순번 변경(ORM)이 나중에 이 값을 덮어쓰지 않도록 먼저 내보냄
    if any(isinstance(o, CodeSequence) for o in (*db.new, *db.dirty, *db.deleted)):
        db.flush()
    db.execute(text("INSERT INTO code_sequences (prefix, last_no) VALUES (:k, 0) ON CONFLICT (prefix) DO NOTHING"), {"k": key})
    no = db.execute(text("UPDATE code_sequences SET last_no = CASE WHEN last_no > :m THEN last_no ELSE :m END + 1 "
                         "WHERE prefix = :k RETURNING last_no"), {"k": key, "m": at_least}).scalar_one()
    # 세션에 읽혀 있던 순번 객체는 옛 값이므로 다시 읽게 함
    seq = db.identity_map.get(db.identity_key(CodeSequence, key))
    if seq is not None:
        db.expire(seq)
    return no


def next_no(db: Session, key: str, width: int) -> str:
    """key 별 순번 채번. 예) next_no(db, "PO-202610", 4) -> "PO-202610-0001"."""
    return f"{key}-{_bump(db, key):0{width}d}"


def monthly_no(db: Session, prefix: str, d: date) -> str:
    return next_no(db, f"{prefix}-{d:%Y%m}", 4)
