"""M.SALES 3단계: 리드(잠재고객)·영업 목표·매출 예측·보고서.

- 리드: 신규 → 접촉중 → 적격 → [전환] 거래처(기존 또는 새로)·연락처·영업기회. 부적격은 사유 필수.
- 목표: 담당자별(비우면 팀) 월 수주 목표, 통화별. 실적 = 그 달 마감(수주)한 영업기회 금액 (같은 통화, 환산 안 함).
- 예측: 진행 중 영업기회를 단계로 나눠 마감 예정 월별로 합산
    수주(closed) · 확정(commit = 협상) · 유력(best case = 견적+협상) · 전체 파이프라인 · 가중(금액×확률)
- 보고서: 영업기회·수주·활동을 담당자·단계·월·계정·경로·제품 등으로 묶어 집계, 엑셀 내려받기.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from openpyxl import Workbook
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from .. import countries, excel
from ..audit import log_change
from ..clock import now_utc, today_kst
from ..database import get_db
from ..deletion import hard_delete
from ..deps import PERMISSIONS, SALES_OWNER_ROLES, require
from ..models import (ACCOUNT_RATINGS, ACTIVITY_KINDS, CURRENCIES, LEAD_STATUS, OPP_CLOSED, OPP_STAGES, Customer,
                      SalesAccount, SalesActivity, SalesContact, SalesLead, SalesOpportunity, SalesOrder, SalesRecentView,
                      SalesTarget, SalesforceImport, User)
from .customers import CustomerIn, _apply as apply_customer, to_out as customer_out
from .sales import DIVISION_LINE, sf_owners, touch_recent

router = APIRouter(prefix="/sales", tags=["영업 관리·분석"])

# 예측 구분 (단계 → 구분)
FORECAST = {"prospecting": "pipeline", "proposal": "pipeline", "quote": "best_case", "negotiation": "commit", "won": "closed"}
FORECAST_LABEL = {"closed": "수주", "commit": "확정", "best_case": "유력", "pipeline": "파이프라인"}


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


def _sales_users(db: Session) -> list[User]:
    return db.scalars(select(User).where(User.is_active.is_(True), User.role.in_(SALES_OWNER_ROLES))
                      .order_by(User.name)).all()


def _cur(v: str | None) -> str:
    c = (v or "KRW").upper()
    if c not in CURRENCIES:
        raise HTTPException(400, f"통화는 {', '.join(CURRENCIES)} 중 하나입니다.")
    return c


# ---------- 리드 ----------
LEAD_FIELDS = ["name", "company", "title", "phone", "mobile", "email", "source", "industry", "rating", "is_foreign", "country",
               "description", "owner_id"]


class LeadIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    company: str = Field(min_length=1, max_length=200)
    title: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    mobile: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=200)
    source: str | None = Field(default=None, max_length=50)
    industry: str | None = Field(default=None, max_length=100)
    rating: str | None = None
    is_foreign: bool = False
    country: str | None = Field(default=None, max_length=100)
    description: str | None = None
    owner_id: int | None = None


def lead_out(db: Session, x: SalesLead) -> dict:
    out = {f: getattr(x, f) for f in LEAD_FIELDS} | {
        "id": x.id, "status": x.status, "status_label": LEAD_STATUS.get(x.status, x.status),
        "unqualified_reason": x.unqualified_reason, "is_unread": x.is_unread,
        "sf_owner_name": sf_owners(db, "Lead", [x]).get(x.id), "owner_name": _names(db, [x.owner_id]).get(x.owner_id),
        "converted_at": x.converted_at, "converted_customer_id": x.converted_customer_id,
        "converted_contact_id": x.converted_contact_id, "converted_opportunity_id": x.converted_opportunity_id,
        "created_at": x.created_at, "updated_at": x.updated_at}
    if x.converted_customer_id:
        out["converted_customer_name"] = db.scalar(select(Customer.name).where(Customer.id == x.converted_customer_id))
    if x.converted_opportunity_id:
        out["converted_opportunity_name"] = db.scalar(select(SalesOpportunity.name)
                                                      .where(SalesOpportunity.id == x.converted_opportunity_id))
    return out


def _get_lead(db: Session, lid: int) -> SalesLead:
    x = db.get(SalesLead, lid)
    if not x:
        raise HTTPException(404, "리드를 찾을 수 없습니다.")
    return x


def _apply_lead(db: Session, x: SalesLead, data: LeadIn, me: User) -> None:
    if data.rating and data.rating not in ACCOUNT_RATINGS:
        raise HTTPException(400, "등급을 확인하세요.")
    if data.email and "@" not in data.email:
        raise HTTPException(400, "이메일 주소를 확인하세요.")
    _owner_ok(db, data.owner_id, x.owner_id)
    if data.owner_id != x.owner_id:  # 남에게 맡기면 그 사람이 열어 볼 때까지 '읽지 않음'
        x.is_unread = data.owner_id is not None and data.owner_id != me.id
    for f in LEAD_FIELDS:
        setattr(x, f, _clean(getattr(data, f)))
    x.country = countries.normalize(x.country)
    x.updated_at = now_utc()


@router.get("/leads")
def list_leads(q: str | None = None, status: str | None = "open", owner_id: int | None = None, source: str | None = None,
               view: str | None = None, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    """status: open(신규·접촉중·적격) | 각 상태 | all 전체 (화면은 빈 값을 보내지 않으므로 all 을 쓴다).
    view: recent(내가 최근에 연 리드, 최근 순) | unread(내가 담당인데 아직 안 연 진행 중 리드)."""
    stmt = select(SalesLead).order_by(SalesLead.created_at.desc(), SalesLead.id.desc())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(SalesLead.name.ilike(like), SalesLead.company.ilike(like), SalesLead.email.ilike(like),
                              SalesLead.phone.ilike(like), SalesLead.mobile.ilike(like)))
    if view == "recent":
        V = SalesRecentView
        stmt = stmt.join(V, (V.entity == "lead") & (V.entity_id == SalesLead.id) & (V.user_id == me.id)) \
            .order_by(None).order_by(V.viewed_at.desc(), V.id.desc())
    elif view == "unread":
        stmt = stmt.where(SalesLead.owner_id == me.id, SalesLead.is_unread.is_(True))
    elif view:
        raise HTTPException(400, "알 수 없는 목록입니다.")
    if status == "open":
        stmt = stmt.where(SalesLead.status.in_(("new", "working", "qualified")))
    elif status and status != "all":
        stmt = stmt.where(SalesLead.status == status)
    if owner_id:
        stmt = stmt.where(SalesLead.owner_id == owner_id)
    if source:
        stmt = stmt.where(SalesLead.source == source)
    rows = db.scalars(stmt.limit(5000)).all()
    names, sf = _names(db, [x.owner_id for x in rows]), sf_owners(db, "Lead", rows)
    return [{f: getattr(x, f) for f in LEAD_FIELDS} | {
        "id": x.id, "status": x.status, "status_label": LEAD_STATUS.get(x.status, x.status), "owner_name": names.get(x.owner_id),
        "country_terms": countries.terms(x.country), "sf_owner_name": sf.get(x.id), "is_unread": x.is_unread, "created_at": x.created_at, "updated_at": x.updated_at,
        "converted_customer_id": x.converted_customer_id} for x in rows]


@router.get("/leads/{lid}")
def get_lead(lid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    return lead_out(db, _get_lead(db, lid))


@router.post("/leads/{lid}/viewed")
def lead_viewed(lid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    """상세를 열었음: 내 '최근 조회 항목'에 넣고, 소유자 본인이면 '읽지 않음'을 푼다 (최종 수정 일자는 그대로)."""
    x = _get_lead(db, lid)
    touch_recent(db, me, "lead", lid)
    if x.owner_id == me.id:
        x.is_unread = False
    db.commit()
    return {"is_unread": x.is_unread}


@router.get("/leads/{lid}/matches")
def lead_matches(lid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """전환 전에 이미 있는 거래처·연락처 찾기 (회사명 일부·이메일)."""
    x = _get_lead(db, lid)
    word = x.company.replace("(주)", "").replace("주식회사", "").replace("㈜", "").strip()
    custs = db.scalars(select(Customer).where(or_(Customer.name.ilike(f"%{word}%"), Customer.legal_name.ilike(f"%{word}%")))
                       .order_by(Customer.name).limit(10)).all() if word else []
    contacts = db.scalars(select(SalesContact).where(SalesContact.email.ilike(x.email)).limit(10)).all() if x.email else []
    return {"customers": [{"id": c.id, "name": c.name, "is_foreign": c.is_foreign, "is_active": c.is_active} for c in custs],
            "contacts": [{"id": c.id, "name": c.name, "email": c.email, "customer_id": c.customer_id,
                          "customer_name": c.customer.name} for c in contacts]}


@router.post("/leads")
def create_lead(data: LeadIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    if data.owner_id is None and me.role in SALES_OWNER_ROLES:
        data.owner_id = me.id
    x = SalesLead(created_by=me.id, status="new")
    _apply_lead(db, x, data, me)
    db.add(x)
    db.flush()
    log_change(db, me, "sales_lead", x.id, "create", None, {f: getattr(x, f) for f in LEAD_FIELDS})
    db.commit()
    return lead_out(db, x)


def _not_converted(x: SalesLead) -> None:
    if x.status == "converted":
        raise HTTPException(400, "전환된 리드는 고칠 수 없습니다. 계정·연락처에서 고치세요.")


@router.put("/leads/{lid}")
def update_lead(lid: int, data: LeadIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_lead(db, lid)
    _not_converted(x)
    before = {f: getattr(x, f) for f in LEAD_FIELDS}
    _apply_lead(db, x, data, me)
    log_change(db, me, "sales_lead", x.id, "update", before, {f: getattr(x, f) for f in LEAD_FIELDS})
    db.commit()
    return lead_out(db, x)


class LeadStatusIn(BaseModel):
    status: str
    reason: str | None = Field(default=None, max_length=300)


@router.post("/leads/{lid}/status")
def lead_status(lid: int, data: LeadStatusIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_lead(db, lid)
    _not_converted(x)
    if data.status not in LEAD_STATUS or data.status == "converted":
        raise HTTPException(400, "상태를 확인하세요. 전환은 [전환]으로 합니다.")
    reason = _clean(data.reason)
    if data.status == "unqualified" and not reason:
        raise HTTPException(400, "부적격 사유를 입력하세요.")
    log_change(db, me, "sales_lead", x.id, "status", {"status": x.status}, {"status": data.status}, reason)
    x.status, x.unqualified_reason, x.updated_at = data.status, reason if data.status == "unqualified" else None, now_utc()
    db.commit()
    return lead_out(db, x)


@router.delete("/leads/{lid}")
def delete_lead(lid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_lead(db, lid)
    _not_converted(x)
    if db.scalar(select(SalesActivity.id).where(SalesActivity.lead_id == x.id).limit(1)):
        raise HTTPException(400, "활동 기록이 있는 리드는 삭제할 수 없습니다. 부적격으로 처리하세요.")
    db.execute(delete(SalesRecentView).where(SalesRecentView.entity == "lead", SalesRecentView.entity_id == x.id))
    hard_delete(db, me, x, "sales_lead", lead_out(db, x))
    return {"ok": True}


class ConvertIn(BaseModel):
    customer_id: int | None = None  # 기존 거래처에 붙이기. 비우면 새 거래처
    customer: CustomerIn | None = None  # 새 거래처 기본정보 (비우면 리드의 회사명·해외 여부·전화·이메일)
    opportunity_name: str | None = Field(default=None, max_length=200)  # 비우면 영업기회 안 만듦
    amount: Decimal = Field(default=Decimal(0), ge=0)
    currency: str = "KRW"
    close_date: date | None = None


@router.post("/leads/{lid}/convert")
def convert_lead(lid: int, data: ConvertIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """리드 → 거래처(기존/새로) + 연락처 + 영업기회(선택). 리드의 활동은 거래처·연락처로 옮긴다."""
    x = _get_lead(db, lid)
    _not_converted(x)
    if x.status == "unqualified":
        raise HTTPException(400, "부적격 리드는 전환할 수 없습니다. 먼저 상태를 바꾸세요.")
    owner = x.owner_id if x.owner_id else (me.id if me.role in SALES_OWNER_ROLES else None)
    if data.customer_id:
        c = db.get(Customer, data.customer_id)
        if not c:
            raise HTTPException(400, "계정을 확인하세요.")
        new_customer = False
    else:
        info = data.customer or CustomerIn(name=x.company, is_foreign=x.is_foreign, phone=x.phone, email=x.email,
                                           country=x.country if x.is_foreign else None, currency="USD" if x.is_foreign else "KRW")
        c = Customer()
        apply_customer(db, c, info)
        db.add(c)
        db.flush()
        new_customer = True
        db.add(SalesAccount(customer_id=c.id, owner_id=owner, account_type="prospect", rating=x.rating, industry=x.industry,
                            description=x.description, updated_at=now_utc()))
        log_change(db, me, "customer", c.id, "create", None, customer_out(c), reason=f"M.SALES 리드 전환 ({x.company})")
    contact = SalesContact(customer_id=c.id, name=x.name, title=x.title, phone=x.phone, mobile=x.mobile, email=x.email,
                           owner_id=owner, created_by=me.id,
                           is_primary=new_customer, note=f"리드에서 전환 ({today_kst()})")
    db.add(contact)
    db.flush()
    log_change(db, me, "sales_contact", contact.id, "create", None, {"name": contact.name, "customer": c.name}, "리드 전환")
    opp = None
    if _clean(data.opportunity_name):
        opp = SalesOpportunity(name=data.opportunity_name.strip(), customer_id=c.id, contact_id=contact.id, stage="prospecting",
                               probability=OPP_STAGES["prospecting"][1], amount=data.amount, currency=_cur(data.currency),
                               close_date=data.close_date or today_kst().replace(day=28), source=x.source, owner_id=owner,
                               created_by=me.id)
        db.add(opp)
        db.flush()
        log_change(db, me, "sales_opportunity", opp.id, "create", None, {"name": opp.name, "customer": c.name}, "리드 전환")
    for a in db.scalars(select(SalesActivity).where(SalesActivity.lead_id == x.id)):
        a.customer_id, a.contact_id = c.id, contact.id
    x.status, x.converted_at, x.updated_at = "converted", now_utc(), now_utc()
    x.converted_customer_id, x.converted_contact_id, x.converted_opportunity_id = c.id, contact.id, opp.id if opp else None
    log_change(db, me, "sales_lead", x.id, "convert", None,
               {"customer": c.name, "new_customer": new_customer, "contact_id": contact.id, "opportunity_id": opp.id if opp else None})
    db.commit()
    return lead_out(db, x)


# ---------- 목표 ----------
def _won(db: Session, year: int, currency: str) -> dict[tuple, Decimal]:
    """(owner_id, month) → 수주 금액. owner_id None 키는 담당자 없는 건."""
    O = SalesOpportunity
    rows = db.execute(select(O.owner_id, O.close_date, O.amount).where(
        O.stage == "won", O.currency == currency, O.close_date >= date(year, 1, 1), O.close_date <= date(year, 12, 31)))
    out: dict[tuple, Decimal] = defaultdict(Decimal)
    for owner, d, amt in rows:
        out[(owner, d.month)] += amt or 0
    return out


@router.get("/targets")
def get_targets(year: int, currency: str = "KRW", db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    cur = _cur(currency)
    targets = {(t.owner_id, t.month): float(t.amount) for t in
               db.scalars(select(SalesTarget).where(SalesTarget.year == year, SalesTarget.currency == cur))}
    won = _won(db, year, cur)
    users = _sales_users(db)
    ids = [u.id for u in users]
    # 목표·실적이 있는데 지금은 사용중지된 담당자도 보여 줌
    extra = {o for o, _ in list(targets) + list(won) if o and o not in ids}
    people = [(u.id, u.name) for u in users] + sorted(_names(db, extra).items(), key=lambda t: t[1])
    rows = []
    for oid, name in people:
        rows.append({"owner_id": oid, "owner_name": name, "targets": [targets.get((oid, m), 0) for m in range(1, 13)],
                     "actual": [float(won.get((oid, m), 0)) for m in range(1, 13)]})
    team_actual = [float(sum(v for (o, m), v in won.items() if m == mm)) for mm in range(1, 13)]
    team = {"owner_id": None, "owner_name": "팀 전체", "targets": [targets.get((None, m), 0) for m in range(1, 13)],
            "actual": team_actual, "unassigned_actual": [float(won.get((None, m), 0)) for m in range(1, 13)]}
    return {"year": year, "currency": cur, "team": team, "rows": rows}


class TargetRow(BaseModel):
    owner_id: int | None = None
    months: list[Decimal] = Field(min_length=12, max_length=12)


class TargetsIn(BaseModel):
    year: int = Field(ge=2000, le=2100)
    currency: str = "KRW"
    rows: list[TargetRow]


@router.put("/targets")
def save_targets(data: TargetsIn, db: Session = Depends(get_db), me: User = Depends(require("sales.manage"))):
    cur = _cur(data.currency)
    have = {(t.owner_id, t.month): t for t in
            db.scalars(select(SalesTarget).where(SalesTarget.year == data.year, SalesTarget.currency == cur))}
    changes = []
    for r in data.rows:
        if r.owner_id is not None and not db.get(User, r.owner_id):
            raise HTTPException(400, "담당자를 확인하세요.")
        for m, amt in enumerate(r.months, 1):
            if amt < 0:
                raise HTTPException(400, "목표는 0 이상입니다.")
            t = have.get((r.owner_id, m))
            old = float(t.amount) if t else 0
            if float(amt) == old:
                continue
            changes.append({"owner_id": r.owner_id, "month": m, "before": old, "after": float(amt)})
            if not amt and t:
                db.delete(t)
            elif t:
                t.amount, t.updated_by, t.updated_at = amt, me.id, now_utc()
            else:
                db.add(SalesTarget(owner_id=r.owner_id, year=data.year, month=m, currency=cur, amount=amt,
                                   updated_by=me.id, updated_at=now_utc()))
    if changes:
        log_change(db, me, "sales_target", data.year, "update", None, {"currency": cur, "changes": changes})
    db.commit()
    return {"changed": len(changes)}


# ---------- 예측 ----------
def _months(start: date, n: int) -> list[tuple[int, int]]:
    y, m = start.year, start.month
    out = []
    for _ in range(n):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


@router.get("/forecast")
def forecast(months: int = 3, currency: str = "KRW", owner_id: int | None = None,
             db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """이번 달부터 months 개월. 진행 중이면서 마감 예정일이 지난 건은 따로 (overdue)."""
    cur = _cur(currency)
    today = today_kst()
    span = _months(today.replace(day=1), max(1, min(months, 12)))
    first = date(*span[0], 1)
    ly, lm = span[-1]
    last = date(ly + (lm == 12), lm % 12 + 1, 1)
    O = SalesOpportunity
    stmt = select(O).where(O.currency == cur, O.stage != "lost",
                           or_(O.close_date >= first, O.stage.not_in(OPP_CLOSED)), O.close_date < last)
    if owner_id:
        stmt = stmt.where(O.owner_id == owner_id)
    opps = db.scalars(stmt).all()
    tq = select(SalesTarget).where(SalesTarget.currency == cur, SalesTarget.owner_id == owner_id if owner_id
                                   else SalesTarget.owner_id.is_(None))
    targets = {(t.year, t.month): float(t.amount) for t in db.scalars(tq)}
    if not owner_id and not targets:  # 팀 목표가 없으면 담당자 목표 합
        for t in db.scalars(select(SalesTarget).where(SalesTarget.currency == cur, SalesTarget.owner_id.is_not(None))):
            targets[(t.year, t.month)] = targets.get((t.year, t.month), 0) + float(t.amount)
    blank = lambda: {"closed": 0.0, "commit": 0.0, "best_case": 0.0, "pipeline": 0.0, "weighted": 0.0, "count": 0}  # noqa: E731
    by_month = {k: blank() for k in span}
    overdue = blank()
    by_owner: dict = defaultdict(blank)
    for o in opps:
        amt = float(o.amount or 0)
        cat = FORECAST[o.stage]
        late = o.stage not in OPP_CLOSED and o.close_date < today
        cell = overdue if late else by_month.get((o.close_date.year, o.close_date.month))
        if cell is None:
            continue
        for c in (cell, by_owner[o.owner_id]):
            c["count"] += 1
            if cat == "closed":
                c["closed"] += amt
                c["weighted"] += amt
                continue
            c["pipeline"] += amt
            c["weighted"] += amt * o.probability / 100
            if cat in ("commit", "best_case"):
                c["best_case"] += amt
            if cat == "commit":
                c["commit"] += amt
    names = _names(db, by_owner)
    return {
        "currency": cur, "categories": FORECAST_LABEL,
        "stage_category": {k: FORECAST[k] for k in OPP_STAGES if k != "lost"},
        "months": [{"year": y, "month": m, "target": targets.get((y, m), 0), **by_month[(y, m)]} for y, m in span],
        "overdue": overdue,
        "owners": sorted([{"owner_id": k, "owner_name": names.get(k, "(담당 없음)"), **v} for k, v in by_owner.items()],
                         key=lambda r: -r["weighted"]),
    }


# ---------- 보고서 ----------
OPP_GROUPS = {"owner": "담당자", "stage": "단계", "month": "마감월", "account": "계정", "source": "경로", "product": "제품"}
ORDER_GROUPS = {"month": "수주월", "account": "계정", "owner": "담당자", "product": "제품"}
ACT_GROUPS = {"owner": "담당자", "account": "계정", "month": "월", "kind": "종류"}
NO_OWNER = "(담당 없음)"


def _period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = today_kst()
    a = date_from or date(today.year, 1, 1)
    b = date_to or date(today.year, 12, 31)
    if b < a:
        raise HTTPException(400, "기간을 확인하세요.")
    return a, b


def _add(d: dict, cur: str, v) -> None:
    d[cur] = d.get(cur, 0) + float(v or 0)


def _divisions(db: Session) -> dict[int, str]:
    """계정 id → 사업부. 이관할 때 영업정보 설명에 적은 '사업부: X' 줄에서 읽는다."""
    rows = db.execute(select(SalesAccount.customer_id, SalesAccount.description).where(SalesAccount.description.contains("사업부:")))
    return {i: m[1] for i, d in rows if (m := DIVISION_LINE.search(d))}


def _only_accounts(db: Session, stmt, col, customer_id: int | None, division: str | None):
    """보고서 조건: 계정 하나 또는 사업부."""
    if customer_id:
        stmt = stmt.where(col == customer_id)
    if division:
        stmt = stmt.where(col.in_([i for i, d in _divisions(db).items() if d == division]))
    return stmt


def _owner_key(owner_id: int | None, names: dict, sf_name: str | None) -> tuple:
    """담당자별 묶음. 담당자가 비면 원래 Salesforce 소유자(퇴사자)로, 그것도 없으면 '(담당 없음)'."""
    if owner_id:
        return owner_id, names.get(owner_id, NO_OWNER)
    return (f"sf:{sf_name}", sf_name) if sf_name else (0, NO_OWNER)


def report_opportunities(db: Session, group: str, a: date, b: date, owner_id: int | None, status: str | None,
                         customer_id: int | None = None, division: str | None = None) -> dict:
    if group not in OPP_GROUPS:
        raise HTTPException(400, "묶는 기준을 확인하세요.")
    O = SalesOpportunity
    stmt = select(O).where(O.close_date >= a, O.close_date <= b).order_by(O.close_date, O.id)
    if owner_id:
        stmt = stmt.where(O.owner_id == owner_id)
    if status == "open":
        stmt = stmt.where(O.stage.not_in(OPP_CLOSED))
    elif status in ("won", "lost"):
        stmt = stmt.where(O.stage == status)
    opps = db.scalars(_only_accounts(db, stmt, O.customer_id, customer_id, division).limit(5000)).all()
    names, sf = _names(db, [o.owner_id for o in opps]), sf_owners(db, "Opportunity", opps)
    stage_order = list(OPP_STAGES)

    def key(o):
        if group == "owner":
            return _owner_key(o.owner_id, names, sf.get(o.id))
        if group == "stage":
            return stage_order.index(o.stage), OPP_STAGES[o.stage][0]
        if group == "month":
            return o.close_date.strftime("%Y-%m"), o.close_date.strftime("%Y-%m")
        if group == "account":
            return o.customer_id, o.customer.name
        return o.source or "", o.source or "(경로 없음)"

    def parts(o):
        """(묶음 키, 이름, 금액, 수량). 제품별은 품목마다 (품목 없는 영업기회는 '품목 없음'에 전체 금액)."""
        if group != "product":
            return [(*key(o), o.amount, None)]
        if not o.lines:
            return [(0, "(품목 없음)", o.amount, None)]
        out = {}
        for l in o.lines:
            m = l.material
            k = out.setdefault(m.id, [f"{m.code + ' ' if m.code else ''}{m.name}{' / ' + m.spec if m.spec else ''}", Decimal(0), Decimal(0)])
            k[1] += l.quantity * l.unit_price
            k[2] += l.quantity
        return [(mid, v[0], v[1], v[2]) for mid, v in out.items()]

    groups: dict = {}
    for o in opps:
        for k, label, amount, qty in parts(o):
            g = groups.setdefault(k, {"key": k, "label": label, "count": 0, "open": 0, "won": 0, "lost": 0,
                                      "amount": {}, "won_amount": {}, "weighted": {}})
            g["count"] += 1
            if qty is not None:
                g["quantity"] = g.get("quantity", 0) + float(qty)
            _add(g["amount"], o.currency, amount)
            if o.stage == "won":
                g["won"] += 1
                _add(g["won_amount"], o.currency, amount)
                _add(g["weighted"], o.currency, amount)
            elif o.stage == "lost":
                g["lost"] += 1
            else:
                g["open"] += 1
                _add(g["weighted"], o.currency, round(float(amount or 0) * o.probability / 100, 2))
    if group in ("month", "stage"):
        out = sorted(groups.values(), key=lambda g: g["key"])
    else:  # 원화 금액 큰 순, 같으면(외화만이면) 건수 많은 순
        out = sorted(groups.values(), key=lambda g: (-g["amount"].get("KRW", 0), -g["count"], str(g["label"])))
    for g in out:
        g["win_rate"] = round(g["won"] * 100 / (g["won"] + g["lost"])) if g["won"] + g["lost"] else None
    rows = [{"id": o.id, "name": o.name, "customer_name": o.customer.name, "stage": o.stage, "stage_label": OPP_STAGES[o.stage][0],
             "amount": float(o.amount or 0), "currency": o.currency, "probability": o.probability, "close_date": o.close_date,
             "owner_name": names.get(o.owner_id) or sf.get(o.id), "source": o.source} for o in opps]
    return {"group": group, "group_label": OPP_GROUPS[group], "from": a, "to": b, "groups": out, "rows": rows}


def report_orders(db: Session, group: str, a: date, b: date, owner_id: int | None, customer_id: int | None = None,
                  division: str | None = None) -> dict:
    if group not in ORDER_GROUPS:
        raise HTTPException(400, "묶는 기준을 확인하세요.")
    stmt = select(SalesOrder).where(SalesOrder.order_date >= a, SalesOrder.order_date <= b, SalesOrder.status != "cancelled") \
        .order_by(SalesOrder.order_date, SalesOrder.id)
    if owner_id:
        stmt = stmt.where(SalesOrder.owner_id == owner_id)
    orders = db.scalars(_only_accounts(db, stmt, SalesOrder.customer_id, customer_id, division).limit(5000)).all()
    names = _names(db, [o.owner_id for o in orders])
    groups: dict = {}
    rows = []
    for o in orders:
        subtotal = sum((l.quantity * l.unit_price for l in o.lines), Decimal(0))
        rows.append({"id": o.id, "order_no": o.order_no, "order_date": o.order_date, "customer_name": o.customer.name,
                     "owner_name": names.get(o.owner_id), "currency": o.currency, "subtotal": float(subtotal),
                     "status": o.status, "customer_po_no": o.customer_po_no})
        if group == "product":
            for l in o.lines:
                m = l.material
                g = groups.setdefault(m.id, {"key": m.id, "label": f"{m.code + ' ' if m.code else ''}{m.name}{' / ' + m.spec if m.spec else ''}",
                                             "count": 0, "quantity": 0.0, "unit": m.unit, "amount": {}, "_orders": set()})
                g["_orders"].add(o.id)
                g["quantity"] += float(l.quantity)
                _add(g["amount"], o.currency, l.quantity * l.unit_price)
            continue
        if group == "month":
            k, label = o.order_date.strftime("%Y-%m"), o.order_date.strftime("%Y-%m")
        elif group == "account":
            k, label = o.customer_id, o.customer.name
        else:
            k, label = o.owner_id or 0, names.get(o.owner_id, "(담당 없음)")
        g = groups.setdefault(k, {"key": k, "label": label, "count": 0, "amount": {}})
        g["count"] += 1
        _add(g["amount"], o.currency, subtotal)
    for g in groups.values():
        if "_orders" in g:
            g["count"] = len(g.pop("_orders"))
    out = sorted(groups.values(), key=lambda g: g["key"] if group == "month" else -g["amount"].get("KRW", 0))
    return {"group": group, "group_label": ORDER_GROUPS[group], "from": a, "to": b, "groups": out, "rows": rows}


def report_activities(db: Session, group: str, a: date, b: date, owner_id: int | None, customer_id: int | None = None,
                      division: str | None = None) -> dict:
    """실제로 한 영업활동: 활동일 기준, 메모는 빼고 업무는 완료한 것만."""
    if group not in ACT_GROUPS:
        raise HTTPException(400, "묶는 기준을 확인하세요.")
    A = SalesActivity
    stmt = select(A).where(A.activity_date >= a, A.activity_date <= b, A.kind != "note", or_(A.kind != "task", A.is_done.is_(True)))
    if owner_id:
        stmt = stmt.where(A.owner_id == owner_id)
    acts = db.scalars(_only_accounts(db, stmt, A.customer_id, customer_id, division)).all()
    names = _names(db, [x.owner_id for x in acts])
    kinds = {k: v for k, v in ACTIVITY_KINDS.items() if k != "note"}
    cids = {x.customer_id for x in acts if x.customer_id}
    accounts = dict(db.execute(select(Customer.id, Customer.name).where(Customer.id.in_(cids))).all()) if group == "account" and cids else {}
    groups: dict = {}
    for x in acts:
        if group == "owner":
            k, label = x.owner_id or 0, names.get(x.owner_id, NO_OWNER)
        elif group == "account":
            k, label = x.customer_id or 0, accounts.get(x.customer_id, "(계정 없음)")
        elif group == "kind":
            k, label = list(kinds).index(x.kind) if x.kind in kinds else 99, kinds.get(x.kind, x.kind)
        else:
            k, label = x.activity_date.strftime("%Y-%m"), x.activity_date.strftime("%Y-%m")
        g = groups.setdefault(k, {"key": k, "label": label, "count": 0, "_accounts": set(), **{kk: 0 for kk in kinds}})
        g["count"] += 1
        g[x.kind] = g.get(x.kind, 0) + 1
        if x.customer_id:
            g["_accounts"].add(x.customer_id)
    for g in groups.values():
        g["accounts"] = len(g.pop("_accounts"))
    out = sorted(groups.values(), key=lambda g: (-g["count"], str(g["label"])) if group in ("owner", "account") else g["key"])
    return {"group": group, "group_label": ACT_GROUPS[group], "from": a, "to": b, "groups": out, "kinds": kinds,
            "total": len(acts), "accounts": len(cids)}


def _report(db: Session, kind: str, group: str, date_from, date_to, owner_id, status, customer_id=None, division=None) -> dict:
    a, b = _period(date_from, date_to)
    if kind == "opportunities":
        return report_opportunities(db, group, a, b, owner_id, status, customer_id, division)
    if kind == "orders":
        return report_orders(db, group, a, b, owner_id, customer_id, division)
    if kind == "activities":
        return report_activities(db, group, a, b, owner_id, customer_id, division)
    raise HTTPException(404, "보고서를 찾을 수 없습니다.")


@router.get("/reports-meta")
def reports_meta(db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    return {"divisions": sorted(set(_divisions(db).values()))}


@router.get("/reports/{kind}")
def report(kind: str, group: str = "owner", date_from: date | None = None, date_to: date | None = None,
           owner_id: int | None = None, status: str | None = None,
           customer_id: int | None = None, division: str | None = None,
           db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    return _report(db, kind, group, date_from, date_to, owner_id, status, customer_id, division)


def _money_cols(groups: list[dict], field: str = "amount") -> list[str]:
    curs = {c for g in groups for c in g.get(field, {})}
    return sorted(curs, key=lambda c: (c != "KRW", c))


@router.get("/reports/{kind}/excel")
def report_excel(kind: str, group: str = "owner", date_from: date | None = None, date_to: date | None = None,
                 owner_id: int | None = None, status: str | None = None,
                 customer_id: int | None = None, division: str | None = None,
                 db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    r = _report(db, kind, group, date_from, date_to, owner_id, status, customer_id, division)
    wb = Workbook()
    cust = db.get(Customer, customer_id) if customer_id else None
    cond = (f" · 담당 {_names(db, [owner_id]).get(owner_id)}" if owner_id else "") + (f" · 계정 {cust.name}" if cust else "") \
        + (f" · 사업부 {division}" if division else "")
    info = [f"기간 {r['from']} ~ {r['to']}{cond} · {r['group_label']}별", excel.stamp()]
    title = {"opportunities": "기회", "orders": "수주", "activities": "활동"}[kind]
    g = r["groups"]
    if kind == "opportunities":
        curs = _money_cols(g)
        prod = r["group"] == "product"
        cols = [(r["group_label"], "text", 30 if prod else 24), ("건수", "qty", 8)] + ([("수량", "qty", 10)] if prod else []) \
            + [("진행", "qty", 8), ("수주", "qty", 8), ("실주", "qty", 8),
                ("수주율 %", "qty", 9)] + [(f"금액 {c}", "won", 16) for c in curs] + [(f"수주 금액 {c}", "won", 16) for c in curs] \
            + [(f"가중 금액 {c}", "won", 16) for c in curs]
        rows = [[x["label"], x["count"]] + ([x.get("quantity")] if prod else []) + [x["open"], x["won"], x["lost"], x["win_rate"]]
                + [x["amount"].get(c, 0) for c in curs]
                + [x["won_amount"].get(c, 0) for c in curs] + [x["weighted"].get(c, 0) for c in curs] for x in g]
        excel.sheet(wb, "요약", f"기회 보고서 ({r['group_label']}별)", info, cols, rows)
        excel.sheet(wb, "기회", "기회 목록", info[:1], [("기회", "text", 30), ("계정", "text", 20), ("단계", "text", 8),
                    ("통화", "text", 6), ("금액", "won", 16), ("확률 %", "qty", 8), ("마감일", "date", 12), ("담당", "text", 10),
                    ("경로", "text", 12)],
                    [[x["name"], x["customer_name"], x["stage_label"], x["currency"], x["amount"], x["probability"], x["close_date"],
                      x["owner_name"], x["source"]] for x in r["rows"]])
    elif kind == "orders":
        curs = _money_cols(g)
        prod = r["group"] == "product"
        cols = [(r["group_label"], "text", 30), ("수주 건수", "qty", 10)] + ([("수량", "qty", 12), ("단위", "text", 6)] if prod else []) \
            + [(f"공급가액 {c}", "won", 16) for c in curs]
        rows = [[x["label"], x["count"]] + ([x["quantity"], x["unit"]] if prod else []) + [x["amount"].get(c, 0) for c in curs] for x in g]
        excel.sheet(wb, "요약", f"수주 보고서 ({r['group_label']}별)", info, cols, rows)
        excel.sheet(wb, "수주", "수주 목록", info[:1], [("수주번호", "text", 16), ("수주일", "date", 12), ("계정", "text", 20),
                    ("고객 PO", "text", 14), ("담당", "text", 10), ("통화", "text", 6), ("공급가액", "won", 16), ("상태", "text", 8)],
                    [[x["order_no"], x["order_date"], x["customer_name"], x["customer_po_no"], x["owner_name"], x["currency"],
                      x["subtotal"], {"open": "진행", "closed": "완료"}.get(x["status"], x["status"])] for x in r["rows"]])
    else:
        kinds = r["kinds"]
        cols = [(r["group_label"], "text", 20), *[(v, "qty", 8) for v in kinds.values()], ("합계", "qty", 8), ("접촉 계정", "qty", 10)]
        rows = [[x["label"], *[x.get(k, 0) for k in kinds], x["count"], x["accounts"]] for x in g]
        excel.sheet(wb, "요약", f"활동 보고서 ({r['group_label']}별)", info, cols, rows)
    return excel.response(wb, f"영업_{title}_보고서_{r['from']}_{r['to']}.xlsx")


# ---------- 목록에 쓰는 기준 ----------
@router.get("/leads-meta")
def leads_meta(db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    sources = [s for (s,) in db.execute(select(SalesLead.source).where(SalesLead.source.is_not(None)).distinct()) if s]
    sources += [s for (s,) in db.execute(select(SalesOpportunity.source).where(SalesOpportunity.source.is_not(None)).distinct())
                if s and s not in sources]
    return {"status": LEAD_STATUS, "sources": sorted(sources), "forecast": FORECAST_LABEL}

