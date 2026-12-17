"""M.SALES 추가: 영업·경영지원 공유 흐름 (docs/12) — 현황 보드, 건 상세, PI 발행, 생산지시 연결, 선적·입금 확인, 결제조건.

main 에는 없는 화면이다. 영업·회계·생산·구매가 같은 화면을 본다.
"""
import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from .. import deals
from ..audit import log_change
from ..clock import now_utc, today_kst
from ..database import get_db
from ..deps import PERMISSIONS, require
from ..erp_link import cannot_create
from ..models import (DEAL_STAGES, MO_STATUS, NON_STOCK_TYPES, PAY_BASIS, ChangeLog, Customer, Material, ProductionOrder,
                      SalesDocIssue, SalesOrder, SalesOrderInstallment, SalesPaymentTerm, SalesPaymentTermLine, User)
from ..numbering import monthly_no

router = APIRouter(prefix="/sales", tags=["영업·경영지원 흐름"])


def _order(db: Session, oid: int) -> SalesOrder:
    o = db.get(SalesOrder, oid)
    if not o:
        raise HTTPException(404, "수주를 찾을 수 없습니다.")
    return o


def _live(o: SalesOrder) -> None:
    if o.status == "cancelled":
        raise HTTPException(400, "취소한 수주입니다.")


def _not_future(d: date, what: str) -> None:
    if d > today_kst():
        raise HTTPException(400, f"{what}은 오늘보다 뒤일 수 없습니다.")


# ---------- 결제조건 ----------
class TermLineIn(BaseModel):
    label: str = Field(min_length=1, max_length=50)
    pct: Decimal = Field(gt=0, le=100, max_digits=5, decimal_places=2)
    basis: str
    days: int = Field(default=0, ge=0, le=365)


class TermIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=300)
    is_active: bool = True
    lines: list[TermLineIn] = Field(min_length=1, max_length=10)


def term_out(t: SalesPaymentTerm) -> dict:
    return {"id": t.id, "name": t.name, "note": t.note, "is_active": t.is_active,
            "lines": [{"label": l.label, "pct": float(l.pct), "basis": l.basis, "basis_label": PAY_BASIS[l.basis], "days": l.days} for l in t.lines]}


def _apply_term(db: Session, t: SalesPaymentTerm, data: TermIn) -> None:
    if sum((l.pct for l in data.lines), Decimal(0)) != 100:
        raise HTTPException(400, "회차 비율의 합계는 100% 여야 합니다.")
    if any(l.basis not in PAY_BASIS for l in data.lines):
        raise HTTPException(400, "기준일은 PI 발행일 또는 선적일입니다.")
    name = data.name.strip()
    if db.scalar(select(SalesPaymentTerm).where(SalesPaymentTerm.name == name, SalesPaymentTerm.id != (t.id or 0))):
        raise HTTPException(409, "같은 이름의 결제조건이 이미 있습니다.")
    t.name, t.note, t.is_active = name, (data.note or "").strip() or None, data.is_active
    t.lines = [SalesPaymentTermLine(seq=i, label=l.label.strip(), pct=l.pct, basis=l.basis, days=l.days) for i, l in enumerate(data.lines, 1)]


@router.get("/payment-terms")
def list_terms(include_inactive: bool = False, db: Session = Depends(get_db), _: User = Depends(require("deal.read"))):
    stmt = select(SalesPaymentTerm).options(selectinload(SalesPaymentTerm.lines)).order_by(SalesPaymentTerm.id)
    if not include_inactive:
        stmt = stmt.where(SalesPaymentTerm.is_active.is_(True))
    return [term_out(t) for t in db.scalars(stmt)]


@router.post("/payment-terms")
def add_term(data: TermIn, db: Session = Depends(get_db), me: User = Depends(require("deal.write"))):
    t = SalesPaymentTerm()
    _apply_term(db, t, data)
    db.add(t)
    db.flush()
    log_change(db, me, "sales_payment_term", t.id, "create", None, term_out(t))
    db.commit()
    return term_out(t)


@router.put("/payment-terms/{tid}")
def update_term(tid: int, data: TermIn, db: Session = Depends(get_db), me: User = Depends(require("deal.write"))):
    """틀을 고쳐도 이미 이 조건으로 만든 수주의 회차는 그대로다."""
    t = db.get(SalesPaymentTerm, tid)
    if not t:
        raise HTTPException(404, "결제조건을 찾을 수 없습니다.")
    before = term_out(t)
    _apply_term(db, t, data)
    log_change(db, me, "sales_payment_term", t.id, "update", before, term_out(t))
    db.commit()
    return term_out(t)


# ---------- 현황 보드 ----------
@router.get("/deals")
def board(stage: str | None = None, overdue: bool = False, owner_id: int | None = None, q: str | None = None,
          include_done: bool = False, db: Session = Depends(get_db), _: User = Depends(require("deal.read"))):
    """건마다 한 줄. stage 를 고르지 않으면 종결·취소는 include_done 일 때만 보인다."""
    if stage and stage not in DEAL_STAGES:
        raise HTTPException(400, "단계를 확인하세요.")
    stmt = (select(SalesOrder).join(Customer).options(joinedload(SalesOrder.customer), selectinload(SalesOrder.lines),
                                                      selectinload(SalesOrder.installments), joinedload(SalesOrder.payment_term))
            .order_by(SalesOrder.order_date.desc(), SalesOrder.id.desc()))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(SalesOrder.order_no.ilike(like), SalesOrder.pi_no.ilike(like), SalesOrder.customer_po_no.ilike(like),
                              Customer.name.ilike(like)))
    if owner_id:
        stmt = stmt.where(SalesOrder.owner_id == owner_id)
    orders = db.scalars(stmt).all()
    pos = deals.production_map(db)
    names = dict(db.execute(select(User.id, User.name)).all())
    today = today_kst()
    rows, counts, late = [], {k: 0 for k in DEAL_STAGES}, 0
    for o in orders:
        s = deals.summary(o, pos.get(o.id, []), today)
        counts[s["stage"]] += 1
        late += s["overdue"]
        if stage and s["stage"] != stage or overdue and not s["overdue"]:
            continue
        if not stage and not include_done and s["stage"] in ("done", "cancelled"):
            continue
        rows.append({"id": o.id, "order_no": o.order_no, "customer_id": o.customer_id, "customer_name": o.customer.name,
                     "customer_po_no": o.customer_po_no, "order_date": o.order_date, "currency": o.currency,
                     "total": float(deals.order_total(o)), "owner_id": o.owner_id, "owner_name": names.get(o.owner_id), **s})
    return {"today": today, "stages": DEAL_STAGES, "counts": counts, "overdue_count": late, "rows": rows}


def _po_out(p: ProductionOrder) -> dict:
    return {"id": p.id, "order_no": p.order_no, "material": p.material.ref, "material_name": p.material.name, "material_id": p.material_id,
            "quantity": float(p.quantity), "unit": p.unit, "planned_start": p.planned_start, "planned_end": p.planned_end,
            "spec_note": p.spec_note, "note": p.note, "status": p.status, "status_label": MO_STATUS.get(p.status, p.status),
            "approved_at": p.approved_at, "completed_at": p.completed_at, "sales_order_id": p.sales_order_id,
            "ready": bool((p.spec_note or "").strip() and p.planned_end)}


LOG_LABEL = {"create": "수주 등록", "update": "수주 수정", "status": "상태 변경", "pi": "PI 발행", "term": "결제조건 변경",
             "production": "생산지시 연결", "production_unlink": "생산지시 연결 해제", "produced": "생산완료",
             "shipped": "선적 완료", "shipped_cancel": "선적 완료 취소", "paid": "입금 확인", "paid_cancel": "입금 확인 취소"}


def detail(db: Session, o: SalesOrder, me: User) -> dict:
    db.flush()
    pos = deals.production_map(db, [o.id]).get(o.id, [])
    names = dict(db.execute(select(User.id, User.name)).all())
    logs = db.scalars(select(ChangeLog).where(ChangeLog.entity == "sales_order", ChangeLog.entity_id == o.id).order_by(ChangeLog.id.desc())).all()
    u = deals.unit(o.currency)
    s = deals.summary(o, pos)
    by_id = {i.id: i for i in o.installments}
    for x in s["installments"]:
        i = by_id[x["id"]]
        x["paid_by_name"], x["paid_at"] = names.get(i.paid_by), i.paid_at
    docs = db.scalars(select(SalesDocIssue).where(SalesDocIssue.quote_id == o.quote_id).order_by(SalesDocIssue.id.desc())).all() if o.quote_id else []

    def can(p):
        return me.role in PERMISSIONS[p]

    return {
        "id": o.id, "order_no": o.order_no, "status": o.status, "close_reason": o.close_reason, "customer_id": o.customer_id,
        "customer_name": o.customer.name, "is_foreign": o.customer.is_foreign, "customer_po_no": o.customer_po_no,
        "order_date": o.order_date, "due_date": o.due_date, "currency": o.currency, "tax_rate": float(o.tax_rate),
        "total": float(deals.order_total(o)), "note": o.note, "owner_id": o.owner_id, "owner_name": names.get(o.owner_id),
        "quote_id": o.quote_id, "quote_no": o.quote.quote_no if o.quote else None, "quote_date": o.quote.quote_date if o.quote else None,
        "opportunity_id": o.opportunity_id, "opportunity_name": o.opportunity.name if o.opportunity else None,
        "lines": [{"id": l.id, "material_id": l.material_id, "material": l.material.ref, "name": l.material.name, "spec": l.material.spec,
                   "unit": l.material.unit, "quantity": float(l.quantity), "unit_price": float(l.unit_price),
                   "amount": float((Decimal(l.quantity) * Decimal(l.unit_price)).quantize(u, ROUND_HALF_UP))} for l in o.lines],
        **s, "pi_by_name": names.get(o.pi_by), "shipped_by_name": names.get(o.shipped_by), "shipped_at": o.shipped_at,
        "productions": [_po_out(p) for p in pos],
        "docs": [{"id": d.id, "doc_type": d.doc_type, "lang": d.lang, "file_name": d.file_name, "by": names.get(d.created_by), "at": d.created_at}
                 for d in docs],
        "timeline": [{"id": g.id, "action": g.action, "label": LOG_LABEL.get(g.action, g.action), "reason": g.reason,
                      "after": json.loads(g.after) if g.after and g.action not in ("create", "update") else None,
                      "by": names.get(g.user_id), "at": g.created_at} for g in logs],
        "can": {"pi": can("deal.write"), "ship": can("deal.ship"), "paid": can("deal.paid"), "production": can("mo.write")},
    }


@router.get("/deals/{oid}")
def get_deal(oid: int, db: Session = Depends(get_db), me: User = Depends(require("deal.read"))):
    return detail(db, _order(db, oid), me)


# ---------- 3. PI 발행 · 결제조건 ----------
class PiIn(BaseModel):
    pi_date: date
    payment_term_id: int


def _term(db: Session, tid: int) -> SalesPaymentTerm:
    t = db.get(SalesPaymentTerm, tid)
    if not t:
        raise HTTPException(400, "결제조건을 고르세요.")
    return t


@router.post("/deals/{oid}/pi")
def issue_pi(oid: int, data: PiIn, db: Session = Depends(get_db), me: User = Depends(require("deal.write"))):
    """PI 번호를 매기고(월은 PI 발행일 기준) 결제조건으로 입금 회차를 만든다."""
    o = _order(db, oid)
    _live(o)
    if o.status != "open":
        raise HTTPException(400, "진행 중인 수주만 PI 를 발행할 수 있습니다.")
    if o.pi_no:
        raise HTTPException(400, f"이미 PI 를 발행했습니다: {o.pi_no}")
    _not_future(data.pi_date, "PI 발행일")
    t = _term(db, data.payment_term_id)
    o.pi_no, o.pi_date, o.pi_by = monthly_no(db, "PI", data.pi_date), data.pi_date, me.id
    deals.set_term(db, o, t)
    log_change(db, me, "sales_order", o.id, "pi", None, {"pi_no": o.pi_no, "pi_date": o.pi_date, "payment_term": t.name})
    db.commit()
    db.refresh(o)
    return detail(db, o, me)


class TermPick(BaseModel):
    payment_term_id: int


@router.post("/deals/{oid}/term")
def change_term(oid: int, data: TermPick, db: Session = Depends(get_db), me: User = Depends(require("deal.write"))):
    o = _order(db, oid)
    _live(o)
    if not o.pi_no:
        raise HTTPException(400, "PI 를 발행할 때 결제조건을 고르세요.")
    t = _term(db, data.payment_term_id)
    before = o.payment_term.name if o.payment_term else None
    deals.set_term(db, o, t)
    log_change(db, me, "sales_order", o.id, "term", {"payment_term": before}, {"payment_term": t.name})
    db.commit()
    db.refresh(o)
    return detail(db, o, me)


# ---------- 4·5. 생산지시 ----------
class ProductionIn(BaseModel):
    material_id: int
    quantity: Decimal = Field(gt=0)
    planned_start: date
    planned_end: date | None = None
    spec_note: str | None = None
    note: str | None = None
    sales_order_id: int | None = None


class LinkIn(BaseModel):
    sales_order_id: int | None = None


@router.get("/production-orders")
def list_productions(unlinked: bool = False, db: Session = Depends(get_db), _: User = Depends(require("deal.read"))):
    stmt = select(ProductionOrder).options(joinedload(ProductionOrder.material)).order_by(ProductionOrder.id.desc()).limit(300)
    if unlinked:
        stmt = stmt.where(ProductionOrder.sales_order_id.is_(None), ProductionOrder.status != "cancelled")
    return [_po_out(p) for p in db.scalars(stmt)]


def _link(db: Session, me: User, p: ProductionOrder, oid: int | None) -> None:
    if p.sales_order_id == oid:
        return
    if p.sales_order_id:
        if _order(db, p.sales_order_id).status == "closed":
            raise HTTPException(400, "종결된 수주의 생산지시는 연결을 바꿀 수 없습니다.")
        log_change(db, me, "sales_order", p.sales_order_id, "production_unlink", None, {"production": p.order_no})
    if oid:
        o = _order(db, oid)
        _live(o)
        if o.status != "open":
            raise HTTPException(400, "진행 중인 수주에만 연결할 수 있습니다.")
        if p.material_id not in {l.material_id for l in o.lines}:
            raise HTTPException(400, "그 수주에 없는 제품의 생산지시입니다.")
        log_change(db, me, "sales_order", oid, "production", None, {"production": p.order_no})
    p.sales_order_id = oid


@router.post("/production-orders")
def add_production(data: ProductionIn, db: Session = Depends(get_db), me: User = Depends(require("mo.write"))):
    """생산지시 등록 (지시확정). 이 저장소에서 흐름을 시험하기 위한 최소 기능 — 합치면 M.MFG 생산지시 화면이 대신한다."""
    if cannot_create("production_orders"):
        raise HTTPException(400, "생산지시는 ERP(M.MFG)의 생산지시 화면에서 등록하세요. 등록한 지시를 여기에서 수주와 연결할 수 있습니다.")
    m = db.get(Material, data.material_id)
    if not m or m.material_type in NON_STOCK_TYPES:
        raise HTTPException(400, "제품을 확인하세요.")
    if data.planned_end and data.planned_end < data.planned_start:
        raise HTTPException(400, "완료 예정일은 시작 예정일 이후여야 합니다.")
    p = ProductionOrder(order_no=monthly_no(db, "MO", today_kst()), material_id=m.id, quantity=data.quantity, unit=m.unit,
                        planned_start=data.planned_start, planned_end=data.planned_end, spec_note=(data.spec_note or "").strip() or None,
                        note=(data.note or "").strip() or None, status="approved", created_by=me.id, approved_by=me.id, approved_at=now_utc())
    db.add(p)
    db.flush()
    log_change(db, me, "production_order", p.id, "create", None, {"order_no": p.order_no, "material": m.ref, "quantity": p.quantity})
    _link(db, me, p, data.sales_order_id)
    db.commit()
    return _po_out(p)


def _production(db: Session, pid: int) -> ProductionOrder:
    p = db.get(ProductionOrder, pid)
    if not p:
        raise HTTPException(404, "생산지시를 찾을 수 없습니다.")
    return p


@router.post("/production-orders/{pid}/link")
def link_production(pid: int, data: LinkIn, db: Session = Depends(get_db), me: User = Depends(require("mo.write"))):
    p = _production(db, pid)
    _link(db, me, p, data.sales_order_id)
    db.commit()
    return _po_out(p)


@router.post("/production-orders/{pid}/complete")
def complete_production(pid: int, db: Session = Depends(get_db), me: User = Depends(require("mo.write"))):
    """생산완료. 연결된 지시가 모두 완료되면 건은 자동으로 '공장 출하'."""
    p = _production(db, pid)
    if p.status != "approved":
        raise HTTPException(400, "지시확정 상태의 생산지시만 완료할 수 있습니다.")
    p.status, p.completed_at = "completed", now_utc()
    log_change(db, me, "production_order", p.id, "status", {"status": "approved"}, {"status": "completed"})
    if p.sales_order_id:
        log_change(db, me, "sales_order", p.sales_order_id, "produced", None, {"production": p.order_no})
    db.commit()
    return _po_out(p)


# ---------- 6. 선적 완료 ----------
class ShipIn(BaseModel):
    shipped_date: date


@router.post("/deals/{oid}/ship")
def mark_shipped(oid: int, data: ShipIn, db: Session = Depends(get_db), me: User = Depends(require("deal.ship"))):
    o = _order(db, oid)
    _live(o)
    if o.status != "open":
        raise HTTPException(400, "진행 중인 수주만 선적 완료할 수 있습니다.")
    if not o.pi_date:
        raise HTTPException(400, "PI 를 먼저 발행해야 합니다.")
    if o.shipped_date:
        raise HTTPException(400, "이미 선적 완료한 건입니다.")
    _not_future(data.shipped_date, "선적일")
    if data.shipped_date < o.pi_date:
        raise HTTPException(400, "선적일은 PI 발행일 이후여야 합니다.")
    o.shipped_date, o.shipped_by, o.shipped_at = data.shipped_date, me.id, now_utc()
    deals.recalc(o)
    log_change(db, me, "sales_order", o.id, "shipped", None, {"shipped_date": o.shipped_date})
    deals.sync_close(db, me, o)
    db.commit()
    return detail(db, o, me)


@router.post("/deals/{oid}/unship")
def cancel_shipped(oid: int, db: Session = Depends(get_db), me: User = Depends(require("deal.ship"))):
    o = _order(db, oid)
    _live(o)
    if not o.shipped_date:
        raise HTTPException(400, "선적 완료한 건이 아닙니다.")
    paid = [i.label for i in o.installments if i.basis == "shipped" and i.paid_date]
    if paid:
        raise HTTPException(400, f"선적일 기준 회차({', '.join(paid)})의 입금이 확인되어 있습니다. 먼저 입금 확인을 취소하세요.")
    log_change(db, me, "sales_order", o.id, "shipped_cancel", {"shipped_date": o.shipped_date}, {"shipped_date": None})
    o.shipped_date = o.shipped_by = o.shipped_at = None
    deals.recalc(o)
    deals.sync_close(db, me, o)
    db.commit()
    return detail(db, o, me)


# ---------- 7. 입금 확인 (회차마다) ----------
class PaidIn(BaseModel):
    paid_date: date


def _installment(db: Session, oid: int, iid: int) -> tuple[SalesOrder, SalesOrderInstallment]:
    o = _order(db, oid)
    _live(o)
    i = next((x for x in o.installments if x.id == iid), None)
    if not i:
        raise HTTPException(404, "입금 회차를 찾을 수 없습니다.")
    return o, i


@router.post("/deals/{oid}/installments/{iid}/paid")
def mark_paid(oid: int, iid: int, data: PaidIn, db: Session = Depends(get_db), me: User = Depends(require("deal.paid"))):
    o, i = _installment(db, oid, iid)
    if i.paid_date:
        raise HTTPException(400, "이미 입금 확인한 회차입니다.")
    if i.basis == "shipped" and not o.shipped_date:
        raise HTTPException(400, f"'{i.label}'은(는) 선적 완료 뒤에 확인할 수 있습니다.")
    _not_future(data.paid_date, "입금일")
    i.paid_date, i.paid_by, i.paid_at = data.paid_date, me.id, now_utc()
    log_change(db, me, "sales_order", o.id, "paid", None, {"label": i.label, "amount": i.amount, "currency": o.currency, "paid_date": i.paid_date})
    deals.sync_close(db, me, o)
    db.commit()
    return detail(db, o, me)


@router.post("/deals/{oid}/installments/{iid}/unpaid")
def cancel_paid(oid: int, iid: int, db: Session = Depends(get_db), me: User = Depends(require("deal.paid"))):
    o, i = _installment(db, oid, iid)
    if not i.paid_date:
        raise HTTPException(400, "입금 확인한 회차가 아닙니다.")
    log_change(db, me, "sales_order", o.id, "paid_cancel", {"paid_date": i.paid_date}, {"paid_date": None}, i.label)
    i.paid_date = i.paid_by = i.paid_at = None
    deals.sync_close(db, me, o)
    db.commit()
    return detail(db, o, me)


# ---------- 알림 ----------
def deal_alerts(db: Session, me: User) -> list[dict]:
    """영업은 내 건, 나머지 부서는 전체: 기한 지난 회차, 공장 출하 뒤 선적 대기."""
    stmt = (select(SalesOrder).options(selectinload(SalesOrder.installments), joinedload(SalesOrder.customer), joinedload(SalesOrder.payment_term))
            .where(SalesOrder.status == "open", SalesOrder.pi_date.is_not(None)))
    if me.role == "sales":
        stmt = stmt.where(SalesOrder.owner_id == me.id)
    orders = db.scalars(stmt).all()
    pos = deals.production_map(db, [o.id for o in orders]) if orders else {}
    out = []
    for o in orders:
        s = deals.summary(o, pos.get(o.id, []))
        for i in s["installments"]:
            if i["state"] == "late":
                out.append({"key": f"deal_pay:{i['id']}:{i['due_date']}", "title": f"{o.pi_no} {i['label']} 기한 경과 {i['overdue_days']}일",
                            "detail": f"수금 · {o.customer.name}", "link": f"/sales/deals/{o.id}", "at": i["due_date"], "level": "danger"})
        if s["ship_wait_days"]:
            out.append({"key": f"deal_ship:{o.id}", "title": f"{o.pi_no} 공장 출하 후 {s['ship_wait_days']}일째 선적 대기",
                        "detail": f"선적 · {o.customer.name}", "link": f"/sales/deals/{o.id}", "at": s["produced_date"], "level": "warn"})
    return out
