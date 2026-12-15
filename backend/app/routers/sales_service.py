"""M.SALES 4단계: 고객 문의(케이스)·영업 메일 보내기.

- 고객 문의: 접수 → 처리중 → (고객 회신 대기) → 종료(처리 결과 필수) → 필요하면 다시 열기. 번호 CS-YYYYMM-NNNN.
  처리 과정(통화·메일·메모)은 활동으로 문의에 붙인다.
- 영업 메일: M.SALES 에서 거래처·연락처·영업기회·문의·리드에 대해 메일을 보내면 '메일' 활동으로 자동 기록
  (받는 사람·참조·본문, 첨부 파일 이름). 회사 메일 설정(SMTP/Graph)을 그대로 쓴다.
"""
import base64
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import config
from ..audit import log_change
from ..clock import now_utc, today_kst
from ..database import get_db, write_lock_released
from ..deletion import hard_delete
from ..deps import PERMISSIONS, SALES_OWNER_ROLES, require
from ..mailer import send_mail
from ..models import (CASE_ORIGIN, CASE_PRIORITY, CASE_STATUS, CASE_TYPES, NON_STOCK_TYPES, Customer, Material,
                      SalesActivity, SalesCase, SalesContact, SalesLead, SalesOrder, User)
from ..numbering import monthly_no
from .sales import ActivityIn, _acts_out, _apply_act

router = APIRouter(prefix="/sales", tags=["영업 고객지원·메일"])


def _clean(v):
    return (v.strip() or None) if isinstance(v, str) else v


def _names(db: Session, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    return dict(db.execute(select(User.id, User.name).where(User.id.in_(ids))).all()) if ids else {}


def _owner_ok(db: Session, owner_id: int | None, current: int | None = None) -> None:
    if owner_id is None or owner_id == current:  # 원래 담당자(예전 관리자 담당)는 그대로 둘 수 있음
        return
    u = db.get(User, owner_id)
    if not u or not u.is_active or u.role not in SALES_OWNER_ROLES:
        raise HTTPException(400, "담당자는 역할이 영업인 사용자 중에서 고르세요.")


# ---------- 고객 문의 ----------
CASE_FIELDS = ["customer_id", "contact_id", "subject", "description", "case_type", "priority", "origin", "material_id",
               "order_id", "due_date", "owner_id"]


@router.get("/cases-meta")
def cases_meta(_: User = Depends(require("sales.read"))):
    return {"types": CASE_TYPES, "priority": CASE_PRIORITY, "status": CASE_STATUS, "origin": CASE_ORIGIN}


class CaseIn(BaseModel):
    customer_id: int
    contact_id: int | None = None
    subject: str = Field(min_length=1, max_length=200)
    description: str | None = None
    case_type: str = "inquiry"
    priority: str = "medium"
    origin: str | None = None
    material_id: int | None = None
    order_id: int | None = None
    due_date: date | None = None
    owner_id: int | None = None


def case_out(db: Session, k: SalesCase, names: dict | None = None) -> dict:
    names = names if names is not None else _names(db, [k.owner_id])
    m = k.material
    return {f: getattr(k, f) for f in CASE_FIELDS} | {
        "id": k.id, "case_no": k.case_no, "status": k.status, "status_label": CASE_STATUS.get(k.status, k.status),
        "type_label": CASE_TYPES.get(k.case_type, k.case_type), "priority_label": CASE_PRIORITY.get(k.priority, k.priority),
        "origin_label": CASE_ORIGIN.get(k.origin) if k.origin else None, "resolution": k.resolution,
        "customer_name": k.customer.name if k.customer else None, "contact_name": k.contact.name if k.contact else None,
        "contact_email": k.contact.email if k.contact else None,
        "material": {"id": m.id, "code": m.code, "name": m.name, "spec": m.spec} if m else None,
        "order_no": db.scalar(select(SalesOrder.order_no).where(SalesOrder.id == k.order_id)) if k.order_id else None,
        "owner_name": names.get(k.owner_id), "closed_at": k.closed_at, "created_at": k.created_at, "updated_at": k.updated_at,
        "overdue": k.status != "closed" and k.due_date is not None and k.due_date < today_kst(),
    }


def _get_case(db: Session, kid: int) -> SalesCase:
    k = db.get(SalesCase, kid)
    if not k:
        raise HTTPException(404, "고객 문의를 찾을 수 없습니다.")
    return k


def _apply_case(db: Session, k: SalesCase, data: CaseIn) -> None:
    if not db.get(Customer, data.customer_id):
        raise HTTPException(400, "거래처를 확인하세요.")
    if data.contact_id:
        x = db.get(SalesContact, data.contact_id)
        if not x or x.customer_id != data.customer_id:
            raise HTTPException(400, "연락처는 같은 거래처의 담당자만 고를 수 있습니다.")
    if data.case_type not in CASE_TYPES or data.priority not in CASE_PRIORITY or (data.origin and data.origin not in CASE_ORIGIN):
        raise HTTPException(400, "유형·중요도·접수 경로를 확인하세요.")
    if data.material_id:
        m = db.get(Material, data.material_id)
        if not m or m.material_type in NON_STOCK_TYPES:
            raise HTTPException(400, "관련 제품을 확인하세요.")
    if data.order_id:
        o = db.get(SalesOrder, data.order_id)
        if not o or o.customer_id != data.customer_id:
            raise HTTPException(400, "관련 수주는 같은 거래처의 것만 고를 수 있습니다.")
    _owner_ok(db, data.owner_id, k.owner_id)
    for f in CASE_FIELDS:
        setattr(k, f, _clean(getattr(data, f)))
    k.updated_at = now_utc()


@router.get("/cases")
def list_cases(q: str | None = None, status: str | None = "open", owner_id: int | None = None, customer_id: int | None = None,
               priority: str | None = None, case_type: str | None = None,
               db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """status: open(종료 아닌 것) | 각 상태 | 비우면 전체. 중요도 높은 것·기한 빠른 것 먼저."""
    stmt = select(SalesCase).join(Customer)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(SalesCase.case_no.ilike(like), SalesCase.subject.ilike(like), Customer.name.ilike(like)))
    if status == "open":
        stmt = stmt.where(SalesCase.status != "closed")
    elif status:
        stmt = stmt.where(SalesCase.status == status)
    for col, v in ((SalesCase.owner_id, owner_id), (SalesCase.customer_id, customer_id), (SalesCase.priority, priority),
                   (SalesCase.case_type, case_type)):
        if v:
            stmt = stmt.where(col == v)
    rows = db.scalars(stmt.order_by(SalesCase.created_at.desc(), SalesCase.id.desc()).limit(1000)).all()
    rank = {k: i for i, k in enumerate(CASE_PRIORITY)}
    if status == "open":
        rows = sorted(rows, key=lambda k: (rank.get(k.priority, 9), k.due_date or date.max, k.id))
    names = _names(db, [k.owner_id for k in rows])
    return [case_out(db, k, names) for k in rows]


@router.get("/cases/{kid}")
def get_case(kid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    return case_out(db, _get_case(db, kid))


@router.post("/cases")
def create_case(data: CaseIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    if data.owner_id is None and me.role in SALES_OWNER_ROLES:
        data.owner_id = me.id
    k = SalesCase(created_by=me.id, status="new")
    _apply_case(db, k, data)
    k.case_no = monthly_no(db, "CS", today_kst())
    db.add(k)
    db.flush()
    log_change(db, me, "sales_case", k.id, "create", None, {f: getattr(k, f) for f in CASE_FIELDS} | {"case_no": k.case_no})
    db.commit()
    return case_out(db, k)


@router.put("/cases/{kid}")
def update_case(kid: int, data: CaseIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    k = _get_case(db, kid)
    if k.status == "closed":
        raise HTTPException(400, "종료된 문의는 고칠 수 없습니다. [다시 열기] 후 고치세요.")
    before = {f: getattr(k, f) for f in CASE_FIELDS}
    _apply_case(db, k, data)
    log_change(db, me, "sales_case", k.id, "update", before, {f: getattr(k, f) for f in CASE_FIELDS})
    db.commit()
    return case_out(db, k)


class CaseStatusIn(BaseModel):
    status: str


@router.post("/cases/{kid}/status")
def case_status(kid: int, data: CaseStatusIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    k = _get_case(db, kid)
    if k.status == "closed":
        raise HTTPException(400, "종료된 문의입니다. [다시 열기]를 쓰세요.")
    if data.status not in CASE_STATUS or data.status == "closed":
        raise HTTPException(400, "상태를 확인하세요. 종료는 [종료]로 처리 결과와 함께 합니다.")
    if data.status != k.status:
        log_change(db, me, "sales_case", k.id, "status", {"status": k.status}, {"status": data.status})
        k.status, k.updated_at = data.status, now_utc()
        db.commit()
    return case_out(db, k)


class CloseIn(BaseModel):
    resolution: str = Field(min_length=1)


@router.post("/cases/{kid}/close")
def close_case(kid: int, data: CloseIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    k = _get_case(db, kid)
    if k.status == "closed":
        raise HTTPException(400, "이미 종료된 문의입니다.")
    log_change(db, me, "sales_case", k.id, "status", {"status": k.status}, {"status": "closed"}, data.resolution.strip()[:300])
    k.status, k.resolution, k.closed_at, k.updated_at = "closed", data.resolution.strip(), now_utc(), now_utc()
    db.commit()
    return case_out(db, k)


@router.post("/cases/{kid}/reopen")
def reopen_case(kid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    k = _get_case(db, kid)
    if k.status != "closed":
        raise HTTPException(400, "종료된 문의만 다시 열 수 있습니다.")
    log_change(db, me, "sales_case", k.id, "status", {"status": "closed"}, {"status": "working"})
    k.status, k.closed_at, k.updated_at = "working", None, now_utc()  # 처리 결과는 남겨 둠 (다시 종료할 때 고침)
    db.commit()
    return case_out(db, k)


@router.delete("/cases/{kid}")
def delete_case(kid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    k = _get_case(db, kid)
    if db.scalar(select(SalesActivity.id).where(SalesActivity.case_id == k.id).limit(1)):
        raise HTTPException(400, "처리 기록(활동)이 있는 문의는 삭제할 수 없습니다. [종료]로 처리하세요.")
    hard_delete(db, me, k, "sales_case", case_out(db, k))
    return {"ok": True}


@router.get("/cases-summary")
def cases_summary(owner_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """홈 카드: 열린 문의 건수(상태별)·기한 지남·중요도 높음."""
    stmt = select(SalesCase.status, func.count()).where(SalesCase.status != "closed").group_by(SalesCase.status)
    base = select(func.count()).select_from(SalesCase).where(SalesCase.status != "closed")
    if owner_id:
        stmt = stmt.where(SalesCase.owner_id == owner_id)
        base = base.where(SalesCase.owner_id == owner_id)
    by = dict(db.execute(stmt).all())
    return {"open": sum(by.values()), "by_status": by,
            "overdue": db.scalar(base.where(SalesCase.due_date < today_kst())) or 0,
            "high": db.scalar(base.where(SalesCase.priority == "high")) or 0}


# ---------- 영업 메일 ----------
class Attachment(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    content_b64: str


class MailIn(BaseModel):
    to: list[str] = Field(min_length=1)
    cc: list[str] = []
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    customer_id: int | None = None
    contact_id: int | None = None
    opportunity_id: int | None = None
    case_id: int | None = None
    lead_id: int | None = None
    attachments: list[Attachment] = Field(default=[], max_length=5)


MAX_ATTACH = 10 * 1024 * 1024  # 첨부 합계 10MB


def mail_ready() -> bool:
    return bool(config.MAIL_OUTBOX or config.SMTP_HOST or config.MAIL_METHOD == "graph")


def record_mail(db: Session, me: User, *, to: list[str], cc: list[str], subject: str, body: str, customer_id=None,
                contact_id=None, opportunity_id=None, case_id=None, lead_id=None, files: list[str] | None = None) -> SalesActivity:
    """보낸 메일을 '메일' 활동으로 남김 (견적 메일도 이걸 씀). 연결 확인은 활동 규칙 그대로."""
    text = body + (f"\n\n[첨부] {', '.join(files)}" if files else "")
    a = SalesActivity(created_by=me.id)
    _apply_act(db, a, ActivityIn(kind="email", subject=subject[:200], body=text, activity_date=today_kst(), customer_id=customer_id,
                                 contact_id=contact_id, opportunity_id=opportunity_id, case_id=case_id, lead_id=lead_id,
                                 owner_id=me.id if me.role in SALES_OWNER_ROLES else None, is_done=True))
    a.email_to, a.email_cc = ", ".join(to)[:500], (", ".join(cc)[:500] or None)
    db.add(a)
    db.flush()
    log_change(db, me, "sales_activity", a.id, "create", None, {"kind": "email", "subject": a.subject, "to": a.email_to})
    return a


@router.get("/mail/status")
def mail_status(me: User = Depends(require("sales.read"))):
    send_as_user = config.MAIL_METHOD == "graph" and config.GRAPH_SEND_AS_USER
    return {"ready": mail_ready(), "send_as_user": bool(send_as_user), "my_email": me.email,
            "need_my_email": bool(send_as_user and not me.email)}


@router.post("/mail")
def send_sales_mail(data: MailIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    if not mail_ready():
        raise HTTPException(400, "메일 발송 설정이 없습니다. 관리자에게 문의하세요.")
    to = list(dict.fromkeys(a.strip() for a in data.to if a.strip()))
    low = {t.lower() for t in to}
    cc = [a for a in dict.fromkeys(c.strip() for c in data.cc if c.strip()) if a.lower() not in low]
    bad = [a for a in to + cc if "@" not in a or " " in a]
    if not to or bad:
        raise HTTPException(400, f"이메일 주소를 확인하세요: {', '.join(bad) or '받는 사람 없음'}")
    if not any((data.customer_id, data.contact_id, data.opportunity_id, data.case_id, data.lead_id)):
        raise HTTPException(400, "메일을 기록할 곳(거래처·연락처·영업기회·문의·리드)을 고르세요.")
    files = []
    total = 0
    for f in data.attachments:
        try:
            raw = base64.b64decode(f.content_b64)
        except ValueError:
            raise HTTPException(400, f"첨부 파일을 읽을 수 없습니다: {f.name}")
        total += len(raw)
        files.append((raw, f.name, "application/octet-stream"))
    if total > MAX_ATTACH:
        raise HTTPException(400, "첨부 파일은 합쳐서 10MB 까지입니다.")
    send_as_user = config.MAIL_METHOD == "graph" and config.GRAPH_SEND_AS_USER
    if send_as_user and not me.email:
        raise HTTPException(400, "내 이메일이 등록되어 있지 않습니다. 사용자·권한에서 이메일을 등록한 뒤 보내세요.")
    # 보내기 전에 기록할 곳이 맞는지 먼저 확인 (메일은 나갔는데 기록이 실패하는 일 없게)
    probe = SalesActivity()
    _apply_act(db, probe, ActivityIn(kind="email", subject=data.subject, activity_date=today_kst(), customer_id=data.customer_id,
                                     contact_id=data.contact_id, opportunity_id=data.opportunity_id, case_id=data.case_id,
                                     lead_id=data.lead_id))
    err = None
    with write_lock_released(db):
        try:
            send_mail(to, cc, data.subject, data.body, None, None, reply_to=None if send_as_user else me.email,
                      sender=me.email if send_as_user else None, attachments=files or None)
        except Exception as e:  # noqa: BLE001
            err = str(e)
    if err:
        raise HTTPException(400, f"메일 발송 실패: {err}")
    a = record_mail(db, me, to=to, cc=cc, subject=data.subject, body=data.body, customer_id=data.customer_id,
                    contact_id=data.contact_id, opportunity_id=data.opportunity_id, case_id=data.case_id, lead_id=data.lead_id,
                    files=[f.name for f in data.attachments])
    db.commit()
    return _acts_out(db, [a])[0]


# 받는 사람 고르기: 거래처의 연락처 이메일
@router.get("/mail/recipients")
def recipients(customer_id: int | None = None, lead_id: int | None = None,
               db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    out = []
    if customer_id:
        out += [{"name": c.name, "email": c.email, "title": c.title, "primary": c.is_primary} for c in
                db.scalars(select(SalesContact).where(SalesContact.customer_id == customer_id, SalesContact.is_active.is_(True),
                                                      SalesContact.email.is_not(None)).order_by(SalesContact.is_primary.desc(),
                                                                                                SalesContact.name))]
        c = db.get(Customer, customer_id)
        if c and c.email and all(x["email"] != c.email for x in out):
            out.append({"name": f"{c.name} 대표", "email": c.email, "title": None, "primary": False})
    if lead_id:
        x = db.get(SalesLead, lead_id)
        if x and x.email:
            out.append({"name": x.name, "email": x.email, "title": x.title, "primary": True})
    return [r for r in out if r["email"]]

