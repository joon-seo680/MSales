"""M.SALES 추가: 캘린더(일정 + 할 일)와 프로젝트."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from ..audit import log_change
from ..clock import kst_day_start, now_utc, to_kst, today_kst
from ..database import get_db
from ..deletion import hard_delete
from ..deps import SALES_OWNER_ROLES, require
from ..models import PROJECT_STATUS, Customer, SalesActivity, SalesEvent, SalesOpportunity, SalesProject, User
from .sales import _clean, _names, _owner_ok

router = APIRouter(prefix="/sales", tags=["영업 캘린더·프로젝트"])


def _link(db: Session, customer_id: int | None, opportunity_id: int | None) -> int | None:
    """영업기회에 붙이면 거래처는 그 영업기회의 거래처."""
    if opportunity_id:
        o = db.get(SalesOpportunity, opportunity_id)
        if not o:
            raise HTTPException(400, "기회를 찾을 수 없습니다.")
        if customer_id and customer_id != o.customer_id:
            raise HTTPException(400, "기회의 계정과 다른 계정입니다.")
        return o.customer_id
    if customer_id and not db.get(Customer, customer_id):
        raise HTTPException(400, "계정을 확인하세요.")
    return customer_id


# ---------- 일정 ----------
class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    location: str | None = Field(default=None, max_length=200)
    all_day: bool = False
    # 종일 일정은 한국 날짜로, 아니면 시간대가 붙은 시각으로 받는다
    start_date: date | None = None
    end_date: date | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    customer_id: int | None = None
    opportunity_id: int | None = None
    owner_id: int | None = None


def event_out(e: SalesEvent, names: dict) -> dict:
    s, t = to_kst(e.start_at), to_kst(e.end_at)
    # 종일·자정에 끝나는 일정은 끝 날짜를 전날로 (끝 시각은 '그 시각 전까지')
    last = (t - timedelta(microseconds=1)).date() if t > s else t.date()
    return {"id": e.id, "title": e.title, "description": e.description, "location": e.location, "start_at": e.start_at, "end_at": e.end_at,
            "all_day": e.all_day, "start_date": s.date(), "end_date": last, "customer_id": e.customer_id,
            "customer_name": e.customer.name if e.customer else None, "opportunity_id": e.opportunity_id,
            "opportunity_name": e.opportunity.name if e.opportunity else None, "owner_id": e.owner_id, "owner_name": names.get(e.owner_id)}


def _apply_event(db: Session, e: SalesEvent, data: EventIn) -> None:
    _owner_ok(db, data.owner_id, e.owner_id)
    if data.all_day:
        if not data.start_date:
            raise HTTPException(400, "날짜를 넣으세요.")
        end = data.end_date or data.start_date
        if end < data.start_date:
            raise HTTPException(400, "끝 날짜는 시작 날짜 이후여야 합니다.")
        e.start_at, e.end_at = kst_day_start(data.start_date), kst_day_start(end + timedelta(days=1))
    else:
        if not data.start_at or not data.end_at:
            raise HTTPException(400, "시작과 끝 시각을 넣으세요.")
        if data.start_at.tzinfo is None or data.end_at.tzinfo is None:
            raise HTTPException(400, "시각에 시간대가 없습니다.")
        if data.end_at <= data.start_at:
            raise HTTPException(400, "끝 시각은 시작 시각보다 뒤여야 합니다.")
        e.start_at, e.end_at = data.start_at, data.end_at
    e.customer_id = _link(db, data.customer_id, data.opportunity_id)
    for f in ("title", "description", "location", "all_day", "opportunity_id", "owner_id"):
        setattr(e, f, _clean(getattr(data, f)))


def _event(db: Session, eid: int) -> SalesEvent:
    e = db.get(SalesEvent, eid)
    if not e:
        raise HTTPException(404, "일정을 찾을 수 없습니다.")
    return e


@router.get("/calendar")
def calendar(date_from: date, date_to: date, owner_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """기간(한국 날짜, 양 끝 포함)에 걸친 일정과 그 기간이 마감인 할 일."""
    if not 0 <= (date_to - date_from).days <= 100:
        raise HTTPException(400, "기간을 확인하세요 (100일까지).")
    t0, t1 = kst_day_start(date_from), kst_day_start(date_to + timedelta(days=1))
    ev = (select(SalesEvent).options(joinedload(SalesEvent.customer), joinedload(SalesEvent.opportunity))
          .where(SalesEvent.start_at < t1, SalesEvent.end_at > t0).order_by(SalesEvent.start_at, SalesEvent.id))
    tk = (select(SalesActivity, Customer.name).outerjoin(Customer, Customer.id == SalesActivity.customer_id)
          .where(SalesActivity.kind == "task", SalesActivity.activity_date >= date_from, SalesActivity.activity_date <= date_to)
          .order_by(SalesActivity.activity_date, SalesActivity.id))
    if owner_id:
        ev, tk = ev.where(SalesEvent.owner_id == owner_id), tk.where(SalesActivity.owner_id == owner_id)
    events, tasks = db.scalars(ev).all(), db.execute(tk.limit(2000)).all()
    names = _names(db, [e.owner_id for e in events] + [a.owner_id for a, _ in tasks])
    today = today_kst()
    return {"events": [event_out(e, names) for e in events],
            "tasks": [{"id": a.id, "subject": a.subject, "date": a.activity_date, "is_done": a.is_done,
                       "overdue": not a.is_done and a.activity_date < today, "customer_id": a.customer_id, "customer_name": c,
                       "opportunity_id": a.opportunity_id, "lead_id": a.lead_id, "case_id": a.case_id, "owner_id": a.owner_id,
                       "owner_name": names.get(a.owner_id)} for a, c in tasks]}


@router.get("/events")
def list_events(customer_id: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """계정 하나의 모든 일정 (계정 상세의 활동 기록). 새 것부터."""
    rows = db.scalars(select(SalesEvent).options(joinedload(SalesEvent.customer), joinedload(SalesEvent.opportunity))
                      .where(SalesEvent.customer_id == customer_id).order_by(SalesEvent.start_at.desc(), SalesEvent.id.desc()).limit(500)).all()
    names = _names(db, [e.owner_id for e in rows])
    return [event_out(e, names) for e in rows]


@router.post("/events")
def add_event(data: EventIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    if data.owner_id is None and me.role in SALES_OWNER_ROLES:
        data.owner_id = me.id
    e = SalesEvent(created_by=me.id)
    _apply_event(db, e, data)
    db.add(e)
    db.flush()
    out = event_out(e, _names(db, [e.owner_id]))
    log_change(db, me, "sales_event", e.id, "create", None, out)
    db.commit()
    return out


@router.put("/events/{eid}")
def update_event(eid: int, data: EventIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    e = _event(db, eid)
    before = event_out(e, {})
    _apply_event(db, e, data)
    db.flush()
    db.refresh(e)
    log_change(db, me, "sales_event", e.id, "update", before, event_out(e, {}))
    db.commit()
    return event_out(e, _names(db, [e.owner_id]))


@router.delete("/events/{eid}")
def delete_event(eid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    e = _event(db, eid)
    hard_delete(db, me, e, "sales_event", event_out(e, {}))
    return {"ok": True}


# ---------- 프로젝트 ----------
P_FIELDS = ["name", "status", "start_date", "end_date", "progress", "description", "customer_id", "opportunity_id", "owner_id"]


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    status: str = "planning"
    start_date: date | None = None
    end_date: date | None = None
    progress: int = Field(default=0, ge=0, le=100)
    description: str | None = None
    customer_id: int | None = None
    opportunity_id: int | None = None
    owner_id: int | None = None


def project_out(p: SalesProject, names: dict) -> dict:
    return {f: getattr(p, f) for f in P_FIELDS} | {
        "id": p.id, "status_label": PROJECT_STATUS.get(p.status, p.status), "customer_name": p.customer.name if p.customer else None,
        "opportunity_name": p.opportunity.name if p.opportunity else None, "owner_name": names.get(p.owner_id), "created_at": p.created_at,
        "updated_at": p.updated_at,
        "delayed": p.status not in ("completed", "cancelled") and p.end_date is not None and p.end_date < today_kst()}


def _apply_project(db: Session, p: SalesProject, data: ProjectIn) -> None:
    if data.status not in PROJECT_STATUS:
        raise HTTPException(400, "프로젝트 상태를 확인하세요.")
    if data.start_date and data.end_date and data.end_date < data.start_date:
        raise HTTPException(400, "종료일은 시작일 이후여야 합니다.")
    _owner_ok(db, data.owner_id, p.owner_id)
    for f in P_FIELDS:
        setattr(p, f, _clean(getattr(data, f)))
    p.customer_id = _link(db, data.customer_id, data.opportunity_id)
    if p.status == "completed":
        p.progress = 100


def _project(db: Session, pid: int) -> SalesProject:
    p = db.get(SalesProject, pid)
    if not p:
        raise HTTPException(404, "프로젝트를 찾을 수 없습니다.")
    return p


@router.get("/projects")
def list_projects(q: str | None = None, status: str | None = None, owner_id: int | None = None, customer_id: int | None = None,
                  db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """status: 상태 값 | open(완료·취소 빼고) | delayed(종료일 지남)."""
    P = SalesProject
    stmt = (select(P).outerjoin(Customer, Customer.id == P.customer_id).options(joinedload(P.customer), joinedload(P.opportunity))
            .order_by(P.end_date.is_(None), P.end_date, P.id))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(P.name.ilike(like), Customer.name.ilike(like)))
    if status in ("open", "delayed"):
        stmt = stmt.where(P.status.not_in(("completed", "cancelled")))
        if status == "delayed":
            stmt = stmt.where(P.end_date < today_kst())
    elif status:
        stmt = stmt.where(P.status == status)
    if owner_id:
        stmt = stmt.where(P.owner_id == owner_id)
    if customer_id:
        stmt = stmt.where(P.customer_id == customer_id)
    rows = db.scalars(stmt).all()
    names = _names(db, [p.owner_id for p in rows])
    return [project_out(p, names) for p in rows]


@router.get("/projects/{pid}")
def get_project(pid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    p = _project(db, pid)
    return project_out(p, _names(db, [p.owner_id]))


@router.post("/projects")
def add_project(data: ProjectIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    if data.owner_id is None and me.role in SALES_OWNER_ROLES:
        data.owner_id = me.id
    p = SalesProject(created_by=me.id)
    _apply_project(db, p, data)
    db.add(p)
    db.flush()
    log_change(db, me, "sales_project", p.id, "create", None, project_out(p, {}))
    db.commit()
    return project_out(p, _names(db, [p.owner_id]))


@router.put("/projects/{pid}")
def update_project(pid: int, data: ProjectIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    p = _project(db, pid)
    before = project_out(p, {})
    _apply_project(db, p, data)
    p.updated_at = now_utc()
    db.flush()
    db.refresh(p)
    log_change(db, me, "sales_project", p.id, "update", before, project_out(p, {}))
    db.commit()
    return project_out(p, _names(db, [p.owner_id]))


@router.delete("/projects/{pid}")
def delete_project(pid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    p = _project(db, pid)
    hard_delete(db, me, p, "sales_project", project_out(p, {}))
    return {"ok": True}
