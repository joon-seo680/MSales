"""M.SALES: 담당자 일괄 변경, 주간 영업 보고.

- 담당자 일괄 변경(관리자): 퇴사·담당 이동 때 한 사람의 거래처·연락처·영업기회·리드·고객 문의·할 일·견적·수주 담당을 한 번에 다른 사람으로.
  기본은 진행 중인 것만(종료된 영업기회·전환된 리드·종료 문의·끝난 할 일·완료 수주는 그대로), 원하면 종료된 것까지.
- 주간 영업 보고: 한 주(월~일) 동안 담당자별 활동 건수, 새 영업기회, 단계 변경, 수주·실주, 견적·수주, 고객 문의, 다음 주 할 일.
"""
import json
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from openpyxl import Workbook
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import excel
from ..audit import log_change
from ..clock import kst_day_start, now_utc, to_kst, today_kst
from ..database import get_db
from ..deps import PERMISSIONS, SALES_OWNER_ROLES, require
from ..models import (ACTIVITY_KINDS, OPP_CLOSED, OPP_STAGES, ChangeLog, SalesAccount, SalesActivity, SalesCase, SalesContact,
                      SalesLead, SalesOpportunity, SalesOrder, SalesQuote, User)

router = APIRouter(prefix="/sales", tags=["영업 팀 관리"])


# ---------- 담당자 일괄 변경 ----------
# 종류: (이름, 모델, 변경이력 이름, 진행 중 조건, id 칸)
def _kinds():
    return {
        "accounts": ("계정", SalesAccount, "sales_account", None, SalesAccount.customer_id),
        "contacts": ("연락처", SalesContact, "sales_contact", SalesContact.is_active.is_(True), SalesContact.id),
        "opportunities": ("기회", SalesOpportunity, "sales_opportunity", SalesOpportunity.stage.not_in(OPP_CLOSED), SalesOpportunity.id),
        "leads": ("리드", SalesLead, "sales_lead", SalesLead.status.in_(("new", "working", "qualified")), SalesLead.id),
        "cases": ("VOC", SalesCase, "sales_case", SalesCase.status != "closed", SalesCase.id),
        "tasks": ("할 일", SalesActivity, "sales_activity", SalesActivity.is_done.is_(False), SalesActivity.id),
        "quotes": ("견적", SalesQuote, "sales_quote", SalesQuote.status.in_(("draft", "sent")), SalesQuote.id),
        "orders": ("수주", SalesOrder, "sales_order", SalesOrder.status == "open", SalesOrder.id),
    }


def _stmt(kind: str, owner_id: int, include_closed: bool):
    label, model, _e, open_cond, _id = _kinds()[kind]
    stmt = select(model).where(model.owner_id == owner_id)
    if kind == "tasks":
        stmt = stmt.where(SalesActivity.kind == "task")
    if open_cond is not None and not include_closed:
        stmt = stmt.where(open_cond)
    return stmt


@router.get("/owner-transfer/owners")
def transfer_owners(db: Session = Depends(get_db), _: User = Depends(require("sales.manage"))):
    """옮길 수 있는 사람(담당 중인 것이 있는 사람, 사용중지 포함)과 받을 수 있는 사람(사용 중인 M.SALES 사용자)."""
    have = set()
    for kind in _kinds():
        model = _kinds()[kind][1]
        have |= {i for (i,) in db.execute(select(model.owner_id).where(model.owner_id.is_not(None)).distinct())}
    users = db.scalars(select(User).where((User.id.in_(have)) | (User.role.in_(SALES_OWNER_ROLES))).order_by(User.name)).all()
    return [{"id": u.id, "name": u.name, "username": u.username, "is_active": u.is_active, "has_items": u.id in have,
             "can_receive": u.is_active and u.role in SALES_OWNER_ROLES} for u in users]


@router.get("/owner-transfer/preview")
def transfer_preview(from_owner_id: int, db: Session = Depends(get_db), _: User = Depends(require("sales.manage"))):
    out = {}
    for kind, (label, model, *_r) in _kinds().items():
        n_open = db.scalar(select(func.count()).select_from(_stmt(kind, from_owner_id, False).subquery())) or 0
        n_all = db.scalar(select(func.count()).select_from(_stmt(kind, from_owner_id, True).subquery())) or 0
        out[kind] = {"label": label, "open": n_open, "all": n_all}
    return out


class TransferIn(BaseModel):
    from_owner_id: int
    to_owner_id: int
    kinds: list[str]
    include_closed: bool = False


@router.post("/owner-transfer")
def transfer(data: TransferIn, db: Session = Depends(get_db), me: User = Depends(require("sales.manage"))):
    if data.from_owner_id == data.to_owner_id:
        raise HTTPException(400, "같은 사람에게는 옮길 수 없습니다.")
    src, dst = db.get(User, data.from_owner_id), db.get(User, data.to_owner_id)
    if not src:
        raise HTTPException(400, "옮길 사람을 확인하세요.")
    if not dst or not dst.is_active or dst.role not in SALES_OWNER_ROLES:
        raise HTTPException(400, "받을 사람은 사용 중인 M.SALES 사용자(영업·관리자)여야 합니다.")
    bad = [k for k in data.kinds if k not in _kinds()]
    if bad or not data.kinds:
        raise HTTPException(400, "옮길 종류를 고르세요.")
    reason = f"담당자 일괄 변경 {src.name} → {dst.name}"
    moved = {}
    for kind in data.kinds:
        label, _m, entity, _c, _id = _kinds()[kind]
        rows = db.scalars(_stmt(kind, src.id, data.include_closed)).all()
        for r in rows:
            rid = r.customer_id if kind == "accounts" else r.id
            r.owner_id = dst.id
            if kind == "leads":
                r.is_unread = dst.id != me.id  # 새 담당자가 열어 볼 때까지 '읽지 않음'
            if hasattr(r, "updated_at"):
                r.updated_at = now_utc()
            log_change(db, me, entity, rid, "owner", {"owner_id": src.id}, {"owner_id": dst.id}, reason)
        moved[kind] = len(rows)
    db.commit()
    return {"moved": moved, "total": sum(moved.values())}


# ---------- 주간 영업 보고 ----------
def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def weekly(db: Session, week_start: date | None, owner_id: int | None) -> dict:
    a = _monday(week_start or today_kst())
    b = a + timedelta(days=6)
    t0, t1 = kst_day_start(a), kst_day_start(b + timedelta(days=1))
    users = db.scalars(select(User).where(User.role.in_(SALES_OWNER_ROLES), User.is_active.is_(True))).all()
    names = {u.id: u.name for u in users}

    def own(stmt, col):
        return stmt.where(col == owner_id) if owner_id else stmt

    acts = db.execute(own(select(SalesActivity.owner_id, SalesActivity.kind, func.count())
                          .where(SalesActivity.activity_date >= a, SalesActivity.activity_date <= b,
                                 (SalesActivity.kind != "task") | SalesActivity.is_done.is_(True))
                          .group_by(SalesActivity.owner_id, SalesActivity.kind), SalesActivity.owner_id)).all()
    O = SalesOpportunity

    def opp_row(o, **kw):
        return {"id": o.id, "name": o.name, "customer_name": o.customer.name, "stage": o.stage, "stage_label": OPP_STAGES[o.stage][0],
                "amount": float(o.amount or 0), "currency": o.currency, "close_date": o.close_date, "owner_id": o.owner_id, **kw}

    new_opps = [opp_row(o) for o in db.scalars(own(select(O).where(O.created_at >= t0, O.created_at < t1).order_by(O.created_at), O.owner_id))]
    closed = [opp_row(o, lost_reason=o.lost_reason) for o in
              db.scalars(own(select(O).where(O.stage.in_(OPP_CLOSED), O.closed_at >= t0, O.closed_at < t1).order_by(O.closed_at), O.owner_id))]
    # 단계 변경 (변경이력에서): 진행 단계끼리 바뀐 것 (수주·실주는 위 목록)
    changes = []
    logs = db.scalars(select(ChangeLog).where(ChangeLog.entity == "sales_opportunity", ChangeLog.action.in_(("stage", "update")),
                                              ChangeLog.created_at >= t0, ChangeLog.created_at < t1).order_by(ChangeLog.created_at)).all()
    opp_ids = {l.entity_id for l in logs}
    opps = {o.id: o for o in db.scalars(select(O).where(O.id.in_(opp_ids)))} if opp_ids else {}
    for l in logs:
        try:
            s0, s1 = json.loads(l.before or "{}").get("stage"), json.loads(l.after or "{}").get("stage")
        except ValueError:
            continue
        o = opps.get(l.entity_id)
        if not o or not s0 or not s1 or s0 == s1 or s1 in OPP_CLOSED or (owner_id and o.owner_id != owner_id):
            continue
        changes.append(opp_row(o, from_stage=OPP_STAGES.get(s0, (s0,))[0], to_stage=OPP_STAGES.get(s1, (s1,))[0], changed_at=l.created_at))
    Q = SalesQuote
    quotes = [{"id": q.id, "quote_no": q.quote_no, "customer_name": q.customer.name, "status": q.status, "owner_id": q.owner_id,
               "currency": q.currency, "amount": float(sum((l.quantity * l.unit_price * (100 - (l.discount_pct or 0)) / 100 for l in q.lines), Decimal(0)))}
              for q in db.scalars(own(select(Q).where(Q.quote_date >= a, Q.quote_date <= b).order_by(Q.quote_date, Q.id), Q.owner_id))]
    R = SalesOrder
    orders = [{"id": o.id, "order_no": o.order_no, "customer_name": o.customer.name, "owner_id": o.owner_id, "currency": o.currency,
               "amount": float(sum((l.quantity * l.unit_price for l in o.lines), Decimal(0)))}
              for o in db.scalars(own(select(R).where(R.order_date >= a, R.order_date <= b, R.status != "cancelled")
                                      .order_by(R.order_date, R.id), R.owner_id))]
    K = SalesCase
    cases_new = db.execute(own(select(K.owner_id, func.count()).where(K.created_at >= t0, K.created_at < t1).group_by(K.owner_id), K.owner_id)).all()
    cases_closed = db.execute(own(select(K.owner_id, func.count()).where(K.closed_at >= t0, K.closed_at < t1).group_by(K.owner_id), K.owner_id)).all()
    na, nb = b + timedelta(days=1), b + timedelta(days=7)
    tasks = [{"id": t.id, "subject": t.subject, "date": t.activity_date, "owner_id": t.owner_id, "overdue": t.activity_date < na,
              "customer_id": t.customer_id, "opportunity_id": t.opportunity_id, "case_id": t.case_id, "lead_id": t.lead_id}
             for t in db.scalars(own(select(SalesActivity).where(SalesActivity.kind == "task", SalesActivity.is_done.is_(False),
                                                                 SalesActivity.activity_date <= nb).order_by(SalesActivity.activity_date), SalesActivity.owner_id))]
    # 담당자별 요약
    per = defaultdict(lambda: {"activities": {k: 0 for k in ACTIVITY_KINDS}, "activity_total": 0, "new_opps": 0, "stage_changes": 0,
                               "won": 0, "lost": 0, "won_amount": {}, "quotes": 0, "orders": 0, "order_amount": {},
                               "cases_new": 0, "cases_closed": 0, "next_tasks": 0, "overdue_tasks": 0})
    for oid, kind, n in acts:
        per[oid]["activities"][kind] = n
        per[oid]["activity_total"] += n
    for x in new_opps:
        per[x["owner_id"]]["new_opps"] += 1
    for x in changes:
        per[x["owner_id"]]["stage_changes"] += 1
    for x in closed:
        p = per[x["owner_id"]]
        if x["stage"] == "won":
            p["won"] += 1
            p["won_amount"][x["currency"]] = p["won_amount"].get(x["currency"], 0) + x["amount"]
        else:
            p["lost"] += 1
    for x in quotes:
        per[x["owner_id"]]["quotes"] += 1
    for x in orders:
        p = per[x["owner_id"]]
        p["orders"] += 1
        p["order_amount"][x["currency"]] = p["order_amount"].get(x["currency"], 0) + x["amount"]
    for oid, n in cases_new:
        per[oid]["cases_new"] = n
    for oid, n in cases_closed:
        per[oid]["cases_closed"] = n
    for t in tasks:
        per[t["owner_id"]]["overdue_tasks" if t["overdue"] else "next_tasks"] += 1
    ids = [owner_id] if owner_id else sorted(set(names) | {k for k in per if k}, key=lambda i: names.get(i, ""))
    if not owner_id and None in per:
        ids.append(None)
    more = {i for i in ids if i and i not in names}
    if more:
        names |= dict(db.execute(select(User.id, User.name).where(User.id.in_(more))).all())
    owners = [{"owner_id": i, "owner_name": names.get(i, "(담당 없음)") if i else "(담당 없음)", **per[i]} for i in ids]
    for lst in (new_opps, closed, changes, quotes, orders, tasks):
        for x in lst:
            x["owner_name"] = names.get(x["owner_id"]) if x["owner_id"] else None
    return {"week_start": a, "week_end": b, "next_week_end": nb, "kinds": ACTIVITY_KINDS, "owners": owners, "new_opportunities": new_opps,
            "closed": closed, "stage_changes": changes, "quotes": quotes, "orders": orders, "tasks": tasks}


@router.get("/reports-weekly")
def weekly_report(week_start: date | None = None, owner_id: int | None = None,
                  db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    return weekly(db, week_start, owner_id)


@router.get("/reports-weekly/excel")
def weekly_excel(week_start: date | None = None, owner_id: int | None = None,
                 db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    r = weekly(db, week_start, owner_id)
    wb = Workbook()
    info = [f"{r['week_start']} (월) ~ {r['week_end']} (일)", excel.stamp()]
    kinds = r["kinds"]
    money = lambda m: ", ".join(f"{v:,.0f} {c}" if c in ("KRW", "JPY") else f"{v:,.2f} {c}" for c, v in m.items())  # noqa: E731
    excel.sheet(wb, "요약", "주간 영업 보고", info,
                [("담당", "text", 12), ("활동", "qty", 7)] + [(v, "qty", 7) for v in kinds.values()]
                + [("새 기회", "qty", 10), ("단계 변경", "qty", 9), ("수주", "qty", 7), ("실주", "qty", 7), ("수주 금액", "text", 22),
                   ("견적", "qty", 7), ("수주(주문)", "qty", 9), ("주문 금액", "text", 22), ("VOC 접수", "qty", 9), ("VOC 종료", "qty", 9),
                   ("다음 주 할 일", "qty", 11), ("지난 할 일", "qty", 10)],
                [[o["owner_name"], o["activity_total"]] + [o["activities"].get(k, 0) for k in kinds]
                 + [o["new_opps"], o["stage_changes"], o["won"], o["lost"], money(o["won_amount"]), o["quotes"], o["orders"],
                    money(o["order_amount"]), o["cases_new"], o["cases_closed"], o["next_tasks"], o["overdue_tasks"]] for o in r["owners"]])
    opp_cols = [("담당", "text", 10), ("기회", "text", 30), ("계정", "text", 20), ("단계", "text", 8), ("통화", "text", 6),
                ("금액", "won", 16), ("마감일", "date", 12)]
    excel.sheet(wb, "새 기회", "이번 주 새 기회", info[:1], opp_cols,
                [[x["owner_name"], x["name"], x["customer_name"], x["stage_label"], x["currency"], x["amount"], x["close_date"]] for x in r["new_opportunities"]])
    excel.sheet(wb, "수주·실주", "이번 주 수주·실주", info[:1], opp_cols + [("실주 사유", "text", 30)],
                [[x["owner_name"], x["name"], x["customer_name"], x["stage_label"], x["currency"], x["amount"], x["close_date"], x.get("lost_reason")]
                 for x in r["closed"]])
    excel.sheet(wb, "단계 변경", "이번 주 단계 변경", info[:1],
                [("담당", "text", 10), ("기회", "text", 30), ("계정", "text", 20), ("이전", "text", 8), ("바뀐 단계", "text", 10),
                 ("통화", "text", 6), ("금액", "won", 16), ("바꾼 날", "date", 12)],
                [[x["owner_name"], x["name"], x["customer_name"], x["from_stage"], x["to_stage"], x["currency"], x["amount"], to_kst(x["changed_at"]).date()]
                 for x in r["stage_changes"]])
    excel.sheet(wb, "할 일", "다음 주까지 할 일 (지난 것 포함)", info[:1], [("담당", "text", 10), ("날짜", "date", 12), ("할 일", "text", 40), ("지남", "text", 6)],
                [[x["owner_name"], x["date"], x["subject"], "지남" if x["overdue"] else ""] for x in r["tasks"]])
    return excel.response(wb, f"주간영업보고_{r['week_start']}.xlsx")
