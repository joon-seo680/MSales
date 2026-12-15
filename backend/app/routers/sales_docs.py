"""M.SALES 2단계: 제품·가격표, 견적서(PDF·메일), 수주 (M.MFG 판매 출고와 연결).

- 제품 = M.MFG 자재 (용역 제외). 영업은 자재를 만들거나 고치지 않고, 판매 단가(가격표)만 관리한다.
- 견적: 작성중 → 발송(메일 또는 [발송 처리]) → 수주(수주서 생성, 연결된 영업기회는 수주) / 거절.
  발송한 견적을 고치면 다시 작성중이 된다 (고친 견적은 다시 보내야 하므로).
- 수주: 진행 단계(PI·생산·선적·입금)는 deals.py 가 계산한다 (docs/12). main 의 출하 수량(판매 출고 연결)은 합칠 때 main 것을 쓴다.
"""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from .. import config, deals
from ..audit import log_change
from ..clock import now_utc, today_kst
from ..database import get_db, write_lock_released
from ..deps import PERMISSIONS, SALES_OWNER_ROLES, require
from ..mailer import send_mail
from ..models import (APPROVAL_STATUS, CURRENCIES, NON_STOCK_TYPES, OPP_STAGES, ORDER_STATUS, QUOTE_STATUS, Customer, Material,
                      SalesContact, SalesOpportunity, SalesOrder, SalesOrderLine, SalesPrice, SalesQuote, SalesQuoteLine,
                      SalesQuotePacking, User)
from ..numbering import monthly_no

router = APIRouter(prefix="/sales", tags=["영업 견적·수주"])


def _q(cur: str) -> Decimal:
    return Decimal("1") if cur in ("KRW", "JPY") else Decimal("0.01")


def line_amount(qty, price, disc, cur) -> Decimal:
    v = Decimal(qty) * Decimal(price) * (Decimal(100) - Decimal(disc or 0)) / Decimal(100)
    return v.quantize(_q(cur), ROUND_HALF_UP)


def totals(amounts: list[Decimal], cur: str, tax_rate) -> dict:
    sub = sum(amounts, Decimal(0))
    tax = (sub * Decimal(tax_rate or 0) / Decimal(100)).quantize(_q(cur), ROUND_HALF_UP)
    return {"subtotal": sub, "tax": tax, "total": sub + tax}


def _clean(v):
    return (v.strip() or None) if isinstance(v, str) else v


def _cur(v: str | None) -> str:
    c = (v or "KRW").upper()
    if c not in CURRENCIES:
        raise HTTPException(400, f"통화는 {', '.join(CURRENCIES)} 중 하나입니다.")
    return c


def _mat_out(m: Material) -> dict:
    return {"id": m.id, "code": m.code, "name": m.name, "spec": m.spec, "unit": m.unit, "material_type": m.material_type}


def _user_name(db: Session, uid: int | None) -> str | None:
    u = db.get(User, uid) if uid else None  # 같은 요청 안에서는 한 번만 읽음 (목록)
    return u.name if u else None


def _owner_ok(db: Session, owner_id: int | None, current: int | None = None) -> None:
    if owner_id is None or owner_id == current:  # 원래 담당자(예전 관리자 담당)는 그대로 둘 수 있음
        return
    u = db.get(User, owner_id)
    if not u or not u.is_active or u.role not in SALES_OWNER_ROLES:
        raise HTTPException(400, "담당자는 역할이 영업인 사용자 중에서 고르세요.")


# ---------- 가격표 ----------
def current_prices(db: Session, mids: list[int], customer_id: int | None = None) -> dict[tuple, SalesPrice]:
    """(material_id, currency, customer_id|None) → 오늘 적용 중인 단가 (적용일이 가장 늦은 것)."""
    stmt = (select(SalesPrice).where(SalesPrice.material_id.in_(mids), SalesPrice.valid_from <= today_kst())
            .order_by(SalesPrice.valid_from, SalesPrice.id))
    stmt = stmt.where(or_(SalesPrice.customer_id.is_(None), SalesPrice.customer_id == customer_id)) if customer_id else \
        stmt.where(SalesPrice.customer_id.is_(None))
    out = {}
    for p in db.scalars(stmt):
        out[(p.material_id, p.currency, p.customer_id)] = p  # 뒤(늦은 적용일)가 덮어씀
    return out


def _price_out(p: SalesPrice, db: Session | None = None) -> dict:
    return {"id": p.id, "material_id": p.material_id, "customer_id": p.customer_id,
            "customer_name": p.customer.name if p.customer else None, "currency": p.currency,
            "unit_price": float(p.unit_price), "valid_from": p.valid_from, "note": p.note, "created_at": p.created_at}


@router.get("/products")
def list_products(q: str | None = None, material_type: str | None = "FG", priced: bool = False, limit: int = 300,
                  db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """제품 목록 (자재, 용역 제외) + 현재 표준 단가. material_type 비우면 모든 유형."""
    stmt = select(Material).where(Material.is_active.is_(True), Material.material_type.not_in(NON_STOCK_TYPES))
    if material_type:
        stmt = stmt.where(Material.material_type == material_type)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Material.code.ilike(like), Material.name.ilike(like), Material.spec.ilike(like)))
    if priced:
        stmt = stmt.where(Material.id.in_(select(SalesPrice.material_id)))
    mats = db.scalars(stmt.order_by(Material.name, Material.spec).limit(min(limit, 1000))).all()
    ids = [m.id for m in mats]
    prices = current_prices(db, ids)
    out = []
    for m in mats:
        ps = [_price_out(p) for (mid, _, cid), p in prices.items() if mid == m.id and cid is None]
        out.append(_mat_out(m) | {"prices": sorted(ps, key=lambda x: x["currency"] != "KRW")})
    return out


@router.get("/products/{mid}")
def get_product(mid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    m = db.get(Material, mid)
    if not m or m.material_type in NON_STOCK_TYPES:
        raise HTTPException(404, "제품을 찾을 수 없습니다.")
    prices = db.scalars(select(SalesPrice).where(SalesPrice.material_id == mid)
                        .order_by(SalesPrice.customer_id.is_not(None), SalesPrice.valid_from.desc(), SalesPrice.id.desc())).all()
    sales = db.execute(select(SalesOrder.id, SalesOrder.order_no, SalesOrder.order_date, Customer.name, SalesOrderLine.quantity,
                              SalesOrderLine.unit_price, SalesOrder.currency)
                       .join(SalesOrder, SalesOrderLine.order_id == SalesOrder.id).join(Customer, SalesOrder.customer_id == Customer.id)
                       .where(SalesOrderLine.material_id == mid, SalesOrder.status != "cancelled")
                       .order_by(SalesOrder.order_date.desc(), SalesOrder.id.desc()).limit(20)).all()
    cur = current_prices(db, [mid])
    return _mat_out(m) | {
        "prices": [_price_out(p) | {"current": cur.get((p.material_id, p.currency, None)) is p} for p in prices],
        "recent_sales": [{"order_id": i, "order_no": no, "order_date": d, "customer": c, "quantity": float(qty), "unit_price": float(pr),
                          "currency": cy} for i, no, d, c, qty, pr, cy in sales],
    }


@router.get("/price")
def suggest_price(material_id: int, currency: str = "KRW", customer_id: int | None = None,
                  db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """견적 단가 제안: 거래처 특별 단가 → 표준 단가 → 이 거래처 최근 판매가."""
    cur = _cur(currency)
    ps = current_prices(db, [material_id], customer_id)
    p = (customer_id and ps.get((material_id, cur, customer_id))) or ps.get((material_id, cur, None))
    last = None
    if customer_id:
        r = db.execute(select(SalesOrderLine.unit_price, SalesOrder.order_date).join(SalesOrder, SalesOrderLine.order_id == SalesOrder.id)
                       .where(SalesOrderLine.material_id == material_id, SalesOrder.customer_id == customer_id, SalesOrder.currency == cur,
                              SalesOrder.status != "cancelled").order_by(SalesOrder.order_date.desc(), SalesOrder.id.desc()).limit(1)).first()
        if r:
            last = {"unit_price": float(r[0]), "order_date": r[1]}
    if p:
        return {"unit_price": float(p.unit_price), "source": "customer" if p.customer_id else "standard", "last_sale": last}
    return {"unit_price": last["unit_price"] if last else None, "source": "last_sale" if last else None, "last_sale": last}


class PriceIn(BaseModel):
    material_id: int
    customer_id: int | None = None
    currency: str = "KRW"
    unit_price: Decimal = Field(ge=0)
    valid_from: date
    note: str | None = Field(default=None, max_length=200)


@router.post("/prices")
def add_price(data: PriceIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    m = db.get(Material, data.material_id)
    if not m or m.material_type in NON_STOCK_TYPES:
        raise HTTPException(400, "제품을 확인하세요.")
    if data.customer_id and not db.get(Customer, data.customer_id):
        raise HTTPException(400, "거래처를 확인하세요.")
    p = SalesPrice(material_id=m.id, customer_id=data.customer_id, currency=_cur(data.currency), unit_price=data.unit_price,
                   valid_from=data.valid_from, note=_clean(data.note), created_by=me.id)
    db.add(p)
    db.flush()
    log_change(db, me, "sales_price", p.id, "create", None, {"material": m.ref, **_price_out(p)})
    db.commit()
    return _price_out(p)


@router.delete("/prices/{pid}")
def delete_price(pid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    p = db.get(SalesPrice, pid)
    if not p:
        raise HTTPException(404, "단가를 찾을 수 없습니다.")
    log_change(db, me, "sales_price", p.id, "delete", _price_out(p), None)
    db.delete(p)
    db.commit()
    return {"ok": True}


# ---------- 견적 ----------
class QuoteLineIn(BaseModel):
    material_id: int
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    discount_pct: Decimal = Field(default=Decimal(0), ge=0, le=100)
    cost_price: Decimal | None = Field(default=None, ge=0)  # [추가] 원가 단가. 모르면 비움
    note: str | None = Field(default=None, max_length=200)


class QuoteIn(BaseModel):
    customer_id: int
    contact_id: int | None = None
    opportunity_id: int | None = None
    title: str | None = Field(default=None, max_length=200)
    quote_date: date
    valid_until: date | None = None
    currency: str = "KRW"
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100)  # 비우면 국내 10, 해외 0
    delivery_terms: str | None = Field(default=None, max_length=200)
    payment_terms: str | None = Field(default=None, max_length=200)
    note: str | None = None
    owner_id: int | None = None
    lines: list[QuoteLineIn] = Field(min_length=1)


def margin_out(x: SalesQuote, amounts: list[Decimal]) -> dict:
    """[추가] 마진 = 공급가액 - 원가. 원가를 모르는 줄이 하나라도 있으면 모두 None (0 으로 치지 않는다)."""
    if not x.lines or any(l.cost_price is None for l in x.lines):
        return {"cost_total": None, "margin": None, "margin_pct": None}
    cost = sum((line_amount(l.quantity, l.cost_price, 0, x.currency) for l in x.lines), Decimal(0))
    sub = sum(amounts, Decimal(0))
    return {"cost_total": float(cost), "margin": float(sub - cost), "margin_pct": round(float((sub - cost) * 100 / sub), 1) if sub else None}


def quote_out(db: Session, x: SalesQuote, full: bool = True) -> dict:
    amounts = [line_amount(l.quantity, l.unit_price, l.discount_pct, x.currency) for l in x.lines]
    order = db.scalar(select(SalesOrder).where(SalesOrder.quote_id == x.id, SalesOrder.status != "cancelled")
                      .order_by(SalesOrder.id.desc()).limit(1)) if x.status == "accepted" else None
    out = {
        "id": x.id, "quote_no": x.quote_no, "title": x.title, "status": x.status, "status_label": QUOTE_STATUS.get(x.status, x.status),
        "customer_id": x.customer_id, "customer_name": x.customer.name if x.customer else None,
        "is_foreign": bool(x.customer and x.customer.is_foreign),
        "contact_id": x.contact_id, "contact_name": x.contact.name if x.contact else None,
        "contact_email": x.contact.email if x.contact else None,
        "opportunity_id": x.opportunity_id, "opportunity_name": x.opportunity.name if x.opportunity else None,
        "quote_date": x.quote_date, "valid_until": x.valid_until, "currency": x.currency, "tax_rate": float(x.tax_rate),
        "delivery_terms": x.delivery_terms, "payment_terms": x.payment_terms, "note": x.note, "reject_reason": x.reject_reason,
        "owner_id": x.owner_id, "owner_name": _user_name(db, x.owner_id), "sent_at": x.sent_at, "decided_at": x.decided_at,
        "created_at": x.created_at, "updated_at": x.updated_at,
        "expired": x.status in ("draft", "sent") and x.valid_until is not None and x.valid_until < today_kst(),
        "order": {"id": order.id, "order_no": order.order_no} if order else None,
        **approval_out(db, x), **margin_out(x, amounts),
        **{k: float(v) for k, v in totals(amounts, x.currency, x.tax_rate).items()},
    }
    if full:
        out["lines"] = [{"id": l.id, "material_id": l.material_id, "material": _mat_out(l.material), "quantity": float(l.quantity),
                         "unit_price": float(l.unit_price), "discount_pct": float(l.discount_pct), "note": l.note,
                         "cost_price": float(l.cost_price) if l.cost_price is not None else None,
                         "amount": float(a)} for l, a in zip(x.lines, amounts)]
    return out


def _get_quote(db: Session, qid: int) -> SalesQuote:
    x = db.get(SalesQuote, qid)
    if not x:
        raise HTTPException(404, "견적을 찾을 수 없습니다.")
    return x


def _links(db: Session, customer_id: int, contact_id: int | None, opportunity_id: int | None) -> Customer:
    c = db.get(Customer, customer_id)
    if not c:
        raise HTTPException(400, "거래처를 확인하세요.")
    if contact_id:
        x = db.get(SalesContact, contact_id)
        if not x or x.customer_id != customer_id:
            raise HTTPException(400, "연락처는 같은 거래처의 담당자만 고를 수 있습니다.")
    if opportunity_id:
        o = db.get(SalesOpportunity, opportunity_id)
        if not o or o.customer_id != customer_id:
            raise HTTPException(400, "영업기회는 같은 거래처의 것만 고를 수 있습니다.")
    return c


def _check_lines(db: Session, lines) -> None:
    for i, l in enumerate(lines, 1):
        m = db.get(Material, l.material_id)
        if not m or m.material_type in NON_STOCK_TYPES:
            raise HTTPException(400, f"{i}행: 제품을 확인하세요.")


def _apply_quote(db: Session, x: SalesQuote, data: QuoteIn) -> None:
    c = _links(db, data.customer_id, data.contact_id, data.opportunity_id)
    _owner_ok(db, data.owner_id, x.owner_id)
    _check_lines(db, data.lines)
    if data.valid_until and data.valid_until < data.quote_date:
        raise HTTPException(400, "유효기간은 견적일 이후여야 합니다.")
    for f in ("customer_id", "contact_id", "opportunity_id", "title", "quote_date", "valid_until", "delivery_terms",
              "payment_terms", "note", "owner_id"):
        setattr(x, f, _clean(getattr(data, f)))
    x.currency = _cur(data.currency)
    x.tax_rate = data.tax_rate if data.tax_rate is not None else (Decimal(0) if c.is_foreign else Decimal(10))
    old = list(x.lines)
    new = []
    for i, l in enumerate(data.lines, 1):
        y = old[i - 1] if i <= len(old) else SalesQuoteLine()
        if y.id and y.material_id != l.material_id:  # 제품이 바뀐 줄의 포장 정보(중량·박스)는 맞지 않으므로 지움
            db.execute(delete(SalesQuotePacking).where(SalesQuotePacking.quote_line_id == y.id))
        y.seq, y.material_id, y.quantity, y.unit_price, y.discount_pct = i, l.material_id, l.quantity, l.unit_price, l.discount_pct
        y.note, y.cost_price = _clean(l.note), l.cost_price
        new.append(y)
    x.lines = new


def _snap(db: Session, x: SalesQuote) -> dict:
    o = quote_out(db, x)
    return {k: o[k] for k in ("quote_no", "status", "customer_name", "quote_date", "currency", "subtotal", "total")} | {
        "lines": [{"material": l["material"]["code"] or l["material"]["name"], "quantity": l["quantity"],
                   "unit_price": l["unit_price"], "discount_pct": l["discount_pct"]} for l in o["lines"]]}


@router.get("/quotes")
def list_quotes(q: str | None = None, status: str | None = None, owner_id: int | None = None, customer_id: int | None = None,
                opportunity_id: int | None = None, approval: str | None = None,
                db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    stmt = select(SalesQuote).join(Customer).options(
        joinedload(SalesQuote.customer), joinedload(SalesQuote.contact), joinedload(SalesQuote.opportunity), selectinload(SalesQuote.lines)).order_by(SalesQuote.quote_date.desc(), SalesQuote.id.desc())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(SalesQuote.quote_no.ilike(like), SalesQuote.title.ilike(like), Customer.name.ilike(like)))
    if status == "open":
        stmt = stmt.where(SalesQuote.status.in_(("draft", "sent")))
    elif status:
        stmt = stmt.where(SalesQuote.status == status)
    if owner_id:
        stmt = stmt.where(SalesQuote.owner_id == owner_id)
    if customer_id:
        stmt = stmt.where(SalesQuote.customer_id == customer_id)
    if opportunity_id:
        stmt = stmt.where(SalesQuote.opportunity_id == opportunity_id)
    if approval:  # pending: 승인 대기
        stmt = stmt.where(SalesQuote.approval_status == approval)
    return [quote_out(db, x, full=False) for x in db.scalars(stmt.limit(5000))]


@router.get("/quotes/{qid}")
def get_quote(qid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    return quote_out(db, _get_quote(db, qid))


@router.post("/quotes")
def create_quote(data: QuoteIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    if data.owner_id is None and me.role in SALES_OWNER_ROLES:
        data.owner_id = me.id
    x = SalesQuote(created_by=me.id, status="draft")
    _apply_quote(db, x, data)
    x.quote_no = monthly_no(db, "QT", data.quote_date)
    db.add(x)
    db.flush()
    log_change(db, me, "sales_quote", x.id, "create", None, _snap(db, x))
    if x.opportunity and x.opportunity.stage in ("prospecting", "proposal"):  # 견적을 내면 영업기회는 '견적' 단계로
        before = {"stage": x.opportunity.stage}
        x.opportunity.stage, x.opportunity.probability = "quote", OPP_STAGES["quote"][1]
        x.opportunity.updated_at = now_utc()
        log_change(db, me, "sales_opportunity", x.opportunity.id, "stage", before, {"stage": "quote"}, f"견적 {x.quote_no}")
    db.commit()
    return quote_out(db, x)


# ---------- 할인 승인 ----------
def max_discount(x: SalesQuote) -> Decimal:
    return max((Decimal(l.discount_pct or 0) for l in x.lines), default=Decimal(0))


def needs_approval(x: SalesQuote) -> bool:
    th = config.SALES_DISCOUNT_APPROVAL_PCT
    return th > 0 and max_discount(x) >= Decimal(str(th))


def approval_ok(x: SalesQuote) -> bool:
    """승인이 필요 없거나, 승인받은 할인율 안에 있음."""
    return not needs_approval(x) or (x.approval_status == "approved" and max_discount(x) <= (x.approved_discount or 0))


def approval_out(db: Session, x: SalesQuote) -> dict:
    return {"max_discount": float(max_discount(x)), "needs_approval": needs_approval(x), "approval_ok": approval_ok(x),
            "approval_threshold": config.SALES_DISCOUNT_APPROVAL_PCT,
            "approval_status": x.approval_status, "approval_label": APPROVAL_STATUS.get(x.approval_status),
            "approval_note": x.approval_note, "approval_comment": x.approval_comment,
            "approval_requested_at": x.approval_requested_at, "approval_requested_by_name": _user_name(db, x.approval_requested_by),
            "approved_at": x.approved_at, "approved_by_name": _user_name(db, x.approved_by),
            "approved_discount": float(x.approved_discount) if x.approved_discount is not None else None}


def _need_ok(x: SalesQuote, what: str) -> None:
    if not approval_ok(x):
        th = config.SALES_DISCOUNT_APPROVAL_PCT
        raise HTTPException(400, f"할인율 {float(max_discount(x)):g}% 견적은 {what} 전에 관리자 승인이 필요합니다 (기준 {th:g}% 이상). "
                                 "[승인 요청]을 누르세요.")


def _reset_approval(x: SalesQuote) -> str | None:
    """견적을 고친 뒤: 대기·반려는 다시 요청, 승인보다 할인을 올렸으면 다시 승인. 돌려준 값은 이력 메모."""
    if x.approval_status in ("pending", "rejected") or (x.approval_status == "approved" and not approval_ok(x)):
        old = x.approval_status
        x.approval_status = None
        x.approved_by = x.approved_at = x.approved_discount = None
        return f"할인 승인 {APPROVAL_STATUS[old]} → 다시 요청 필요"
    return None


def _editable(x: SalesQuote) -> None:
    if x.status not in ("draft", "sent"):
        raise HTTPException(400, f"{QUOTE_STATUS[x.status]} 상태의 견적은 고칠 수 없습니다. [복사]해서 새 견적을 만드세요.")


@router.put("/quotes/{qid}")
def update_quote(qid: int, data: QuoteIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_quote(db, qid)
    _editable(x)
    before = _snap(db, x)
    _apply_quote(db, x, data)
    if x.status == "sent":  # 보낸 뒤 고치면 다시 보내야 함
        x.status = "draft"
    x.updated_at = now_utc()
    db.flush()
    db.refresh(x)
    memo = _reset_approval(x)
    log_change(db, me, "sales_quote", x.id, "update", before, _snap(db, x), memo)
    db.commit()
    return quote_out(db, x)


@router.post("/quotes/{qid}/copy")
def copy_quote(qid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """같은 내용으로 새 견적 (수정 견적·재견적). 날짜는 오늘, 유효기간은 같은 길이만큼."""
    src = _get_quote(db, qid)
    today = today_kst()
    valid = today + (src.valid_until - src.quote_date) if src.valid_until else None
    x = SalesQuote(created_by=me.id, status="draft", quote_no=monthly_no(db, "QT", today), quote_date=today, valid_until=valid,
                   owner_id=src.owner_id if src.owner_id else (me.id if me.role in SALES_OWNER_ROLES else None))
    for f in ("customer_id", "contact_id", "opportunity_id", "title", "currency", "tax_rate", "delivery_terms", "payment_terms", "note"):
        setattr(x, f, getattr(src, f))
    x.lines = [SalesQuoteLine(seq=l.seq, material_id=l.material_id, quantity=l.quantity, unit_price=l.unit_price,
                              discount_pct=l.discount_pct, cost_price=l.cost_price, note=l.note) for l in src.lines]
    db.add(x)
    db.flush()
    log_change(db, me, "sales_quote", x.id, "create", None, _snap(db, x), f"{src.quote_no} 복사")
    db.commit()
    return quote_out(db, x)


@router.delete("/quotes/{qid}")
def delete_quote(qid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_quote(db, qid)
    if x.status == "accepted":
        raise HTTPException(400, "수주된 견적은 삭제할 수 없습니다. (수주서에서 취소)")
    log_change(db, me, "sales_quote", x.id, "delete", _snap(db, x), None)
    db.delete(x)
    db.commit()
    return {"ok": True}


@router.get("/quotes/{qid}/pdf")
def quote_pdf_file(qid: int, lang: str | None = None, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    from ..quote_pdf import quote_pdf
    x = _get_quote(db, qid)
    return Response(quote_pdf(quote_out(db, x), lang), media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename={x.quote_no}.pdf"})


class QuoteMailIn(BaseModel):
    to: list[str] = Field(min_length=1)
    cc: list[str] = []
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = None
    lang: str | None = None


def _mark_sent(db: Session, me: User, x: SalesQuote, how: str) -> None:
    x.sent_at = now_utc()
    if x.status == "draft":
        log_change(db, me, "sales_quote", x.id, "status", {"status": "draft"}, {"status": "sent"}, how)
        x.status = "sent"
    else:
        log_change(db, me, "sales_quote", x.id, "send", None, {"how": how})


@router.post("/quotes/{qid}/send-email")
def send_quote(qid: int, data: QuoteMailIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    from ..quote_pdf import quote_pdf
    x = _get_quote(db, qid)
    _editable(x)
    _need_ok(x, "발송")
    to = [a.strip() for a in data.to if a.strip()]
    cc = [a.strip() for a in data.cc if a.strip() and a.strip().lower() not in {t.lower() for t in to}]
    bad = [a for a in to + cc if "@" not in a]
    if not to or bad:
        raise HTTPException(400, f"이메일 주소를 확인하세요: {', '.join(bad) or '받는 사람 없음'}")
    send_as_user = config.MAIL_METHOD == "graph" and config.GRAPH_SEND_AS_USER
    if send_as_user and not me.email:
        raise HTTPException(400, "내 이메일이 등록되어 있지 않습니다. 사용자·권한에서 이메일을 등록한 뒤 보내세요.")
    o = quote_out(db, x)
    eng = (data.lang or ("en" if o["is_foreign"] else "ko")) == "en"
    subject = data.subject or (f"[Quotation] {x.quote_no} - {config.COMPANY_NAME_EN}" if eng
                               else f"[견적서] {x.quote_no}{' ' + x.title if x.title else ''} - {config.COMPANY_NAME}")
    body = data.body or (f"Dear {o['contact_name'] or 'Sir/Madam'},\n\nPlease find attached our quotation {x.quote_no}.\n\nBest regards,\n{me.name}"
                         if eng else f"{o['customer_name']} {o['contact_name'] + ' ' if o['contact_name'] else ''}담당자님,\n\n"
                         f"견적서 {x.quote_no} 를 첨부와 같이 보내드립니다.\n\n감사합니다.\n{me.name} 드림")
    pdf = quote_pdf(o, data.lang)
    err = None
    with write_lock_released(db):  # 메일 보내는 동안 다른 사용자의 저장을 막지 않음
        try:
            send_mail(to, cc, subject, body, pdf, f"{x.quote_no}.pdf",
                      reply_to=None if send_as_user else me.email, sender=me.email if send_as_user else None)
        except Exception as e:
            err = str(e)
    x = _get_quote(db, qid)
    if err:
        log_change(db, me, "sales_quote", x.id, "send_fail", None, {"to": to, "error": err})
        db.commit()
        raise HTTPException(400, f"메일 발송 실패: {err}")
    _mark_sent(db, me, x, f"메일: {', '.join(to + cc)}")
    from .sales_service import record_mail  # 보낸 견적 메일도 거래처·영업기회 활동에 남김
    record_mail(db, me, to=to, cc=cc, subject=subject, body=body, customer_id=x.customer_id, contact_id=x.contact_id,
                opportunity_id=x.opportunity_id, files=[f"{x.quote_no}.pdf"])
    db.commit()
    return quote_out(db, x)


@router.post("/quotes/{qid}/mark-sent")
def mark_sent(qid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """메일 외 방법(직접 전달·팩스·메신저)으로 보낸 경우."""
    x = _get_quote(db, qid)
    _editable(x)
    _need_ok(x, "발송")
    _mark_sent(db, me, x, "직접 발송 처리")
    db.commit()
    return quote_out(db, x)


class AcceptIn(BaseModel):
    order_date: date
    due_date: date | None = None
    customer_po_no: str | None = Field(default=None, max_length=100)
    note: str | None = None


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


@router.post("/quotes/{qid}/accept")
def accept_quote(qid: int, data: AcceptIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """수주: 수주서를 만들고, 연결된 영업기회는 수주(금액 = 견적 공급가액)."""
    x = _get_quote(db, qid)
    _editable(x)
    _need_ok(x, "수주")
    o = SalesOrder(order_no=monthly_no(db, "SO", data.order_date), customer_id=x.customer_id, quote_id=x.id,
                   opportunity_id=x.opportunity_id, customer_po_no=_clean(data.customer_po_no), order_date=data.order_date,
                   due_date=data.due_date, currency=x.currency, tax_rate=x.tax_rate, note=_clean(data.note),
                   owner_id=x.owner_id, created_by=me.id, status="open")
    o.lines = [SalesOrderLine(seq=l.seq, material_id=l.material_id, quantity=l.quantity, note=l.note,
                              unit_price=(Decimal(l.unit_price) * (100 - Decimal(l.discount_pct)) / 100).quantize(Decimal("0.000001")))
               for l in x.lines]
    db.add(o)
    before = x.status
    x.status, x.decided_at = "accepted", now_utc()
    db.flush()
    log_change(db, me, "sales_quote", x.id, "status", {"status": before}, {"status": "accepted", "order_no": o.order_no})
    log_change(db, me, "sales_order", o.id, "create", None, order_snap(db, o), f"견적 {x.quote_no} 수주")
    opp = x.opportunity
    if opp and opp.stage not in ("won",):
        b = {"stage": opp.stage, "amount": float(opp.amount), "currency": opp.currency}
        opp.stage, opp.probability, opp.closed_at, opp.close_date = "won", 100, now_utc(), data.order_date
        opp.amount, opp.currency, opp.lost_reason, opp.updated_at = Decimal(quote_out(db, x)["subtotal"]), x.currency, None, now_utc()
        log_change(db, me, "sales_opportunity", opp.id, "stage", b,
                   {"stage": "won", "amount": float(opp.amount), "currency": opp.currency}, f"견적 {x.quote_no} 수주")
    db.commit()
    return {"quote": quote_out(db, x), "order": order_out(db, o)}


@router.post("/quotes/{qid}/reject")
def reject_quote(qid: int, data: ReasonIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_quote(db, qid)
    _editable(x)
    log_change(db, me, "sales_quote", x.id, "status", {"status": x.status}, {"status": "rejected"}, data.reason)
    x.status, x.reject_reason, x.decided_at = "rejected", data.reason.strip(), now_utc()
    db.commit()
    return quote_out(db, x)


@router.post("/quotes/{qid}/reopen")
def reopen_quote(qid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """거절한 견적을 다시 작성중으로."""
    x = _get_quote(db, qid)
    if x.status != "rejected":
        raise HTTPException(400, "거절한 견적만 되돌릴 수 있습니다.")
    log_change(db, me, "sales_quote", x.id, "status", {"status": "rejected"}, {"status": "draft"})
    x.status, x.reject_reason, x.decided_at = "draft", None, None
    db.commit()
    return quote_out(db, x)


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=300)


@router.post("/quotes/{qid}/request-approval")
def request_approval(qid: int, data: NoteIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    x = _get_quote(db, qid)
    _editable(x)
    if not needs_approval(x):
        raise HTTPException(400, f"할인율이 기준({config.SALES_DISCOUNT_APPROVAL_PCT:g}%)보다 낮아 승인이 필요 없습니다.")
    if x.approval_status == "pending":
        raise HTTPException(400, "이미 승인 대기 중입니다.")
    if approval_ok(x):
        raise HTTPException(400, "이미 승인된 견적입니다.")
    log_change(db, me, "sales_quote", x.id, "approval", {"approval_status": x.approval_status},
               {"approval_status": "pending", "max_discount": float(max_discount(x))}, _clean(data.note))
    x.approval_status, x.approval_requested_by, x.approval_requested_at = "pending", me.id, now_utc()
    x.approval_note, x.approval_comment = _clean(data.note), None
    db.commit()
    _notify_approvers(db, x, me)
    return quote_out(db, x)


def _notify_approvers(db: Session, x: SalesQuote, me: User) -> None:
    """승인할 사람(관리자) 중 이메일이 있는 사람에게 알림. 메일이 안 돼도 요청은 그대로 (화면 '승인 대기'에 보임)."""
    to = [e for (e,) in db.execute(select(User.email).where(User.is_active.is_(True), User.role.in_(PERMISSIONS["sales.manage"]),
                                                        User.email.is_not(None), User.id != me.id)) if e and "@" in e]
    if not to or not (config.MAIL_OUTBOX or config.SMTP_HOST or config.MAIL_METHOD == "graph"):
        return
    o = quote_out(db, x, full=False)
    body = (f"{me.name} 님이 견적 할인 승인을 요청했습니다.\n\n견적: {x.quote_no} {x.title or ''}\n거래처: {o['customer_name']}\n"
            f"공급가액: {o['subtotal']:,.0f} {x.currency}\n최대 할인율: {o['max_discount']:g}%\n사유: {x.approval_note or '-'}\n\n"
            "M.SALES > 견적 > 승인 대기에서 승인·반려하세요.")
    with write_lock_released(db):
        try:
            send_mail(to, [], f"[M.SALES 승인 요청] {x.quote_no} 할인 {o['max_discount']:g}%", body, None, None,
                      reply_to=me.email, sender=None)
        except Exception as e:  # noqa: BLE001
            print(f"[sales] 승인 요청 메일 실패: {e}")


@router.post("/quotes/{qid}/approve")
def approve_quote(qid: int, data: NoteIn, db: Session = Depends(get_db), me: User = Depends(require("sales.manage"))):
    x = _get_quote(db, qid)
    if x.approval_status != "pending":
        raise HTTPException(400, "승인 대기 중인 견적만 승인할 수 있습니다.")
    log_change(db, me, "sales_quote", x.id, "approval", {"approval_status": "pending"},
               {"approval_status": "approved", "max_discount": float(max_discount(x))}, _clean(data.note))
    x.approval_status, x.approved_by, x.approved_at = "approved", me.id, now_utc()
    x.approved_discount, x.approval_comment = max_discount(x), _clean(data.note)
    db.commit()
    return quote_out(db, x)


@router.post("/quotes/{qid}/reject-approval")
def reject_approval(qid: int, data: ReasonIn, db: Session = Depends(get_db), me: User = Depends(require("sales.manage"))):
    x = _get_quote(db, qid)
    if x.approval_status != "pending":
        raise HTTPException(400, "승인 대기 중인 견적만 반려할 수 있습니다.")
    log_change(db, me, "sales_quote", x.id, "approval", {"approval_status": "pending"}, {"approval_status": "rejected"}, data.reason)
    x.approval_status, x.approved_by, x.approved_at, x.approval_comment = "rejected", me.id, now_utc(), data.reason.strip()
    db.commit()
    return quote_out(db, x)


# ---------- 수주 ----------
def order_out(db: Session, o: SalesOrder, full: bool = True, productions: dict | None = None) -> dict:
    """productions: 목록에서 미리 읽은 생산지시 (deals.production_map)."""
    cur = o.currency
    amounts = [(l.quantity * l.unit_price).quantize(_q(cur), ROUND_HALF_UP) for l in o.lines]
    pos = (productions if productions is not None else deals.production_map(db, [o.id])).get(o.id, [])
    out = {
        "id": o.id, "order_no": o.order_no, "status": o.status, "status_label": ORDER_STATUS.get(o.status, o.status),
        "customer_id": o.customer_id, "customer_name": o.customer.name if o.customer else None,
        "quote_id": o.quote_id, "quote_no": o.quote.quote_no if o.quote else None,
        "opportunity_id": o.opportunity_id, "opportunity_name": o.opportunity.name if o.opportunity else None,
        "customer_po_no": o.customer_po_no, "order_date": o.order_date, "due_date": o.due_date, "currency": cur,
        "tax_rate": float(o.tax_rate), "note": o.note, "close_reason": o.close_reason,
        "owner_id": o.owner_id, "owner_name": _user_name(db, o.owner_id), "created_at": o.created_at,
        "deal": deals.summary(o, pos),
        "overdue": o.status == "open" and o.shipped_date is None and o.due_date is not None and o.due_date < today_kst(),
        **{k: float(v) for k, v in totals(amounts, cur, o.tax_rate).items()},
    }
    if full:
        out["lines"] = [{"id": l.id, "material_id": l.material_id, "material": _mat_out(l.material), "quantity": float(l.quantity),
                         "unit_price": float(l.unit_price), "amount": float(a), "note": l.note} for l, a in zip(o.lines, amounts)]
    return out


def order_snap(db: Session, o: SalesOrder) -> dict:
    return {"order_no": o.order_no, "customer": o.customer.name if o.customer else o.customer_id, "order_date": o.order_date,
            "due_date": o.due_date, "currency": o.currency,
            "lines": [{"material": l.material.ref if l.material else l.material_id, "quantity": float(l.quantity),
                       "unit_price": float(l.unit_price)} for l in o.lines]}


def _get_order(db: Session, oid: int) -> SalesOrder:
    o = db.get(SalesOrder, oid)
    if not o:
        raise HTTPException(404, "수주를 찾을 수 없습니다.")
    return o


@router.get("/orders")
def list_orders(q: str | None = None, status: str | None = None, customer_id: int | None = None, owner_id: int | None = None,
                db: Session = Depends(get_db), _: User = Depends(require("order.read"))):
    stmt = select(SalesOrder).join(Customer).options(
        joinedload(SalesOrder.customer), joinedload(SalesOrder.quote), joinedload(SalesOrder.opportunity), joinedload(SalesOrder.payment_term),
        selectinload(SalesOrder.lines), selectinload(SalesOrder.installments)).order_by(SalesOrder.order_date.desc(), SalesOrder.id.desc())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(SalesOrder.order_no.ilike(like), SalesOrder.customer_po_no.ilike(like), Customer.name.ilike(like)))
    if status:
        stmt = stmt.where(SalesOrder.status == status)
    if customer_id:
        stmt = stmt.where(SalesOrder.customer_id == customer_id)
    if owner_id:
        stmt = stmt.where(SalesOrder.owner_id == owner_id)
    pos = deals.production_map(db)
    return [order_out(db, o, False, pos) for o in db.scalars(stmt.limit(5000))]


@router.get("/orders/{oid}")
def get_order(oid: int, db: Session = Depends(get_db), _: User = Depends(require("order.read"))):
    return order_out(db, _get_order(db, oid))


class OrderLineIn(BaseModel):
    material_id: int
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    note: str | None = Field(default=None, max_length=200)


class OrderIn(BaseModel):
    customer_id: int
    opportunity_id: int | None = None
    customer_po_no: str | None = Field(default=None, max_length=100)
    order_date: date
    due_date: date | None = None
    currency: str = "KRW"
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100)
    note: str | None = None
    owner_id: int | None = None
    lines: list[OrderLineIn] = Field(min_length=1)


def _apply_order(db: Session, o: SalesOrder, data: OrderIn) -> None:
    c = _links(db, data.customer_id, None, data.opportunity_id)
    _owner_ok(db, data.owner_id, o.owner_id)
    _check_lines(db, data.lines)
    if o.id and o.pi_no and data.customer_id != o.customer_id:
        raise HTTPException(400, "PI 를 발행한 수주는 거래처를 바꿀 수 없습니다.")
    if o.id and o.shipped_date:
        raise HTTPException(400, "선적 완료한 수주는 고칠 수 없습니다.")
    for f in ("customer_id", "opportunity_id", "customer_po_no", "order_date", "due_date", "note", "owner_id"):
        setattr(o, f, _clean(getattr(data, f)))
    o.currency = _cur(data.currency)
    o.tax_rate = data.tax_rate if data.tax_rate is not None else (Decimal(0) if c.is_foreign else Decimal(10))
    old = list(o.lines)
    new = []
    for i, l in enumerate(data.lines, 1):
        y = old[i - 1] if i <= len(old) else SalesOrderLine()
        y.seq, y.material_id, y.quantity, y.unit_price, y.note = i, l.material_id, l.quantity, l.unit_price, _clean(l.note)
        new.append(y)
    o.lines = new


@router.post("/orders")
def create_order(data: OrderIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """견적 없이 바로 수주 등록 (전화·메일 주문 등)."""
    if data.owner_id is None and me.role in SALES_OWNER_ROLES:
        data.owner_id = me.id
    o = SalesOrder(created_by=me.id, status="open")
    _apply_order(db, o, data)
    o.order_no = monthly_no(db, "SO", data.order_date)
    db.add(o)
    db.flush()
    log_change(db, me, "sales_order", o.id, "create", None, order_snap(db, o))
    db.commit()
    return order_out(db, o)


@router.put("/orders/{oid}")
def update_order(oid: int, data: OrderIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    o = _get_order(db, oid)
    if o.status != "open":
        raise HTTPException(400, f"{ORDER_STATUS[o.status]}된 수주는 고칠 수 없습니다. 먼저 [다시 진행]하세요.")
    before = order_snap(db, o)
    _apply_order(db, o, data)
    o.updated_at = now_utc()
    db.flush()
    db.refresh(o)
    deals.recalc(o)  # 금액이 바뀌면 입금 회차도 다시 나눔 (입금된 회차가 있으면 막음)
    log_change(db, me, "sales_order", o.id, "update", before, order_snap(db, o))
    db.commit()
    return order_out(db, o)


@router.post("/orders/{oid}/close")
def close_order(oid: int, data: ReasonIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """사람이 사유를 적고 완료 (잔량 취소 등). 선적·입금이 끝난 건은 자동으로 종결된다 (deals.sync_close)."""
    o = _get_order(db, oid)
    if o.status != "open":
        raise HTTPException(400, "진행 중인 수주만 완료할 수 있습니다.")
    log_change(db, me, "sales_order", o.id, "status", {"status": "open"}, {"status": "closed"}, data.reason)
    o.status, o.close_reason, o.updated_at, o.closed_at = "closed", data.reason.strip(), now_utc(), now_utc()
    db.commit()
    return order_out(db, o)


@router.post("/orders/{oid}/cancel")
def cancel_order(oid: int, data: ReasonIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    o = _get_order(db, oid)
    if o.status != "open":
        raise HTTPException(400, "진행 중인 수주만 취소할 수 있습니다.")
    if o.shipped_date:
        raise HTTPException(400, "선적 완료한 수주는 취소할 수 없습니다. 먼저 선적 완료를 취소하세요.")
    if any(i.paid_date for i in o.installments):
        raise HTTPException(400, "입금이 확인된 수주는 취소할 수 없습니다. 먼저 입금 확인을 취소하세요.")
    log_change(db, me, "sales_order", o.id, "status", {"status": "open"}, {"status": "cancelled"}, data.reason)
    o.status, o.close_reason, o.updated_at = "cancelled", data.reason.strip(), now_utc()
    if o.quote and o.quote.status == "accepted":  # 견적은 다시 발송 상태로 (재수주·수정 가능)
        log_change(db, me, "sales_quote", o.quote.id, "status", {"status": "accepted"}, {"status": "sent"}, f"수주 {o.order_no} 취소")
        o.quote.status, o.quote.decided_at = "sent", None
    db.commit()
    return order_out(db, o)


@router.post("/orders/{oid}/reopen")
def reopen_order(oid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    o = _get_order(db, oid)
    if o.status != "closed":
        raise HTTPException(400, "완료한 수주만 다시 진행할 수 있습니다.")
    if deals.settled(o):
        raise HTTPException(400, "선적·입금이 모두 끝나 자동 종결된 수주입니다. 선적 또는 입금 확인을 취소하면 다시 진행됩니다.")
    log_change(db, me, "sales_order", o.id, "status", {"status": "closed"}, {"status": "open"})
    o.status, o.close_reason, o.updated_at, o.closed_at = "open", None, now_utc(), None
    db.commit()
    return order_out(db, o)
