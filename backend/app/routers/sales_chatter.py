"""M.SALES 추가: 글(Chatter)·댓글·좋아요·@이름 부르기·그룹.

비공개 그룹의 글은 멤버(와 관리자)만 본다 — 목록·상세·댓글·좋아요 모두 _visible 로 거른다.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import targets
from ..audit import log_change
from ..database import get_db
from ..deps import PERMISSIONS, require
from ..models import (SalesFollow, SalesGroup, SalesGroupMember, SalesPost, SalesPostComment, SalesPostLike, SalesPostMention, User)

router = APIRouter(prefix="/sales", tags=["영업 Chatter"])
PAGE = 20


def _people(db: Session) -> list[User]:
    """글을 쓰고 부를 수 있는 사람: M.SALES 자료를 보는 사용 중 계정."""
    return db.scalars(select(User).where(User.is_active.is_(True), User.role.in_(PERMISSIONS["sales.read"])).order_by(User.name)).all()


def find_mentions(body: str, people: list[tuple[int, str]]) -> list[int]:
    """'@이름' 을 찾는다. 긴 이름부터 맞춰 '@김영희' 가 '@김영' 으로 잡히지 않게 한다."""
    out, rest = [], body
    for uid, name in sorted(people, key=lambda x: -len(x[1])):
        if name and f"@{name}" in rest:
            out.append(uid)
            rest = rest.replace(f"@{name}", " ")
    return out


def _my_groups(me: User):
    return select(SalesGroupMember.group_id).where(SalesGroupMember.user_id == me.id)


def _visible(me: User):
    """볼 수 있는 글 조건."""
    if me.role == "admin":
        return True
    hidden = select(SalesGroup.id).where(SalesGroup.is_private.is_(True), SalesGroup.id.not_in(_my_groups(me)))
    return or_(SalesPost.target_type.is_(None), SalesPost.target_type != "group",
               and_(SalesPost.target_type == "group", SalesPost.target_id.not_in(hidden)))


def _group(db: Session, me: User, gid: int) -> SalesGroup:
    g = db.get(SalesGroup, gid)
    if not g or (g.is_private and me.role != "admin" and me.id not in {m.user_id for m in g.members}):
        raise HTTPException(404, "그룹을 찾을 수 없습니다.")  # 비공개 그룹은 있다는 것도 알리지 않는다
    return g


def _post(db: Session, me: User, pid: int) -> SalesPost:
    stmt = select(SalesPost).where(SalesPost.id == pid)
    if me.role != "admin":
        stmt = stmt.where(_visible(me))
    p = db.scalar(stmt)
    if not p:
        raise HTTPException(404, "글을 찾을 수 없습니다.")
    return p


def posts_out(db: Session, me: User, rows: list[SalesPost]) -> list[dict]:
    uids = {p.created_by for p in rows} | {c.created_by for p in rows for c in p.comments}
    names = dict(db.execute(select(User.id, User.name).where(User.id.in_(uids))).all()) if uids else {}
    labels = targets.names(db, {(p.target_type, p.target_id) for p in rows if p.target_type})
    admin = me.role == "admin"
    return [{
        "id": p.id, "body": p.body, "target_type": p.target_type, "target_id": p.target_id,
        "target_name": labels.get((p.target_type, p.target_id)), "target_link": f"{targets.LINKS[p.target_type]}{p.target_id}" if p.target_type else None,
        "by": names.get(p.created_by), "created_by": p.created_by, "created_at": p.created_at, "can_delete": admin or p.created_by == me.id,
        "likes": len(p.likes), "liked": any(x.user_id == me.id for x in p.likes),
        "comments": [{"id": c.id, "body": c.body, "by": names.get(c.created_by), "created_at": c.created_at,
                      "can_delete": admin or c.created_by == me.id} for c in p.comments]} for p in rows]


def _save_mentions(db: Session, post: SalesPost, body: str, me: User, comment_id: int | None = None) -> None:
    people = _people(db)
    if post.target_type == "group":  # 비공개 그룹 글에서는 멤버만 부를 수 있다 (못 보는 글의 알림이 가지 않게)
        g = db.get(SalesGroup, post.target_id)
        if g and g.is_private:
            ok = {m.user_id for m in g.members}
            people = [u for u in people if u.id in ok]
    for uid in find_mentions(body, [(u.id, u.name) for u in people]):
        if uid != me.id:
            db.add(SalesPostMention(post_id=post.id, comment_id=comment_id, user_id=uid))


@router.get("/people")
def people(db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    return [{"id": u.id, "name": u.name} for u in _people(db)]


@router.get("/posts")
def list_posts(target_type: str | None = None, target_id: int | None = None, mine: bool = False, following: bool = False, post: int | None = None, before: int | None = None,
               db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    """글 목록 (새 글 먼저, 20개씩). before: 이 글보다 앞의 글. mine: 나를 부른 글. following: 내가 팔로우하는 계정의 글. post: 글 하나만."""
    stmt = (select(SalesPost).options(selectinload(SalesPost.comments), selectinload(SalesPost.likes)).order_by(SalesPost.id.desc()))
    if me.role != "admin":
        stmt = stmt.where(_visible(me))
    if target_type:
        if target_type == "group":
            _group(db, me, target_id or 0)
        stmt = stmt.where(SalesPost.target_type == target_type, SalesPost.target_id == target_id)
    if mine:
        stmt = stmt.where(SalesPost.id.in_(select(SalesPostMention.post_id).where(SalesPostMention.user_id == me.id)))
    if following:
        stmt = stmt.where(SalesPost.target_type == "account", SalesPost.target_id.in_(
            select(SalesFollow.entity_id).where(SalesFollow.entity == "account", SalesFollow.user_id == me.id)))
    if post:
        stmt = stmt.where(SalesPost.id == post)
    if before:
        stmt = stmt.where(SalesPost.id < before)
    rows = db.scalars(stmt.limit(PAGE + 1)).all()
    return {"rows": posts_out(db, me, rows[:PAGE]), "more": len(rows) > PAGE}


class PostIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    target_type: str | None = None
    target_id: int | None = None


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


def _body(v: str) -> str:
    v = v.strip()
    if not v:
        raise HTTPException(400, "내용을 입력하세요.")
    return v


@router.post("/posts")
def add_post(data: PostIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    if data.target_type == "group":
        g = _group(db, me, data.target_id or 0)
        if me.role != "admin" and me.id not in {m.user_id for m in g.members}:
            raise HTTPException(403, "그룹에 가입한 사람만 글을 쓸 수 있습니다.")
    elif data.target_type:
        targets.get_target(db, data.target_type, data.target_id or 0)
    p = SalesPost(body=_body(data.body), target_type=data.target_type or None, target_id=data.target_id if data.target_type else None, created_by=me.id)
    db.add(p)
    db.flush()
    _save_mentions(db, p, p.body, me)
    db.commit()
    return posts_out(db, me, [p])[0]


@router.delete("/posts/{pid}")
def delete_post(pid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    p = _post(db, me, pid)
    if p.created_by != me.id and me.role != "admin":
        raise HTTPException(403, "내가 쓴 글만 지울 수 있습니다.")
    log_change(db, me, "sales_post", p.id, "delete", {"body": p.body, "comments": len(p.comments)}, None)
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.post("/posts/{pid}/comments")
def add_comment(pid: int, data: CommentIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    p = _post(db, me, pid)
    c = SalesPostComment(post_id=p.id, body=_body(data.body), created_by=me.id)
    p.comments.append(c)
    db.flush()
    _save_mentions(db, p, c.body, me, c.id)
    db.commit()
    return posts_out(db, me, [p])[0]


@router.delete("/posts/{pid}/comments/{cid}")
def delete_comment(pid: int, cid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    p = _post(db, me, pid)
    c = next((x for x in p.comments if x.id == cid), None)
    if not c:
        raise HTTPException(404, "댓글을 찾을 수 없습니다.")
    if c.created_by != me.id and me.role != "admin":
        raise HTTPException(403, "내가 쓴 댓글만 지울 수 있습니다.")
    for m in db.scalars(select(SalesPostMention).where(SalesPostMention.comment_id == cid)):
        db.delete(m)
    db.flush()
    p.comments.remove(c)
    db.commit()
    db.refresh(p)
    return posts_out(db, me, [p])[0]


@router.post("/posts/{pid}/like")
def toggle_like(pid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    p = _post(db, me, pid)
    x = next((l for l in p.likes if l.user_id == me.id), None)
    if x:
        p.likes.remove(x)
    else:
        p.likes.append(SalesPostLike(user_id=me.id))
    db.commit()
    return posts_out(db, me, [p])[0]


# ---------- 그룹 ----------
class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    is_private: bool = False


def group_out(db: Session, me: User, g: SalesGroup, full: bool = False) -> dict:
    mine = next((m for m in g.members if m.user_id == me.id), None)
    out = {"id": g.id, "name": g.name, "description": g.description, "is_private": g.is_private, "member_count": len(g.members),
           "joined": mine is not None, "can_manage": me.role == "admin" or bool(mine and mine.is_manager)}
    if full:
        names = dict(db.execute(select(User.id, User.name).where(User.id.in_([m.user_id for m in g.members]))).all()) if g.members else {}
        out["members"] = sorted(({"id": m.user_id, "name": names.get(m.user_id), "is_manager": m.is_manager} for m in g.members),
                                key=lambda x: (not x["is_manager"], x["name"] or ""))
    return out


@router.get("/groups")
def list_groups(db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    stmt = select(SalesGroup).options(selectinload(SalesGroup.members)).order_by(SalesGroup.name)
    if me.role != "admin":
        stmt = stmt.where(or_(SalesGroup.is_private.is_(False), SalesGroup.id.in_(_my_groups(me))))
    return [group_out(db, me, g) for g in db.scalars(stmt)]


@router.get("/groups/{gid}")
def get_group(gid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    return group_out(db, me, _group(db, me, gid), full=True)


def _group_name(db: Session, name: str, gid: int = 0) -> str:
    name = _body(name)
    if db.scalar(select(SalesGroup.id).where(func.lower(SalesGroup.name) == name.lower(), SalesGroup.id != gid)):
        raise HTTPException(409, "같은 이름의 그룹이 이미 있습니다.")
    return name


@router.post("/groups")
def add_group(data: GroupIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    g = SalesGroup(name=_group_name(db, data.name), description=(data.description or "").strip() or None, is_private=data.is_private, created_by=me.id)
    g.members = [SalesGroupMember(user_id=me.id, is_manager=True)]
    db.add(g)
    db.flush()
    log_change(db, me, "sales_group", g.id, "create", None, {"name": g.name, "is_private": g.is_private})
    db.commit()
    return group_out(db, me, g, full=True)


def _managed(db: Session, me: User, gid: int) -> SalesGroup:
    g = _group(db, me, gid)
    if not group_out(db, me, g)["can_manage"]:
        raise HTTPException(403, "그룹 관리자만 할 수 있습니다.")
    return g


@router.put("/groups/{gid}")
def update_group(gid: int, data: GroupIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    g = _managed(db, me, gid)
    before = {"name": g.name, "description": g.description, "is_private": g.is_private}
    g.name, g.description, g.is_private = _group_name(db, data.name, g.id), (data.description or "").strip() or None, data.is_private
    log_change(db, me, "sales_group", g.id, "update", before, {"name": g.name, "description": g.description, "is_private": g.is_private})
    db.commit()
    return group_out(db, me, g, full=True)


@router.delete("/groups/{gid}")
def delete_group(gid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    g = _managed(db, me, gid)
    log_change(db, me, "sales_group", g.id, "delete", {"name": g.name, "members": len(g.members)}, None)
    db.delete(g)  # 그룹 글은 targets 의 before_flush 가 함께 지운다
    db.commit()
    return {"ok": True}


class MemberIn(BaseModel):
    user_id: int
    is_manager: bool = False


@router.post("/groups/{gid}/join")
def join(gid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    g = _group(db, me, gid)
    if g.is_private and me.role != "admin":
        raise HTTPException(403, "비공개 그룹은 그룹 관리자가 넣어 주어야 합니다.")
    if me.id not in {m.user_id for m in g.members}:
        g.members.append(SalesGroupMember(user_id=me.id))
        db.commit()
    return group_out(db, me, g, full=True)


def _keep_manager(g: SalesGroup) -> None:
    if not any(m.is_manager for m in g.members):
        raise HTTPException(400, "그룹 관리자가 한 명은 있어야 합니다.")


@router.post("/groups/{gid}/leave")
def leave(gid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    g = _group(db, me, gid)
    g.members = [m for m in g.members if m.user_id != me.id]
    _keep_manager(g)
    db.commit()
    return {"ok": True}


@router.put("/groups/{gid}/members")
def set_member(gid: int, data: MemberIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    g = _managed(db, me, gid)
    if data.user_id not in {u.id for u in _people(db)}:
        raise HTTPException(400, "사용자를 확인하세요.")
    m = next((x for x in g.members if x.user_id == data.user_id), None)
    if m:
        m.is_manager = data.is_manager
        _keep_manager(g)
    else:
        g.members.append(SalesGroupMember(user_id=data.user_id, is_manager=data.is_manager))
    db.commit()
    return group_out(db, me, g, full=True)


@router.delete("/groups/{gid}/members/{uid}")
def remove_member(gid: int, uid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    g = _managed(db, me, gid)
    g.members = [m for m in g.members if m.user_id != uid]
    _keep_manager(g)
    db.commit()
    return group_out(db, me, g, full=True)
