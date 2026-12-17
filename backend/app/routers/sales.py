"""M.SALES (영업관리) 1단계: 거래처 영업정보·연락처·영업기회·활동·홈.

- 거래처 = M.MFG 고객(customers). 기본정보(이름·사업자번호·주소 등)는 고객 화면이 원본이고,
  영업은 새 거래처 등록과 영업정보(담당 영업·업종·등급 등, sales_accounts)만 바꾼다.
- 영업 담당자끼리는 서로의 자료를 함께 본다 (목록 기본값만 '내 것').
"""
import json
import re
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, true
from sqlalchemy.orm import contains_eager, joinedload, Session

from .. import config, countries
from ..audit import log_change
from ..clock import now_utc, today_kst
from ..database import get_db
from ..deletion import hard_delete
from ..deps import PERMISSIONS, SALES_OWNER_ROLES, require
from ..models import (ACCOUNT_RATINGS, ACCOUNT_TYPES, ACTIVITY_KINDS, CURRENCIES, NON_STOCK_TYPES, OPP_CLOSED, OPP_STAGES, ChangeLog, Customer,
                      Material, SalesAccount, SalesActivity, SalesCase, SalesContact, SalesLead, SalesOpportunity,
                      SalesOpportunityLine, SalesOrder, SalesRecentView, SalesforceImport, User)
from .customers import CustomerIn, _apply as apply_customer, to_out as customer_out

router = APIRouter(prefix="/sales", tags=["영업"])


def _clean(v):
    return (v.strip() or None) if isinstance(v, str) else v


def _owner_ok(db: Session, owner_id: int | None, current: int | None = None) -> None:
    if owner_id is None or owner_id == current:  # 원래 담당자(예전 관리자 담당)는 그대로 둘 수 있음
        return
    u = db.get(User, owner_id)
    if not u or not u.is_active or u.role not in SALES_OWNER_ROLES:
        raise HTTPException(400, "담당자는 역할이 영업인 사용자 중에서 고르세요.")


def _customer(db: Session, cid: int) -> Customer:
    c = db.get(Customer, cid)
    if not c:
        raise HTTPException(404, "계정을 찾을 수 없습니다.")
    return c


def _names(db: Session, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    return dict(db.execute(select(User.id, User.name).where(User.id.in_(ids))).all()) if ids else {}


def touch_recent(db: Session, me: User, entity: str, entity_id: int) -> None:
    """내 '최근 조회 항목'에 넣는다. 다시 열면 시각만 바뀐다."""
    V = SalesRecentView
    v = db.scalar(select(V).where(V.user_id == me.id, V.entity == entity, V.entity_id == entity_id))
    if v:
        v.viewed_at = now_utc()
    else:
        db.add(V(user_id=me.id, entity=entity, entity_id=entity_id))


def sf_owners(db: Session, sf_object: str, rows) -> dict[int, str]:
    """담당자가 빈 이관 자료(리드·기회)의 원래 Salesforce 소유자 이름 (퇴사자라 ERP 사용자와 연결되지 않은 경우)."""
    ids = {x.id for x in rows if not x.owner_id}
    if not ids:
        return {}
    I = SalesforceImport
    stmt = select(I.erp_id, I.sf_owner_name).where(I.sf_object == sf_object, I.result == "imported", I.sf_owner_name.is_not(None))
    if len(ids) == 1:
        stmt = stmt.where(I.erp_id == next(iter(ids)))
    return {i: n for i, n in db.execute(stmt) if i in ids}


# ---------- 기준 (단계·종류·담당자 목록) ----------
@router.get("/meta")
def meta(db: Session = Depends(get_db), _: User = Depends(require("deal.read"))):  # 수주 진행 현황만 보는 부서도 담당자 거르기에 씀
    owners = db.scalars(select(User).where(User.is_active.is_(True), User.role.in_(SALES_OWNER_ROLES))
                        .order_by(User.name))
    return {
        "stages": [{"key": k, "label": v[0], "probability": v[1], "closed": k in OPP_CLOSED} for k, v in OPP_STAGES.items()],
        "activity_kinds": ACTIVITY_KINDS,
        "account_types": ACCOUNT_TYPES,
        "ratings": ACCOUNT_RATINGS,
        "currencies": CURRENCIES,
        "discount_approval_pct": config.SALES_DISCOUNT_APPROVAL_PCT,  # 견적 할인 승인 기준 (0 = 없음)
        "owners": [{"id": u.id, "name": u.name} for u in owners],
    }


# ---------- 거래처 ----------
PROFILE_FIELDS = ["owner_id", "account_type", "rating", "industry", "website", "employees", "annual_revenue", "description",
                  "payment_days"]


class ProfileIn(BaseModel):
    owner_id: int | None = None
    account_type: str | None = None
    rating: str | None = None
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=200)
    employees: int | None = Field(default=None, ge=0)
    annual_revenue: Decimal | None = Field(default=None, ge=0)
    description: str | None = None
    payment_days: int | None = Field(default=None, ge=0, le=365)  # 결제 기일 (출고 후 N일)


class AccountIn(BaseModel):
    """새 거래처: 고객 기본정보 + 영업정보."""
    customer: CustomerIn
    profile: ProfileIn = ProfileIn()


def _profile_out(p: SalesAccount | None) -> dict:
    return {f: (getattr(p, f) if p else None) for f in PROFILE_FIELDS}


def _apply_profile(db: Session, p: SalesAccount, data: ProfileIn) -> None:
    if data.account_type and data.account_type not in ACCOUNT_TYPES:
        raise HTTPException(400, "계정 유형을 확인하세요.")
    if data.rating and data.rating not in ACCOUNT_RATINGS:
        raise HTTPException(400, "등급을 확인하세요.")
    _owner_ok(db, data.owner_id, p.owner_id)
    for f in PROFILE_FIELDS:
        setattr(p, f, _clean(getattr(data, f)))
    p.updated_at = now_utc()


def _open_sums(db: Session, cids: list[int] | None = None) -> dict[int, dict]:
    """거래처별 진행 중 영업기회 건수·금액(통화별)."""
    stmt = (select(SalesOpportunity.customer_id, SalesOpportunity.currency, func.count(), func.sum(SalesOpportunity.amount))
            .where(SalesOpportunity.stage.not_in(OPP_CLOSED))
            .group_by(SalesOpportunity.customer_id, SalesOpportunity.currency))
    if cids is not None:
        stmt = stmt.where(SalesOpportunity.customer_id.in_(cids))
    out: dict[int, dict] = {}
    for cid, cur, n, amt in db.execute(stmt):
        o = out.setdefault(cid, {"open_count": 0, "open_amount": {}})
        o["open_count"] += n
        o["open_amount"][cur] = float(amt or 0)
    return out


def _account_row(c: Customer, p: SalesAccount | None, names: dict, sums: dict) -> dict:
    base = {k: getattr(c, k) for k in ("id", "name", "legal_name", "is_foreign", "biz_no", "ceo", "address", "country",
                                        "phone", "email", "currency", "is_active", "created_at")}
    prof = _profile_out(p)
    return base | prof | {"owner_name": names.get(prof["owner_id"])} | sums.get(c.id, {"open_count": 0, "open_amount": {}})


# Salesforce 의 계정 레코드 유형. 백업에 유형 이름표(RecordType)가 없어, 화면으로 확인한 것만 이름을 적는다.
SF_RECORD_TYPES = {"0122x000000cmZk": "고객", "0122x000000cmZp": "경쟁사",
                   "0122x000000cnoK": "유형 미확인 A", "0122x000000V1Kv": "유형 미확인 B", "0122x000000cpDV": "유형 미확인 C"}
DIVISION_LINE = re.compile(r"^사업부: *(\S.*?) *$", re.M)  # 이관할 때 설명에 한 줄로 넣었다 (docs/08_매핑표.md)


def _sf_account_extra(db: Session, rows: list[tuple[Customer, SalesAccount | None]]) -> dict[int, dict]:
    """Salesforce 계정 목록에만 있던 열: 계정 레코드 유형·사업부·마지막 활동·원래 소유자·국가.
    유형·원래 소유자는 이관 기록의 원본에서 읽고, 이 앱에서 만든 계정은 영업정보의 유형을 쓴다."""
    I, A = SalesforceImport, SalesActivity
    one = rows[0][0].id if len(rows) == 1 else None
    stmt = select(I.erp_id, I.result, I.sf_owner_name, I.raw).where(I.sf_object == "Account", I.erp_table == "customers")
    # 이관한 활동은 원본의 '마지막 활동'에 이미 들어 있으므로, 이 앱에서 기록한 것만 센다
    moved = select(I.erp_id).where(I.erp_table == "sales_activities", I.erp_id.is_not(None))
    acts = (select(A.customer_id, func.max(A.activity_date)).where(A.is_done.is_(True), A.customer_id.is_not(None), A.id.not_in(moved))
            .group_by(A.customer_id))
    if one is not None:
        stmt, acts = stmt.where(I.erp_id == one), acts.where(A.customer_id == one)
    sf: dict[int, dict] = {}
    for cid, result, owner, raw in db.execute(stmt.order_by(I.id)):
        o, raw = sf.setdefault(cid, {"type": None, "owner": None, "last": ""}), json.loads(raw or "{}")
        if result == "imported" or not o["type"]:  # 같은 이름으로 합친 계정은 대표 계정 것
            o["type"], o["owner"] = raw.get("RecordTypeId"), owner
        o["last"] = max(o["last"], (raw.get("LastActivityDate") or "")[:10])
    last = {cid: d.isoformat() for cid, d in db.execute(acts)}
    out = {}
    for c, p in rows:
        o = sf.get(c.id, {})
        division = DIVISION_LINE.search((p and p.description) or "")
        country = countries.normalize(c.country) or (None if c.is_foreign else "한국")
        own_type = ACCOUNT_TYPES.get(p.account_type) if p else None
        out[c.id] = {
            "record_type": SF_RECORD_TYPES.get(o["type"], own_type) if o.get("type") else own_type,
            "division": division and division[1], "last_activity": max(o.get("last") or "", last.get(c.id, "")) or None,
            "sf_owner_name": None if p and p.owner_id else o.get("owner"),
            "country_label": country, "country_terms": countries.terms(country),
            "updated_at": (p and p.updated_at) or c.created_at}
    return out


@router.get("/accounts")
def list_accounts(q: str | None = None, owner_id: int | None = None, account_type: str | None = None,
                  rating: str | None = None, include_inactive: bool = False, view: str | None = None,
                  db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    """view 를 주면 Salesforce 목록의 열을 덧붙인다: all 등록 순 | recent 내가 최근에 연 계정, 최근 순.
    주지 않으면 이름 순의 기본 정보만 (선택 칸용)."""
    if view not in (None, "all", "recent"):
        raise HTTPException(400, "알 수 없는 목록입니다.")
    stmt = (select(Customer, SalesAccount).outerjoin(SalesAccount, SalesAccount.customer_id == Customer.id)
            .order_by(Customer.name))
    if not include_inactive:
        stmt = stmt.where(Customer.is_active.is_(True))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Customer.name.ilike(like), Customer.legal_name.ilike(like), Customer.biz_no.ilike(like),
                              SalesAccount.industry.ilike(like)))
    if owner_id:
        stmt = stmt.where(SalesAccount.owner_id == owner_id)
    if account_type:
        stmt = stmt.where(SalesAccount.account_type == account_type)
    if rating:
        stmt = stmt.where(SalesAccount.rating == rating)
    if view == "all":
        stmt = stmt.order_by(None).order_by(Customer.id)
    elif view == "recent":
        V = SalesRecentView
        stmt = stmt.join(V, (V.entity == "account") & (V.entity_id == Customer.id) & (V.user_id == me.id)) \
            .order_by(None).order_by(V.viewed_at.desc(), V.id.desc())
    rows = db.execute(stmt).all()
    names = _names(db, [p.owner_id for _, p in rows if p])
    sums = _open_sums(db)
    extra = _sf_account_extra(db, rows) if view and rows else {}
    return [_account_row(c, p, names, sums) | extra.get(c.id, {}) for c, p in rows]


@router.post("/accounts/{cid}/viewed")
def account_viewed(cid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    """상세를 열었음: 내 '최근 조회 항목'에 넣는다."""
    _customer(db, cid)
    touch_recent(db, me, "account", cid)
    db.commit()
    return {"ok": True}


@router.get("/accounts/{cid}")
def get_account(cid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    c = _customer(db, cid)
    p = db.get(SalesAccount, cid)
    contacts = db.scalars(select(SalesContact).where(SalesContact.customer_id == cid)
                          .order_by(SalesContact.is_active.desc(), SalesContact.is_primary.desc(), SalesContact.name)).all()
    opps = db.scalars(select(SalesOpportunity).where(SalesOpportunity.customer_id == cid)
                      .order_by(SalesOpportunity.close_date.desc())).all()
    orders = db.scalars(select(SalesOrder).where(SalesOrder.customer_id == cid).order_by(SalesOrder.order_date.desc(), SalesOrder.id.desc())
                        .limit(20)).all()
    from .sales_account import detail_extra
    from .sales_docs import order_out
    names = _names(db, [p.owner_id if p else None] + [x.owner_id for x in contacts] + [o.owner_id for o in opps])
    return _account_row(c, p, names, _open_sums(db, [cid])) | _sf_account_extra(db, [(c, p)])[cid] | detail_extra(db, c, me) | {
        "customer": customer_out(c),
        "contacts": [_contact_out(x, names) for x in contacts],
        "opportunities": [_opp_out(o, names) for o in opps],
        "orders": [order_out(db, o, full=False) for o in orders],
    }


@router.post("/accounts")
def create_account(data: AccountIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    c = Customer()
    apply_customer(db, c, data.customer)
    db.add(c)
    db.flush()
    p = SalesAccount(customer_id=c.id)
    if data.profile.owner_id is None:
        data.profile.owner_id = me.id if me.role in SALES_OWNER_ROLES else None
    _apply_profile(db, p, data.profile)
    db.add(p)
    db.flush()
    log_change(db, me, "customer", c.id, "create", None, customer_out(c), reason="M.SALES 계정 등록")
    log_change(db, me, "sales_account", c.id, "create", None, _profile_out(p))
    db.commit()
    return {"id": c.id}


@router.put("/accounts/{cid}/profile")
def update_profile(cid: int, data: ProfileIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    _customer(db, cid)
    p = db.get(SalesAccount, cid)
    before = _profile_out(p) if p else None
    if not p:
        p = SalesAccount(customer_id=cid)
        db.add(p)
    _apply_profile(db, p, data)
    log_change(db, me, "sales_account", cid, "update" if before else "create", before, _profile_out(p))
    db.commit()
    return _profile_out(p)


# ---------- 연락처 ----------
CONTACT_FIELDS = ["customer_id", "name", "title", "department", "phone", "mobile", "email", "is_primary", "note", "owner_id"]


class ContactIn(BaseModel):
    customer_id: int
    name: str = Field(min_length=1, max_length=100)
    title: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    mobile: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=200)
    is_primary: bool = False
    note: str | None = None
    owner_id: int | None = None


class ActiveIn(BaseModel):
    is_active: bool


def _contact_out(x: SalesContact, names: dict | None = None) -> dict:
    return {f: getattr(x, f) for f in CONTACT_FIELDS} | {
        "id": x.id, "is_active": x.is_active, "created_at": x.created_at,
        "customer_name": x.customer.name if x.customer else None,
        "owner_name": (names or {}).get(x.owner_id)}


def _get_contact(db: Session, xid: int) -> SalesContact:
    x = db.get(SalesContact, xid)
    if not x:
        raise HTTPException(404, "연락처를 찾을 수 없습니다.")
    return x


def _apply_contact(db: Session, x: SalesContact, data: ContactIn) -> None:
    _customer(db, data.customer_id)
    _owner_ok(db, data.owner_id, x.owner_id)
    if data.email and "@" not in data.email:
        raise HTTPException(400, "이메일 주소를 확인하세요.")
    for f in CONTACT_FIELDS:
        setattr(x, f, _clean(getattr(data, f)))
    if x.is_primary:  # 주 담당자는 거래처마다 한 명
        db.flush()
        for o in db.scalars(select(SalesContact).where(SalesContact.customer_id == x.customer_id,
                                                       SalesContact.id != (x.id or 0), SalesContact.is_primary.is_(True))):
            o.is_primary = False


@router.get("/contacts")
def list_contacts(q: str | None = None, customer_id: int | None = None, owner_id: int | None = None,
                  include_inactive: bool = False, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    stmt = select(SalesContact).join(Customer).options(contains_eager(SalesContact.customer)).order_by(Customer.name, SalesContact.name)
    if not include_inactive:
        stmt = stmt.where(SalesContact.is_active.is_(True))
    if customer_id:
        stmt = stmt.where(SalesContact.customer_id == customer_id)
    if owner_id:
        stmt = stmt.where(SalesContact.owner_id == owner_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(SalesContact.name.ilike(like), SalesContact.email.ilike(like), SalesContact.phone.ilike(like),
                              SalesContact.mobile.ilike(like), Customer.name.ilike(like)))
    rows = db.scalars(stmt).all()
    names = _names(db, [x.owner_id for x in rows])
    return [_contact_out(x, names) for x in rows]


@router.get("/contacts/{xid}")
def get_contact(xid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    x = _get_contact(db, xid)
    opps = db.scalars(select(SalesOpportunity).where(SalesOpportunity.contact_id == xid)
                      .order_by(SalesOpportunity.close_date.desc())).all()
    names = _names(db, [x.owner_id] + [o.owner_id for o in opps])
    return _contact_out(x, names) | {"opportunities": [_opp_out(o, names) for o in opps]}


@router.post("/contacts")
def create_contact(data: ContactIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = SalesContact(created_by=me.id)
    if data.owner_id is None and me.role in SALES_OWNER_ROLES:
        data.owner_id = me.id
    _apply_contact(db, x, data)
    db.add(x)
    db.flush()
    log_change(db, me, "sales_contact", x.id, "create", None, _contact_out(x))
    db.commit()
    return _contact_out(x)


@router.put("/contacts/{xid}")
def update_contact(xid: int, data: ContactIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_contact(db, xid)
    before = _contact_out(x)
    _apply_contact(db, x, data)
    db.flush()
    db.refresh(x)
    log_change(db, me, "sales_contact", x.id, "update", before, _contact_out(x))
    db.commit()
    return _contact_out(x)


@router.post("/contacts/{xid}/active")
def contact_active(xid: int, data: ActiveIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_contact(db, xid)
    if x.is_active != data.is_active:
        log_change(db, me, "sales_contact", x.id, "status", {"is_active": x.is_active}, {"is_active": data.is_active})
        x.is_active = data.is_active
        db.commit()
    return _contact_out(x)


@router.delete("/contacts/{xid}")
def delete_contact(xid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_contact(db, xid)
    hard_delete(db, me, x, "sales_contact", _contact_out(x),
                "기회나 활동에 연결된 연락처라 삭제할 수 없습니다. 대신 [사용중지]를 이용하세요.")
    return {"ok": True}


# ---------- 영업기회 ----------
OPP_FIELDS = ["name", "customer_id", "contact_id", "stage", "amount", "currency", "probability", "close_date", "source",
              "next_step", "description", "lost_reason", "owner_id"]


class OppIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    customer_id: int
    contact_id: int | None = None
    stage: str = "prospecting"
    amount: Decimal = Field(default=Decimal(0), ge=0)
    currency: str = "KRW"
    probability: int | None = Field(default=None, ge=0, le=100)  # 비우면 단계 기본값
    close_date: date
    source: str | None = Field(default=None, max_length=50)
    next_step: str | None = Field(default=None, max_length=300)
    description: str | None = None
    lost_reason: str | None = Field(default=None, max_length=300)
    owner_id: int | None = None
    lines: list["OppLineIn"] | None = None  # 제품 품목. None = 그대로 둠, [] = 모두 지움. 품목이 있으면 금액 = 품목 합계


class OppLineIn(BaseModel):
    material_id: int
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(default=Decimal(0), ge=0)
    note: str | None = Field(default=None, max_length=200)


OppIn.model_rebuild()


def _round(v: Decimal, cur: str) -> Decimal:
    from decimal import ROUND_HALF_UP
    return v.quantize(Decimal("1") if cur in ("KRW", "JPY") else Decimal("0.01"), ROUND_HALF_UP)


def _opp_lines_out(o: SalesOpportunity) -> list[dict]:
    return [{"id": l.id, "material_id": l.material_id, "quantity": float(l.quantity), "unit_price": float(l.unit_price),
             "amount": float(_round(l.quantity * l.unit_price, o.currency)), "note": l.note,
             "material": {"id": l.material.id, "code": l.material.code, "name": l.material.name, "spec": l.material.spec,
                          "unit": l.material.unit}} for l in o.lines]


class StageIn(BaseModel):
    stage: str
    lost_reason: str | None = Field(default=None, max_length=300)


def _opp_out(o: SalesOpportunity, names: dict | None = None, full: bool = False) -> dict:
    extra = {"lines": _opp_lines_out(o)} if full else {}
    return extra | {f: getattr(o, f) for f in OPP_FIELDS} | {
        "id": o.id, "amount": float(o.amount or 0), "stage_label": OPP_STAGES.get(o.stage, (o.stage,))[0],
        "is_closed": o.stage in OPP_CLOSED, "closed_at": o.closed_at, "created_at": o.created_at, "updated_at": o.updated_at,
        "customer_name": o.customer.name if o.customer else None,
        "contact_name": o.contact.name if o.contact else None,
        "owner_name": (names or {}).get(o.owner_id)}


def _get_opp(db: Session, oid: int) -> SalesOpportunity:
    o = db.get(SalesOpportunity, oid)
    if not o:
        raise HTTPException(404, "기회를 찾을 수 없습니다.")
    return o


def _set_stage(o: SalesOpportunity, stage: str, lost_reason: str | None, probability: int | None = None,
               close_today: bool = False) -> None:
    """close_today: 단계만 바꿔 종료(수주·실주)하면 마감일을 오늘(실제 종료일)로 — 월별 실적 기준."""
    if stage not in OPP_STAGES:
        raise HTTPException(400, "단계를 확인하세요.")
    if stage == "lost" and not _clean(lost_reason):
        raise HTTPException(400, "실주로 바꾸려면 실주 사유를 적으세요.")
    changed = stage != o.stage
    o.stage = stage
    o.lost_reason = _clean(lost_reason) if stage == "lost" else None
    if stage in OPP_CLOSED:
        o.probability = OPP_STAGES[stage][1]
        if changed or not o.closed_at:
            o.closed_at = now_utc()
            if close_today:
                o.close_date = today_kst()
    else:
        o.closed_at = None
        o.probability = probability if probability is not None else (OPP_STAGES[stage][1] if changed else o.probability)


def _apply_opp(db: Session, o: SalesOpportunity, data: OppIn) -> None:
    _customer(db, data.customer_id)
    if data.contact_id:
        x = _get_contact(db, data.contact_id)
        if x.customer_id != data.customer_id:
            raise HTTPException(400, "연락처는 같은 계정의 담당자만 고를 수 있습니다.")
    _owner_ok(db, data.owner_id, o.owner_id)
    cur = (data.currency or "KRW").upper()
    if cur not in CURRENCIES:
        raise HTTPException(400, f"통화는 {', '.join(CURRENCIES)} 중 하나입니다.")
    for f in ("name", "customer_id", "contact_id", "amount", "close_date", "source", "next_step", "description", "owner_id"):
        setattr(o, f, _clean(getattr(data, f)))
    o.currency = cur
    if data.lines is not None:
        new = []
        for i, l in enumerate(data.lines):
            m = db.get(Material, l.material_id)
            if not m or m.material_type in NON_STOCK_TYPES:
                raise HTTPException(400, "제품을 확인하세요.")
            new.append(SalesOpportunityLine(seq=i, material_id=m.id, quantity=l.quantity, unit_price=l.unit_price, note=_clean(l.note)))
        o.lines = new
    if o.lines:  # 품목이 있으면 금액은 항상 품목 합계 (통화를 바꿔도 다시 계산)
        o.amount = sum((_round(Decimal(l.quantity) * Decimal(l.unit_price), cur) for l in o.lines), Decimal(0))
    _set_stage(o, data.stage, data.lost_reason, data.probability)  # 입력 화면에서는 마감일을 적은 그대로


@router.get("/opportunities")
def list_opps(q: str | None = None, stage: str | None = None, owner_id: int | None = None, customer_id: int | None = None,
              status: str | None = None,  # open | closed | won | lost
              close_from: date | None = None, close_to: date | None = None, view: str | None = None,
              db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    """view=recent: 내가 최근에 연 기회, 최근 순."""
    stmt = select(SalesOpportunity).join(Customer).options(contains_eager(SalesOpportunity.customer), joinedload(SalesOpportunity.contact)) \
        .order_by(SalesOpportunity.close_date, SalesOpportunity.id)
    if view == "recent":
        V = SalesRecentView
        stmt = stmt.join(V, (V.entity == "opportunity") & (V.entity_id == SalesOpportunity.id) & (V.user_id == me.id)) \
            .order_by(None).order_by(V.viewed_at.desc(), V.id.desc())
    elif view:
        raise HTTPException(400, "알 수 없는 목록입니다.")
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(SalesOpportunity.name.ilike(like), Customer.name.ilike(like)))
    if stage:
        stmt = stmt.where(SalesOpportunity.stage == stage)
    if status == "open":
        stmt = stmt.where(SalesOpportunity.stage.not_in(OPP_CLOSED))
    elif status == "closed":
        stmt = stmt.where(SalesOpportunity.stage.in_(OPP_CLOSED))
    elif status in OPP_CLOSED:
        stmt = stmt.where(SalesOpportunity.stage == status)
    if owner_id:
        stmt = stmt.where(SalesOpportunity.owner_id == owner_id)
    if customer_id:
        stmt = stmt.where(SalesOpportunity.customer_id == customer_id)
    if close_from:
        stmt = stmt.where(SalesOpportunity.close_date >= close_from)
    if close_to:
        stmt = stmt.where(SalesOpportunity.close_date <= close_to)
    rows = db.scalars(stmt).all()
    names, sf = _names(db, [o.owner_id for o in rows]), sf_owners(db, "Opportunity", rows)
    return [_opp_out(o, names) | {"sf_owner_name": sf.get(o.id)} for o in rows]


@router.get("/opportunities/{oid}")
def get_opp(oid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    o = _get_opp(db, oid)
    return _opp_out(o, _names(db, [o.owner_id]), full=True) | {"sf_owner_name": sf_owners(db, "Opportunity", [o]).get(o.id)}


@router.post("/opportunities/{oid}/viewed")
def opp_viewed(oid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    """상세를 열었음: 내 '최근 조회 항목'에 넣는다."""
    _get_opp(db, oid)
    touch_recent(db, me, "opportunity", oid)
    db.commit()
    return {"ok": True}


@router.get("/opportunities/{oid}/history")
def opp_history(oid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """단계 이력: 변경이력에서 단계가 바뀐 줄만, 최근 것부터. 이관 전 Salesforce 이력은 백업에 없다."""
    _get_opp(db, oid)
    label = lambda k: OPP_STAGES.get(k, (k,))[0]
    out = []
    for g in db.scalars(select(ChangeLog).where(ChangeLog.entity == "sales_opportunity", ChangeLog.entity_id == oid)
                        .order_by(ChangeLog.id.desc())):
        before, after = json.loads(g.before or "{}"), json.loads(g.after or "{}")
        if after.get("stage") and after["stage"] != before.get("stage"):
            out.append({"id": g.id, "from_label": label(before["stage"]) if before.get("stage") else None, "to_label": label(after["stage"]),
                        "note": after.get("lost_reason"), "user_name": g.user.name if g.user else None, "created_at": g.created_at})
    return out


@router.post("/opportunities")
def create_opp(data: OppIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    o = SalesOpportunity(created_by=me.id)
    if data.owner_id is None and me.role in SALES_OWNER_ROLES:
        data.owner_id = me.id
    _apply_opp(db, o, data)
    db.add(o)
    db.flush()
    db.refresh(o)
    log_change(db, me, "sales_opportunity", o.id, "create", None, _opp_out(o, full=True))
    db.commit()
    return _opp_out(o, _names(db, [o.owner_id]), full=True)


@router.put("/opportunities/{oid}")
def update_opp(oid: int, data: OppIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    o = _get_opp(db, oid)
    before = _opp_out(o, full=True)
    _apply_opp(db, o, data)
    o.updated_at = now_utc()
    db.flush()
    db.refresh(o)
    log_change(db, me, "sales_opportunity", o.id, "update", before, _opp_out(o, full=True))
    db.commit()
    return _opp_out(o, _names(db, [o.owner_id]), full=True)


@router.post("/opportunities/{oid}/stage")
def change_stage(oid: int, data: StageIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """단계만 바꾸기 (칸반 보드 끌어놓기·단계 표시줄)."""
    o = _get_opp(db, oid)
    if data.stage == o.stage:
        return _opp_out(o, _names(db, [o.owner_id]))
    before = {"stage": o.stage, "probability": o.probability, "lost_reason": o.lost_reason}
    _set_stage(o, data.stage, data.lost_reason, close_today=True)
    o.updated_at = now_utc()
    log_change(db, me, "sales_opportunity", o.id, "stage", before,
               {"stage": o.stage, "probability": o.probability, "lost_reason": o.lost_reason})
    db.commit()
    return _opp_out(o, _names(db, [o.owner_id]))


@router.delete("/opportunities/{oid}")
def delete_opp(oid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    o = _get_opp(db, oid)
    db.execute(delete(SalesRecentView).where(SalesRecentView.entity == "opportunity", SalesRecentView.entity_id == oid))
    hard_delete(db, me, o, "sales_opportunity", _opp_out(o),
                "활동 기록이 있는 기회라 삭제할 수 없습니다. 진행하지 않으면 [실주]로 바꾸세요.")
    return {"ok": True}


# ---------- 활동 ----------
ACT_FIELDS = ["kind", "subject", "body", "activity_date", "customer_id", "contact_id", "opportunity_id", "lead_id", "case_id", "owner_id"]


class ActivityIn(BaseModel):
    kind: str
    subject: str = Field(min_length=1, max_length=200)
    body: str | None = None
    activity_date: date
    customer_id: int | None = None
    contact_id: int | None = None
    opportunity_id: int | None = None
    case_id: int | None = None  # 고객 문의에 붙이면 거래처는 그 문의의 거래처
    lead_id: int | None = None  # 리드에 붙이면 거래처 없이도 기록 (전환하면 거래처·연락처로 옮김)
    owner_id: int | None = None
    is_done: bool | None = None  # 비우면: 할 일은 미완료, 나머지는 완료


class DoneIn(BaseModel):
    is_done: bool


def _act_out(a: SalesActivity, names: dict | None = None, labels: dict | None = None) -> dict:
    labels = labels or {}
    return {f: getattr(a, f) for f in ACT_FIELDS} | {
        "id": a.id, "is_done": a.is_done, "done_at": a.done_at, "created_at": a.created_at,
        "kind_label": ACTIVITY_KINDS.get(a.kind, a.kind),
        "overdue": a.kind == "task" and not a.is_done and a.activity_date < today_kst(),
        "owner_name": (names or {}).get(a.owner_id),
        "customer_name": labels.get(("c", a.customer_id)), "contact_name": labels.get(("x", a.contact_id)),
        "opportunity_name": labels.get(("o", a.opportunity_id)), "lead_name": labels.get(("l", a.lead_id)),
        "case_label": labels.get(("k", a.case_id)), "email_to": a.email_to, "email_cc": a.email_cc}


def _labels(db: Session, acts: list[SalesActivity]) -> dict:
    out = {}
    cids = {a.customer_id for a in acts if a.customer_id}
    xids = {a.contact_id for a in acts if a.contact_id}
    oids = {a.opportunity_id for a in acts if a.opportunity_id}
    if cids:
        out |= {("c", i): n for i, n in db.execute(select(Customer.id, Customer.name).where(Customer.id.in_(cids)))}
    if xids:
        out |= {("x", i): n for i, n in db.execute(select(SalesContact.id, SalesContact.name).where(SalesContact.id.in_(xids)))}
    kids = {a.case_id for a in acts if a.case_id}
    if kids:
        out |= {("k", i): f"{no} {sub}" for i, no, sub in db.execute(select(SalesCase.id, SalesCase.case_no, SalesCase.subject)
                                                                    .where(SalesCase.id.in_(kids)))}
    lids = {a.lead_id for a in acts if a.lead_id}
    if lids:
        out |= {("l", i): f"{c} {n}" for i, n, c in db.execute(select(SalesLead.id, SalesLead.name, SalesLead.company)
                                                               .where(SalesLead.id.in_(lids)))}
    if oids:
        out |= {("o", i): n for i, n in db.execute(select(SalesOpportunity.id, SalesOpportunity.name)
                                                   .where(SalesOpportunity.id.in_(oids)))}
    return out


def _acts_out(db: Session, acts: list[SalesActivity]) -> list[dict]:
    names = _names(db, [a.owner_id for a in acts])
    labels = _labels(db, acts)
    return [_act_out(a, names, labels) for a in acts]


def _get_act(db: Session, aid: int) -> SalesActivity:
    a = db.get(SalesActivity, aid)
    if not a:
        raise HTTPException(404, "활동을 찾을 수 없습니다.")
    return a


def _apply_act(db: Session, a: SalesActivity, data: ActivityIn) -> None:
    if data.kind not in ACTIVITY_KINDS:
        raise HTTPException(400, "활동 종류를 확인하세요.")
    _owner_ok(db, data.owner_id, a.owner_id)
    cid = data.customer_id
    if data.opportunity_id:  # 영업기회에 붙이면 거래처는 그 영업기회의 거래처
        o = _get_opp(db, data.opportunity_id)
        if cid and cid != o.customer_id:
            raise HTTPException(400, "기회의 계정과 다른 계정입니다.")
        cid = o.customer_id
    if data.contact_id:
        x = _get_contact(db, data.contact_id)
        if cid and cid != x.customer_id:
            raise HTTPException(400, "연락처의 계정과 다른 계정입니다.")
        cid = x.customer_id
    if data.case_id:
        k = db.get(SalesCase, data.case_id)
        if not k:
            raise HTTPException(400, "VOC를 찾을 수 없습니다.")
        if cid and cid != k.customer_id:
            raise HTTPException(400, "VOC의 계정과 다른 계정입니다.")
        cid = k.customer_id
    lead = db.get(SalesLead, data.lead_id) if data.lead_id else None
    if data.lead_id and not lead:
        raise HTTPException(400, "리드를 찾을 수 없습니다.")
    if lead and lead.status == "converted" and not cid:  # 전환된 리드의 활동은 거래처로
        cid = lead.converted_customer_id
    if not cid and not lead:
        raise HTTPException(400, "계정·연락처·기회·VOC·리드 중 하나에 연결하세요.")
    if cid:
        _customer(db, cid)
    for f in ACT_FIELDS:
        setattr(a, f, _clean(getattr(data, f)))
    a.customer_id = cid
    done = data.is_done if data.is_done is not None else (a.is_done if a.id else data.kind != "task")
    if done and not a.done_at:
        a.done_at = now_utc()
    if not done:
        a.done_at = None
    a.is_done = done


@router.get("/activities")
def list_activities(customer_id: int | None = None, contact_id: int | None = None, opportunity_id: int | None = None,
                    lead_id: int | None = None, case_id: int | None = None, owner_id: int | None = None, kind: str | None = None, open_tasks: bool = False, limit: int = 200,
                    db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    stmt = select(SalesActivity).order_by(SalesActivity.activity_date.desc(), SalesActivity.id.desc()).limit(min(limit, 1000))
    if customer_id:
        stmt = stmt.where(SalesActivity.customer_id == customer_id)
    if contact_id:
        stmt = stmt.where(SalesActivity.contact_id == contact_id)
    if opportunity_id:
        stmt = stmt.where(SalesActivity.opportunity_id == opportunity_id)
    if lead_id:
        stmt = stmt.where(SalesActivity.lead_id == lead_id)
    if case_id:
        stmt = stmt.where(SalesActivity.case_id == case_id)
    if owner_id:
        stmt = stmt.where(SalesActivity.owner_id == owner_id)
    if kind:
        stmt = stmt.where(SalesActivity.kind == kind)
    if open_tasks:
        stmt = stmt.where(SalesActivity.kind == "task", SalesActivity.is_done.is_(False)).order_by(None).order_by(
            SalesActivity.activity_date, SalesActivity.id)
    rows = db.scalars(stmt).all()
    sf = sf_owners(db, "Task", rows) | sf_owners(db, "Event", rows)
    return [x | {"sf_owner_name": sf.get(x["id"])} for x in _acts_out(db, rows)]


@router.get("/activities-page")
def activities_page(q: str | None = None, owner_id: int | None = None, kind: str | None = None, status: str | None = None,
                    date_from: date | None = None, date_to: date | None = None, offset: int = 0, limit: int = 50,
                    db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """[추가] 활동 목록 화면용: 만 건이 넘어도 서버에서 검색·쪽 나누기. status: open(안 끝난 할 일) | overdue(기한 지난 할 일)."""
    A = SalesActivity
    stmt = select(A).outerjoin(Customer, A.customer_id == Customer.id).outerjoin(SalesLead, A.lead_id == SalesLead.id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(A.subject.ilike(like), A.body.ilike(like), Customer.name.ilike(like), SalesLead.company.ilike(like)))
    if owner_id:
        stmt = stmt.where(A.owner_id == owner_id)
    if kind:
        stmt = stmt.where(A.kind == kind)
    if status in ("open", "overdue"):
        stmt = stmt.where(A.kind == "task", A.is_done.is_(False))
        if status == "overdue":
            stmt = stmt.where(A.activity_date < today_kst())
    if date_from:
        stmt = stmt.where(A.activity_date >= date_from)
    if date_to:
        stmt = stmt.where(A.activity_date <= date_to)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.order_by(A.activity_date.desc(), A.id.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 200))).all()
    return {"total": total, "rows": _acts_out(db, rows)}


@router.post("/activities")
def create_activity(data: ActivityIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    a = SalesActivity(created_by=me.id)
    if data.owner_id is None and me.role in SALES_OWNER_ROLES:
        data.owner_id = me.id
    _apply_act(db, a, data)
    db.add(a)
    db.flush()
    log_change(db, me, "sales_activity", a.id, "create", None, _act_out(a))
    db.commit()
    return _acts_out(db, [a])[0]


@router.put("/activities/{aid}")
def update_activity(aid: int, data: ActivityIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    a = _get_act(db, aid)
    before = _act_out(a)
    _apply_act(db, a, data)
    log_change(db, me, "sales_activity", a.id, "update", before, _act_out(a))
    db.commit()
    return _acts_out(db, [a])[0]


@router.post("/activities/{aid}/done")
def activity_done(aid: int, data: DoneIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    a = _get_act(db, aid)
    if a.is_done != data.is_done:
        log_change(db, me, "sales_activity", a.id, "status", {"is_done": a.is_done}, {"is_done": data.is_done})
        a.is_done = data.is_done
        a.done_at = now_utc() if data.is_done else None
        db.commit()
    return _acts_out(db, [a])[0]


@router.delete("/activities/{aid}")
def delete_activity(aid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    a = _get_act(db, aid)
    hard_delete(db, me, a, "sales_activity", _act_out(a))
    return {"ok": True}


# ---------- 홈 ----------
def _by_currency(rows) -> dict[str, float]:
    out: dict[str, float] = {}
    for cur, amt in rows:
        out[cur] = out.get(cur, 0) + float(amt or 0)
    return out


@router.get("/home")
def home(owner_id: int | None = None, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    """owner_id 없으면 전체, 있으면 그 담당자 기준."""
    today = today_kst()
    month_start = today.replace(day=1)
    q_start = date(today.year, (today.month - 1) // 3 * 3 + 1, 1)
    own = (lambda col: col == owner_id) if owner_id else (lambda col: true())  # noqa: E731
    O = SalesOpportunity

    def won_since(start: date):
        return _by_currency(db.execute(select(O.currency, func.sum(O.amount))
                                       .where(O.stage == "won", O.close_date >= start, O.close_date <= today, own(O.owner_id))
                                       .group_by(O.currency)))

    pipeline = []
    for key, (label, _) in OPP_STAGES.items():
        if key in OPP_CLOSED:
            continue
        rows = db.execute(select(O.currency, func.count(), func.sum(O.amount))
                          .where(O.stage == key, own(O.owner_id)).group_by(O.currency)).all()
        pipeline.append({"stage": key, "label": label, "count": sum(n for _, n, _ in rows),
                         "amount": {cur: float(a or 0) for cur, _, a in rows}})
    open_opps = db.scalars(select(O).where(O.stage.not_in(OPP_CLOSED), own(O.owner_id))
                           .order_by(O.close_date, O.id).limit(10)).all()
    names = _names(db, [o.owner_id for o in open_opps])
    tasks = db.scalars(select(SalesActivity).where(SalesActivity.kind == "task", SalesActivity.is_done.is_(False),
                                                   SalesActivity.activity_date <= today + timedelta(days=7),
                                                   own(SalesActivity.owner_id))
                       .order_by(SalesActivity.activity_date, SalesActivity.id).limit(20)).all()
    recent = db.scalars(select(SalesActivity).where(SalesActivity.is_done.is_(True), own(SalesActivity.owner_id))
                        .order_by(SalesActivity.activity_date.desc(), SalesActivity.id.desc()).limit(10)).all()
    closed_q = db.execute(select(O.stage, func.count()).where(O.stage.in_(OPP_CLOSED), O.close_date >= q_start,
                                                             own(O.owner_id)).group_by(O.stage)).all()
    closed = dict(closed_q)
    won_n, lost_n = closed.get("won", 0), closed.get("lost", 0)
    return {
        "today": today,
        "won_month": won_since(month_start),
        "won_quarter": won_since(q_start),
        "win_rate_quarter": round(won_n * 100 / (won_n + lost_n)) if won_n + lost_n else None,
        "pipeline": pipeline,
        "open_opportunities": [_opp_out(o, names) for o in open_opps],
        "overdue_opportunities": db.scalar(select(func.count()).select_from(O).where(
            O.stage.not_in(OPP_CLOSED), O.close_date < today, own(O.owner_id))) or 0,
        "tasks": _acts_out(db, tasks),
        "recent_activities": _acts_out(db, recent),
    }
