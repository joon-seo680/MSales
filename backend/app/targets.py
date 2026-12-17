"""첨부파일·글이 붙는 자료(TARGET_TYPES) 공통: 종류 → 표, 이름 찾기, 지울 때 처리.

sales_files·sales_posts 는 (종류, id) 로 가리키므로 DB 외래키가 지켜 주지 않는다. 그래서 여기서 대신 지킨다:
첨부파일이 있으면 자료를 지우지 못하게 막고, 글·노트·팔로우는 함께 지운다.
"""
from fastapi import HTTPException
from sqlalchemy import delete, event, func, select
from sqlalchemy.orm import Session

from .models import (Customer, Material, SalesCase, SalesContact, SalesFile, SalesFollow, SalesGroup, SalesLead, SalesNote, SalesOpportunity, SalesOrder, SalesPost,
                     SalesPostComment, SalesPostLike, SalesPostMention, SalesProject, SalesQuote)

MODELS = {"account": Customer, "contact": SalesContact, "lead": SalesLead, "opportunity": SalesOpportunity, "quote": SalesQuote,
          "order": SalesOrder, "case": SalesCase, "project": SalesProject, "product": Material, "group": SalesGroup}
LINKS = {"account": "/sales/accounts/", "contact": "/sales/contacts/", "lead": "/sales/leads/", "opportunity": "/sales/opportunities/",
         "quote": "/sales/quotes/", "order": "/sales/orders/", "case": "/sales/cases/", "project": "/sales/projects/",
         "product": "/sales/products/", "group": "/sales/chatter?group="}


def name_of(t: str, obj) -> str:
    if t == "lead":
        return f"{obj.company} {obj.name}"
    if t == "quote":
        return obj.quote_no
    if t == "order":
        return obj.order_no
    if t == "case":
        return f"{obj.case_no} {obj.subject}"
    return obj.name


def get_target(db: Session, t: str, tid: int):
    if t not in MODELS:
        raise HTTPException(400, "자료 종류를 확인하세요.")
    obj = db.get(MODELS[t], tid)
    if not obj:
        raise HTTPException(404, "연결할 자료를 찾을 수 없습니다.")
    return obj


def names(db: Session, pairs: set[tuple[str, int]]) -> dict[tuple[str, int], str]:
    """(종류, id) 여러 개의 이름을 한 번에."""
    out = {}
    for t in {t for t, _ in pairs}:
        ids = [i for k, i in pairs if k == t]
        for obj in db.scalars(select(MODELS[t]).where(MODELS[t].id.in_(ids))):
            out[(t, obj.id)] = name_of(t, obj)
    return out


def delete_posts(db: Session, t: str, tid: int) -> None:
    ids = select(SalesPost.id).where(SalesPost.target_type == t, SalesPost.target_id == tid)
    for m in (SalesPostMention, SalesPostLike, SalesPostComment):
        db.execute(delete(m).where(m.post_id.in_(ids)))
    db.execute(delete(SalesPost).where(SalesPost.target_type == t, SalesPost.target_id == tid))


@event.listens_for(Session, "before_flush")
def _on_delete(db: Session, _ctx, _instances) -> None:
    for obj in list(db.deleted):
        t = next((k for k, m in MODELS.items() if type(obj) is m), None)
        if not t:
            continue
        with db.no_autoflush:
            if db.scalar(select(func.count()).select_from(SalesFile).where(SalesFile.target_type == t, SalesFile.target_id == obj.id)):
                raise HTTPException(409, "첨부파일이 있어 삭제할 수 없습니다. 첨부파일을 먼저 지우세요.")
            delete_posts(db, t, obj.id)
            db.execute(delete(SalesNote).where(SalesNote.target_type == t, SalesNote.target_id == obj.id))
            db.execute(delete(SalesFollow).where(SalesFollow.entity == t, SalesFollow.entity_id == obj.id))
