"""영업·경영지원 흐름(docs/12)의 계산: 단계, 입금 회차 금액·기한, 자동 종결.

수주 1건 = PI 1건 = '건'. 단계는 저장하지 않고 사실(PI 발행일·연결 생산지시·선적일·입금일)에서 계산한다.
종결만 저장한다 (status='closed', closed_at).
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import log_change
from .clock import now_utc, to_kst, today_kst
from .models import DEAL_STAGES, ProductionOrder, SalesOrder, SalesOrderInstallment, SalesPaymentTerm, User


def unit(cur: str) -> Decimal:
    """금액 단위: 원·엔은 1, 나머지는 0.01."""
    return Decimal("1") if cur in ("KRW", "JPY") else Decimal("0.01")


def order_total(o: SalesOrder) -> Decimal:
    """수주 합계 (부가세 포함). 줄마다 반올림한 금액의 합 + 부가세."""
    u = unit(o.currency)
    sub = sum(((Decimal(l.quantity) * Decimal(l.unit_price)).quantize(u, ROUND_HALF_UP) for l in o.lines), Decimal(0))
    return sub + (sub * Decimal(o.tax_rate or 0) / 100).quantize(u, ROUND_HALF_UP)


def split_amount(total: Decimal, pcts: list[Decimal], cur: str) -> list[Decimal]:
    """합계를 비율대로 나눔. 끝전은 마지막 회차에 — 회차 합계는 늘 합계와 같다."""
    u = unit(cur)
    out = [(total * Decimal(p) / 100).quantize(u, ROUND_HALF_UP) for p in pcts[:-1]]
    return out + [total - sum(out, Decimal(0))]


def due_of(i: SalesOrderInstallment, o: SalesOrder) -> date | None:
    base = o.pi_date if i.basis == "pi" else o.shipped_date
    return base + timedelta(days=i.days or 0) if base else None


def set_term(db: Session, o: SalesOrder, term: SalesPaymentTerm) -> None:
    """결제조건을 골라 회차를 만든다 (틀을 복사). 입금이 확인된 회차가 있으면 바꿀 수 없다."""
    if any(i.paid_date for i in o.installments):
        raise HTTPException(400, "입금이 확인된 회차가 있어 결제조건을 바꿀 수 없습니다. 먼저 입금 확인을 취소하세요.")
    if not term.is_active and term.id != o.payment_term_id:
        raise HTTPException(400, "사용중지된 결제조건입니다.")
    o.payment_term_id = term.id
    o.installments = [SalesOrderInstallment(seq=l.seq, label=l.label, pct=l.pct, basis=l.basis, days=l.days, amount=Decimal(0))
                      for l in term.lines]
    recalc(o)


def recalc(o: SalesOrder) -> None:
    """회차 금액·기한 다시 계산 (수주 품목·PI 발행일·선적일이 바뀐 뒤). 입금된 회차의 금액은 바꾸지 않는다."""
    if not o.installments:
        return
    want = split_amount(order_total(o), [i.pct for i in o.installments], o.currency)
    for i, amt in zip(o.installments, want):
        if i.paid_date and Decimal(i.amount) != amt:
            raise HTTPException(400, f"'{i.label}' 입금이 확인되어 수주 금액을 바꿀 수 없습니다. 먼저 입금 확인을 취소하세요.")
        i.amount = amt
        i.due_date = due_of(i, o)


def settled(o: SalesOrder) -> bool:
    return bool(o.shipped_date and o.installments and all(i.paid_date for i in o.installments))


def sync_close(db: Session, me: User, o: SalesOrder) -> None:
    """선적과 입금이 모두 끝나면 종결, 둘 중 하나를 되돌리면 다시 진행. 사유를 적고 사람이 완료한 수주는 건드리지 않는다."""
    if o.status == "open" and settled(o):
        o.status, o.closed_at = "closed", now_utc()
        log_change(db, me, "sales_order", o.id, "status", {"status": "open"}, {"status": "closed"}, "선적·입금 완료로 자동 종결")
    elif o.status == "closed" and not o.close_reason and not settled(o):
        o.status, o.closed_at = "open", None
        log_change(db, me, "sales_order", o.id, "status", {"status": "closed"}, {"status": "open"}, "선적·입금 확인 취소로 다시 진행")


# ---------- 단계 ----------
def production_map(db: Session, order_ids: list[int] | None = None) -> dict[int, list[ProductionOrder]]:
    """수주별 연결 생산지시 (취소한 지시는 뺌)."""
    stmt = select(ProductionOrder).where(ProductionOrder.sales_order_id.is_not(None), ProductionOrder.status != "cancelled")
    if order_ids is not None:
        stmt = stmt.where(ProductionOrder.sales_order_id.in_(order_ids))
    out: dict[int, list[ProductionOrder]] = defaultdict(list)
    for p in db.scalars(stmt.order_by(ProductionOrder.id)):
        out[p.sales_order_id].append(p)
    return out


def _kst(v) -> date | None:
    return to_kst(v).date() if v else None


def summary(o: SalesOrder, pos: list[ProductionOrder], today: date | None = None) -> dict:
    """건의 단계·입금 배지·다음 기한."""
    today = today or today_kst()
    ordered = bool(pos) and all(p.status in ("approved", "completed") and (p.spec_note or "").strip() and p.planned_end for p in pos)
    produced = bool(pos) and all(p.status == "completed" for p in pos)
    ordered_date = max((_kst(p.approved_at) for p in pos if p.approved_at), default=None) if ordered or produced else None
    produced_date = max((_kst(p.completed_at) for p in pos if p.completed_at), default=None) if produced else None
    if o.status == "cancelled":
        stage = "cancelled"
    elif o.status == "closed":
        stage = "done"
    elif o.shipped_date:
        stage = "shipped"
    elif not o.pi_date:
        stage = "new"
    elif produced:
        stage = "produced"
    elif ordered:
        stage = "ordered"
    else:
        stage = "pi"

    parts = []
    unpaid = [i for i in o.installments if not i.paid_date]
    live = o.status == "open"
    for i in o.installments:
        days = (today - i.due_date).days if live and i.due_date and not i.paid_date else None
        state = "paid" if i.paid_date else "late" if days is not None and days > 0 else "due" if i.due_date else "waiting"
        parts.append({"id": i.id, "seq": i.seq, "label": i.label, "pct": float(i.pct), "basis": i.basis, "days": i.days,
                      "amount": float(i.amount), "due_date": i.due_date, "paid_date": i.paid_date, "state": state,
                      "overdue_days": days if state == "late" else None,
                      "text": f"{i.label} " + {"paid": "입금", "late": f"기한 경과 {days}일", "due": "대기", "waiting": "미도래"}[state]})
    nxt = min((i for i in unpaid if i.due_date), key=lambda i: i.due_date, default=None) if live else None
    next_due = None
    if nxt:
        d = (nxt.due_date - today).days
        next_due = {"label": nxt.label, "due_date": nxt.due_date, "days": d, "overdue": d < 0,
                    "text": "오늘" if d == 0 else f"D-{d}" if d > 0 else f"기한 경과 {-d}일"}
    return {
        "stage": stage, "stage_label": DEAL_STAGES[stage],
        "pi_no": o.pi_no, "pi_date": o.pi_date,
        "payment_term_id": o.payment_term_id, "payment_term": o.payment_term.name if o.payment_term else None,
        "has_production": bool(pos), "ordered_date": ordered_date, "produced_date": produced_date,
        "planned_end": max((p.planned_end for p in pos if p.planned_end), default=None),
        "shipped_date": o.shipped_date, "closed_at": o.closed_at,
        "ship_wait_days": (today - produced_date).days if live and produced_date and not o.shipped_date else None,
        "installments": parts, "paid_all": bool(o.installments) and not unpaid,
        "overdue": bool(next_due and next_due["overdue"]), "next_due": next_due,
    }
