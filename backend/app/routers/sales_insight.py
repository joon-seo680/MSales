"""M.SALES: 휴면 거래처, 지난 판매 단가, 알림.

main 과 다른 점: main 은 M.MFG 판매 출고도 함께 보지만 이 저장소에는 출고 표가 없어 **수주만** 본다.
거래처 실적(/accounts/{id}/performance)·미수금 연체 알림·아침 요약 메일은 main 것을 그대로 쓴다 (MERGE_NOTES 2번).
- 휴면 거래처: 수주가 있었는데 마지막 수주가 N개월(SALES_DORMANT_MONTHS) 전보다 오래된 거래처.
- 알림: 할 일(오늘·지남), 마감일 지난 영업기회, 내게 온 고객 문의, 할인 승인 대기·결과, 입금 기한 경과·선적 대기(docs/12), 나를 부른 글.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..clock import add_months, kst_day_start, now_utc, today_kst
from ..database import get_db
from ..deps import PERMISSIONS, require
from ..models import (OPP_CLOSED, Customer, SalesAccount, SalesActivity, SalesCase, SalesOpportunity, SalesOrder, SalesOrderLine,
                      SalesPost, SalesPostMention, SalesQuote, User)

router = APIRouter(prefix="/sales", tags=["영업 알림"])


# ---------- 휴면 거래처 ----------
def dormant_cut(months: int | None = None) -> date:
    return add_months(today_kst(), -(months or config.SALES_DORMANT_MONTHS))


@router.get("/dormant")
def dormant(months: int | None = Query(None, ge=1, le=36), owner_id: int | None = None, limit: int = Query(200, le=1000),
            db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """마지막 거래가 N개월보다 오래된 거래처. 그동안의 수주가 큰 거래처부터 (원화 금액 → 건수). 통화는 환산하지 않는다."""
    cut = dormant_cut(months)
    last_order = dict(db.execute(select(SalesOrder.customer_id, func.max(SalesOrder.order_date))
                                 .where(SalesOrder.status != "cancelled").group_by(SalesOrder.customer_id)).all())
    cand = {cid: last for cid, last in last_order.items() if last < cut}
    if not cand:
        return {"months": months or config.SALES_DORMANT_MONTHS, "cut": cut, "rows": [], "count": 0}
    stmt = (select(Customer, SalesAccount).outerjoin(SalesAccount, SalesAccount.customer_id == Customer.id)
            .where(Customer.id.in_(list(cand)), Customer.is_active.is_(True)))
    if owner_id:
        stmt = stmt.where(SalesAccount.owner_id == owner_id)
    found = db.execute(stmt).all()
    ids = [c.id for c, _p in found]
    total: dict[int, dict[str, float]] = defaultdict(dict)
    count: dict[int, int] = defaultdict(int)
    for cid, cur, n, amt in db.execute(select(SalesOrder.customer_id, SalesOrder.currency, func.count(func.distinct(SalesOrder.id)),
                                              func.sum(SalesOrderLine.quantity * SalesOrderLine.unit_price))
                                       .join(SalesOrderLine, SalesOrderLine.order_id == SalesOrder.id)
                                       .where(SalesOrder.customer_id.in_(ids), SalesOrder.status != "cancelled")
                                       .group_by(SalesOrder.customer_id, SalesOrder.currency)):
        total[cid][cur] = float(amt or 0)
        count[cid] += n
    opps = dict(db.execute(select(SalesOpportunity.customer_id, func.count()).where(SalesOpportunity.customer_id.in_(ids),
                                                                                    SalesOpportunity.stage.not_in(OPP_CLOSED))
                           .group_by(SalesOpportunity.customer_id)).all()) if ids else {}
    owners = {p.owner_id for _c, p in found if p and p.owner_id}
    names = dict(db.execute(select(User.id, User.name).where(User.id.in_(owners))).all()) if owners else {}
    today = today_kst()
    rows = [{"id": c.id, "name": c.name, "is_foreign": c.is_foreign, "owner_id": p.owner_id if p else None,
             "owner_name": names.get(p.owner_id) if p else None, "last_date": cand[c.id],
             "idle_days": (today - cand[c.id]).days, "total": total.get(c.id, {}), "order_count": count[c.id],
             "open_opportunities": opps.get(c.id, 0)} for c, p in found]
    rows.sort(key=lambda r: (-r["total"].get("KRW", 0), -r["order_count"], r["name"]))
    return {"months": months or config.SALES_DORMANT_MONTHS, "cut": cut, "rows": rows[:limit], "count": len(rows)}


# ---------- 지난 판매 단가 ----------
@router.get("/last-prices")
def last_prices(customer_id: int, material_ids: str = Query(..., description="쉼표로 여러 개"),
                db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    try:
        ids = [int(x) for x in material_ids.split(",") if x.strip()][:100]
    except ValueError:
        raise HTTPException(400, "품목 번호를 확인하세요.")
    out = {}
    for mid in dict.fromkeys(ids):
        o = db.execute(select(SalesOrder.id, SalesOrder.order_no, SalesOrder.order_date, SalesOrder.currency, SalesOrderLine.unit_price,
                              SalesOrderLine.quantity)
                       .join(SalesOrderLine, SalesOrderLine.order_id == SalesOrder.id)
                       .where(SalesOrder.customer_id == customer_id, SalesOrder.status != "cancelled", SalesOrderLine.material_id == mid)
                       .order_by(SalesOrder.order_date.desc(), SalesOrder.id.desc()).limit(1)).first()
        last = {"id": o[0], "no": o[1], "date": o[2], "currency": o[3], "unit_price": float(o[4]), "quantity": float(o[5])} if o else None
        out[str(mid)] = {"order": last, "ship": None, "latest": last}  # ship: main 은 판매 출고 단가도 줌
    return out


# ---------- 알림 ----------
def notifications_for(db: Session, me: User) -> list[dict]:
    """알림 목록 (최근 것 먼저). at = 그 일이 생긴(또는 기한인) 시각 — 화면은 마지막으로 본 시각 이후 것을 '새 알림'으로 셈."""
    today = today_kst()
    out = []

    def add(kind, key, title, detail, link, at, level="info"):
        at = at if isinstance(at, datetime) else kst_day_start(at)
        out.append({"kind": kind, "key": key, "title": title, "detail": detail, "link": link, "at": at, "level": level})

    for a in db.scalars(select(SalesActivity).where(SalesActivity.owner_id == me.id, SalesActivity.kind == "task",
                                                    SalesActivity.is_done.is_(False), SalesActivity.activity_date <= today)
                        .order_by(SalesActivity.activity_date).limit(50)):
        late = a.activity_date < today
        link = (f"/sales/cases/{a.case_id}" if a.case_id else f"/sales/opportunities/{a.opportunity_id}" if a.opportunity_id
                else f"/sales/contacts/{a.contact_id}" if a.contact_id else f"/sales/accounts/{a.customer_id}" if a.customer_id
                else f"/sales/leads/{a.lead_id}")
        add("task", f"task:{a.id}", a.subject, f"할 일 · {'기한 지남 ' + str(a.activity_date) if late else '오늘까지'}", link,
            a.activity_date, "danger" if late else "warn")
    for o in db.scalars(select(SalesOpportunity).where(SalesOpportunity.owner_id == me.id, SalesOpportunity.stage.not_in(OPP_CLOSED),
                                                       SalesOpportunity.close_date < today).order_by(SalesOpportunity.close_date).limit(30)):
        add("opportunity", f"opp:{o.id}", o.name, f"영업기회 · 마감 예정일 {o.close_date} 지남 (날짜를 바꾸거나 종료하세요)",
            f"/sales/opportunities/{o.id}", o.close_date, "danger")
    for k in db.scalars(select(SalesCase).where(SalesCase.owner_id == me.id, SalesCase.status != "closed",
                                                (SalesCase.status == "new") | (SalesCase.due_date < today))
                        .order_by(SalesCase.created_at.desc()).limit(30)):
        late = k.due_date is not None and k.due_date < today
        add("case", f"case:{k.id}", f"{k.case_no} {k.subject}",
            f"고객 문의 · {k.customer.name if k.customer else ''} · {'처리 기한 지남' if late else '새로 접수'}",
            f"/sales/cases/{k.id}", k.created_at if not late else k.due_date, "danger" if late or k.priority == "high" else "info")
    if me.role in PERMISSIONS["sales.manage"]:
        for q in db.scalars(select(SalesQuote).where(SalesQuote.approval_status == "pending").order_by(SalesQuote.approval_requested_at)):
            add("approval", f"approval:{q.id}", f"{q.quote_no} 할인 승인 요청",
                f"견적 · {q.customer.name if q.customer else ''}{' · ' + q.approval_note if q.approval_note else ''}",
                f"/sales/quotes/{q.id}", q.approval_requested_at or q.created_at, "warn")
    since = now_utc() - timedelta(days=7)
    for q in db.scalars(select(SalesQuote).where(SalesQuote.approval_requested_by == me.id, SalesQuote.approval_status.in_(("approved", "rejected")),
                                                 SalesQuote.approved_at >= since)):
        ok = q.approval_status == "approved"
        add("approval_result", f"result:{q.id}:{q.approved_at:%Y%m%d%H%M%S}", f"{q.quote_no} 할인 {'승인됨' if ok else '반려됨'}",
            f"견적 · {q.approval_comment or ''}".rstrip(" ·"), f"/sales/quotes/{q.id}", q.approved_at, "ok" if ok else "danger")
    from .sales_deals import deal_alerts
    for r in deal_alerts(db, me):
        add("deal", r["key"], r["title"], r["detail"], r["link"], r["at"], r["level"])
    for pid, body, at, who in db.execute(select(SalesPost.id, SalesPost.body, SalesPost.created_at, User.name)
                                         .join(SalesPostMention, SalesPostMention.post_id == SalesPost.id).join(User, User.id == SalesPost.created_by)
                                         .where(SalesPostMention.user_id == me.id, SalesPost.created_at >= since).distinct()):
        add("mention", f"mention:{pid}", f"{who} 님의 글에서 나를 불렀습니다", body[:80], f"/sales/chatter?post={pid}", at)
    out.sort(key=lambda x: x["at"], reverse=True)
    return out


@router.get("/notifications")
def notifications(db: Session = Depends(get_db), me: User = Depends(require("deal.read"))):
    return {"items": notifications_for(db, me)}
