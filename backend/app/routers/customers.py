"""고객(매출처): 판매 출고의 상대와 서류(CI·PL·세금계산서 기초자료)에 찍힐 정보."""
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..audit import log_change
from ..database import get_db
from ..deps import require
from ..models import CURRENCIES, Customer, User

router = APIRouter(prefix="/customers", tags=["고객"])

FIELDS = ["name", "is_foreign", "legal_name", "biz_no", "ceo", "biz_type", "biz_item", "address", "country",
          "contact_name", "phone", "email", "currency", "payment_terms", "incoterms", "pl_merge_weight", "cipl_list", "broker_list", "note"]


def format_biz_no(v: str | None) -> str | None:
    """사업자번호: 숫자 10자리 → 000-00-00000."""
    d = re.sub(r"\D", "", v or "")
    if not (v or "").strip():
        return None
    if len(d) != 10:
        raise HTTPException(400, "사업자번호는 숫자 10자리입니다. (예: 123-45-67890)")
    return f"{d[:3]}-{d[3:5]}-{d[5:]}"


class CustomerIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    is_foreign: bool = False
    legal_name: str | None = Field(default=None, max_length=300)
    biz_no: str | None = None
    ceo: str | None = Field(default=None, max_length=100)
    biz_type: str | None = Field(default=None, max_length=100)
    biz_item: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    country: str | None = Field(default=None, max_length=100)
    contact_name: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=200)
    currency: str = "KRW"
    payment_terms: str | None = Field(default=None, max_length=200)
    incoterms: str | None = Field(default=None, max_length=50)
    pl_merge_weight: bool = False
    cipl_list: bool = False
    broker_list: bool = True  # 관세사 메일에 LIST 시트 넣기
    note: str | None = None


class ActiveIn(BaseModel):
    is_active: bool


def to_out(c: Customer) -> dict:
    return {f: getattr(c, f) for f in FIELDS} | {"id": c.id, "is_active": c.is_active, "created_at": c.created_at,
                                               "doc_name": c.legal_name or c.name}


def _get(db: Session, cid: int) -> Customer:
    c = db.get(Customer, cid)
    if not c:
        raise HTTPException(404, "고객을 찾을 수 없습니다.")
    return c


def _apply(db: Session, c: Customer, data: CustomerIn) -> None:
    for f in FIELDS:
        v = getattr(data, f)
        setattr(c, f, (v.strip() or None) if isinstance(v, str) and f != "currency" else v)
    c.name = data.name.strip()
    c.currency = (data.currency or "KRW").upper()
    if c.currency not in CURRENCIES:
        raise HTTPException(400, f"통화는 {', '.join(CURRENCIES)} 중 하나입니다.")
    c.biz_no = None if c.is_foreign else format_biz_no(c.biz_no)
    if not c.is_foreign and c.currency != "KRW":
        raise HTTPException(400, "국내 고객의 통화는 KRW 입니다.")
    dup = db.scalar(select(Customer).where(func.lower(Customer.name) == c.name.lower(), Customer.id != (c.id or 0)))
    if dup:
        raise HTTPException(409, f"같은 이름의 고객이 이미 있습니다: {dup.name}")


@router.get("")
def list_customers(q: str | None = None, include_inactive: bool = False, db: Session = Depends(get_db),
                   _: User = Depends(require("customer.read"))):
    stmt = select(Customer).order_by(Customer.is_foreign, Customer.name)
    if not include_inactive:
        stmt = stmt.where(Customer.is_active.is_(True))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Customer.name.ilike(like), Customer.legal_name.ilike(like), Customer.biz_no.ilike(like),
                              Customer.contact_name.ilike(like)))
    return [to_out(c) for c in db.scalars(stmt)]


@router.get("/{cid}")
def get_customer(cid: int, db: Session = Depends(get_db), _: User = Depends(require("customer.read"))):
    return to_out(_get(db, cid))


@router.post("")
def create_customer(data: CustomerIn, db: Session = Depends(get_db), me: User = Depends(require("customer.write"))):
    c = Customer()
    _apply(db, c, data)
    db.add(c)
    db.flush()
    log_change(db, me, "customer", c.id, "create", None, to_out(c))
    db.commit()
    return to_out(c)


@router.put("/{cid}")
def update_customer(cid: int, data: CustomerIn, db: Session = Depends(get_db), me: User = Depends(require("customer.write"))):
    c = _get(db, cid)
    before = to_out(c)
    _apply(db, c, data)
    log_change(db, me, "customer", c.id, "update", before, to_out(c))
    db.commit()
    return to_out(c)


@router.post("/{cid}/active")
def set_active(cid: int, data: ActiveIn, db: Session = Depends(get_db), me: User = Depends(require("customer.write"))):
    c = _get(db, cid)
    if c.is_active != data.is_active:
        log_change(db, me, "customer", c.id, "status", {"is_active": c.is_active}, {"is_active": data.is_active})
        c.is_active = data.is_active
        db.commit()
    return to_out(c)
