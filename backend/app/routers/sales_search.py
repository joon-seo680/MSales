"""M.SALES 추가: 전역 검색과 홈 대시보드 숫자.

SNU 앱은 OpenSearch 를 썼지만 main 에는 없으므로 DB 의 부분 일치(ILIKE)로 찾는다. 만 건 규모라 충분하다 (MERGE_NOTES 2번).
"""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select, true
from sqlalchemy.orm import Session

from ..clock import kst_day_start, today_kst
from ..database import get_db
from ..deps import require
from ..models import (ACTIVITY_KINDS, CASE_STATUS, LEAD_STATUS, NON_STOCK_TYPES, OPP_CLOSED, OPP_STAGES, ORDER_STATUS, PROJECT_STATUS, QUOTE_STATUS,
                      Customer, Material, SalesActivity, SalesCase, SalesContact, SalesLead, SalesOpportunity, SalesOrder, SalesProject,
                      SalesQuote, User)

router = APIRouter(prefix="/sales", tags=["영업 검색·대시보드"])


def _like(q: str) -> str:
    """% 와 _ 는 글자 그대로 찾는다."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@router.get("/search")
def search(q: str, per: int = 5, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    q = q.strip()
    if len(q) < 2:
        raise HTTPException(400, "두 글자 이상 입력하세요.")
    like, per = _like(q), min(max(per, 1), 20)
    C = Customer

    def m(*cols):
        return or_(*(c.ilike(like, escape="\\") for c in cols))

    L, X, O, Q, S, K, A, P = SalesLead, SalesContact, SalesOpportunity, SalesQuote, SalesOrder, SalesCase, SalesActivity, SalesProject
    mat = Material
    specs = [  # (종류, 라벨, 목록 주소, 표·연결, 조건, 정렬, 줄 만들기)
        ("account", "거래처", "/sales/accounts", select(C), m(C.name, C.legal_name, C.biz_no), C.name,
         lambda r: (r.name, " · ".join(x for x in ("해외" if r.is_foreign else "국내", r.phone) if x), f"/sales/accounts/{r.id}")),
        ("lead", "리드", "/sales/leads", select(L), m(L.name, L.company, L.email, L.phone), L.id.desc(),
         lambda r: (f"{r.company} {r.name}", LEAD_STATUS.get(r.status, r.status), f"/sales/leads/{r.id}")),
        ("contact", "연락처", "/sales/contacts", select(X).join(C, C.id == X.customer_id), m(X.name, X.email, X.phone, X.mobile, C.name), X.name,
         lambda r: (r.name, r.customer.name, f"/sales/contacts/{r.id}")),
        ("opportunity", "영업기회", "/sales/opportunities", select(O).join(C, C.id == O.customer_id), m(O.name, C.name), O.close_date.desc(),
         lambda r: (r.name, f"{r.customer.name} · {OPP_STAGES.get(r.stage, (r.stage,))[0]}", f"/sales/opportunities/{r.id}")),
        ("quote", "견적", "/sales/quotes", select(Q).join(C, C.id == Q.customer_id), m(Q.quote_no, Q.title, C.name), Q.quote_date.desc(),
         lambda r: (f"{r.quote_no} {r.title or ''}".strip(), f"{r.customer.name} · {QUOTE_STATUS.get(r.status, r.status)}", f"/sales/quotes/{r.id}")),
        ("order", "수주", "/sales/orders", select(S).join(C, C.id == S.customer_id), m(S.order_no, S.pi_no, S.customer_po_no, C.name), S.order_date.desc(),
         lambda r: (r.order_no + (f" ({r.pi_no})" if r.pi_no else ""), f"{r.customer.name} · {ORDER_STATUS.get(r.status, r.status)}", f"/sales/orders/{r.id}")),
        ("product", "제품", "/sales/products", select(mat).where(mat.material_type.not_in(NON_STOCK_TYPES)), m(mat.code, mat.name, mat.spec), mat.name,
         lambda r: (f"{r.code or ''} {r.name}".strip(), r.spec or "", f"/sales/products/{r.id}")),
        ("case", "고객 문의", "/sales/cases", select(K).join(C, C.id == K.customer_id), m(K.case_no, K.subject, C.name), K.id.desc(),
         lambda r: (f"{r.case_no} {r.subject}", f"{r.customer.name} · {CASE_STATUS.get(r.status, r.status)}", f"/sales/cases/{r.id}")),
        ("project", "프로젝트", "/sales/projects", select(P), m(P.name), P.id.desc(),
         lambda r: (r.name, PROJECT_STATUS.get(r.status, r.status), f"/sales/projects/{r.id}")),
        ("activity", "활동", "/sales/activities", select(A), m(A.subject, A.body), A.activity_date.desc(),
         lambda r: (r.subject, f"{ACTIVITY_KINDS.get(r.kind, r.kind)} · {r.activity_date}", _act_link(r))),
    ]
    groups = []
    for key, label, to, base, cond, order, row in specs:
        stmt = base.where(cond)
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        if total:
            rows = [dict(zip(("title", "sub", "link"), row(r))) for r in db.scalars(stmt.order_by(order).limit(per))]
            groups.append({"key": key, "label": label, "total": total, "list": to, "rows": rows})
    return {"q": q, "total": sum(g["total"] for g in groups), "groups": groups}


def _act_link(a: SalesActivity) -> str:
    for v, path in ((a.case_id, "cases"), (a.opportunity_id, "opportunities"), (a.contact_id, "contacts"), (a.customer_id, "accounts"), (a.lead_id, "leads")):
        if v:
            return f"/sales/{path}/{v}"
    return "/sales/activities"


@router.get("/dashboard")
def dashboard(date_from: date | None = None, date_to: date | None = None, owner_id: int | None = None,
              db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """기간별 숫자: 새 리드·전환, 수주 영업기회, 견적, 수주, 담당자 순위, 문의·프로젝트 현황. 금액은 통화별로 따로."""
    today = today_kst()
    a, b = date_from or today.replace(day=1), date_to or today
    if b < a:
        raise HTTPException(400, "기간을 확인하세요.")

    t0, t1 = kst_day_start(a), kst_day_start(b + timedelta(days=1))
    L, O, Q, S, K, P = SalesLead, SalesOpportunity, SalesQuote, SalesOrder, SalesCase, SalesProject

    def own(col):
        return col == owner_id if owner_id else true()

    def count(model, *cond):
        return db.scalar(select(func.count()).select_from(model).where(*cond)) or 0

    won = (O.stage == "won", O.close_date >= a, O.close_date <= b)
    won_rows = db.execute(select(O.currency, func.count(), func.sum(O.amount)).where(*won, own(O.owner_id)).group_by(O.currency)).all()
    lost = count(O, O.stage == "lost", O.close_date >= a, O.close_date <= b, own(O.owner_id))
    won_n = sum(n for _, n, _ in won_rows)
    top: dict[int | None, dict] = {}
    for oid, cur, n, amt in db.execute(select(O.owner_id, O.currency, func.count(), func.sum(O.amount)).where(*won).group_by(O.owner_id, O.currency)):
        t = top.setdefault(oid, {"owner_id": oid, "count": 0, "amount": {}})
        t["count"] += n
        t["amount"][cur] = float(amt or 0)
    names = dict(db.execute(select(User.id, User.name)).all())
    cases = dict(db.execute(select(K.status, func.count()).where(K.status != "closed", own(K.owner_id)).group_by(K.status)).all())
    open_p = (P.status.not_in(("completed", "cancelled")), own(P.owner_id))
    delayed = db.scalars(select(P).where(*open_p, P.end_date < today).order_by(P.end_date).limit(5)).all()
    return {
        "date_from": a, "date_to": b,
        "leads_new": count(L, L.created_at >= t0, L.created_at < t1, own(L.owner_id)),
        "leads_converted": count(L, L.converted_at >= t0, L.converted_at < t1, own(L.owner_id)),
        "won_count": won_n, "won_amount": {c: float(v or 0) for c, _, v in won_rows}, "lost_count": lost,
        "win_rate": round(won_n * 100 / (won_n + lost)) if won_n + lost else None,
        "quotes": count(Q, Q.quote_date >= a, Q.quote_date <= b, own(Q.owner_id)),
        "orders": count(S, S.order_date >= a, S.order_date <= b, S.status != "cancelled", own(S.owner_id)),
        "open_opportunities": count(O, O.stage.not_in(OPP_CLOSED), own(O.owner_id)),
        "cases": [{"status": k, "label": v, "count": cases.get(k, 0)} for k, v in CASE_STATUS.items() if k != "closed"],
        "projects_open": count(P, *open_p), "projects_delayed": count(P, *open_p, P.end_date < today),
        "delayed_projects": [{"id": p.id, "name": p.name, "end_date": p.end_date, "progress": p.progress, "days": (today - p.end_date).days} for p in delayed],
        "top_owners": sorted(({**t, "owner_name": names.get(t["owner_id"]) or "(담당 없음)"} for t in top.values()),
                             key=lambda t: (-t["amount"].get("KRW", 0), -t["count"]))[:5],
    }
