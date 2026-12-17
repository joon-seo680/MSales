"""M.SALES 추가: 보고서 작성기. 종류·열·조건·기간·묶기·정렬·차트를 골라 보고, 저장·공유하고, 홈에 차트로 올린다.

조건은 report_registry 에 있는 필드로만 만든다 (모르는 필드·연산자는 버린다). 금액은 통화별로 따로 더한다.
"""
import json
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, or_, select, true
from sqlalchemy.orm import Session

from ..audit import log_change
from ..clock import add_months, kst_day_start, now_utc, to_kst, today_kst
from ..database import get_db
from ..deps import require
from ..models import SalesOrderLine, SalesQuote, SalesQuoteLine, SalesSavedReport, SalesforceImport, User
from ..report_registry import EMPTY_OPS, OPS, TYPES, F, T
from .sales_search import _act_link

router = APIRouter(prefix="/sales/report-builder", tags=["영업 보고서 작성기"])
MAX_FILTERS, MAX_ROWS, HOME_MAX = 10, 2000, 4
PERIODS = {"all": "전체 기간", "this_week": "이번 주", "last_week": "지난 주", "this_month": "이번 달", "last_month": "지난달", "this_quarter": "이번 분기", "this_year": "올해", "last_year": "작년",
           "last_30": "최근 30일", "custom": "직접 입력"}
NO_VALUE = "(없음)"


def period_range(key: str, a: date | None, b: date | None) -> tuple[date | None, date | None]:
    """양 끝을 포함하는 한국 날짜."""
    t = today_kst()
    m1 = t.replace(day=1)
    q1 = date(t.year, (t.month - 1) // 3 * 3 + 1, 1)
    day = timedelta(days=1)
    w1 = t - timedelta(days=t.weekday())  # 월요일
    return {
        "this_week": (w1, w1 + 6 * day), "last_week": (w1 - 7 * day, w1 - day),
        "this_month": (m1, add_months(m1, 1) - day), "last_month": (add_months(m1, -1), m1 - day),
        "this_quarter": (q1, add_months(q1, 3) - day), "this_year": (date(t.year, 1, 1), date(t.year, 12, 31)),
        "last_year": (date(t.year - 1, 1, 1), date(t.year - 1, 12, 31)), "last_30": (t - timedelta(days=29), t), "custom": (a, b),
    }.get(key, (None, None))


def _date(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def normalize(t: T, cfg: dict) -> dict:
    """설정을 화이트리스트로 거른다. 모르는 것은 오류 대신 버린다 (필드가 없어진 옛 저장본도 열리게)."""
    cfg = cfg if isinstance(cfg, dict) else {}

    def part(key, kind):
        return cfg[key] if isinstance(cfg.get(key), kind) else kind()

    cols = list(dict.fromkeys(c for c in part("columns", list) if isinstance(c, str) and t.get(c)))
    filters = []
    for f in part("filters", list):
        d = t.get(f.get("field")) if isinstance(f, dict) else None
        op = str(f.get("op")) if d else ""
        if d and (op in OPS[d.kind] or (op in EMPTY_OPS and d.nullable)):
            filters.append({"field": d.key, "op": op, "value": "" if f.get("value") is None else str(f["value"])[:200]})
    p, s = part("period", dict), part("sort", dict)
    pf, sf, g = t.get(p.get("field")), t.get(s.get("field")), t.get(cfg.get("group_by"))
    group = g.key if g and g.kind not in ("number", "money") else None
    return {
        "columns": cols or list(t.columns), "filters": filters[:MAX_FILTERS],
        "period": {"field": pf.key if pf and pf.kind in ("date", "datetime") else t.period, "key": p["key"] if str(p.get("key")) in PERIODS else "all",
                   "from": str(_date(p.get("from")) or ""), "to": str(_date(p.get("to")) or "")},
        "group_by": group,
        "sort": {"field": sf.key if sf else t.sort[0], "dir": s["dir"] if sf and s.get("dir") in ("asc", "desc") else t.sort[1]},
        "chart": "bar" if cfg.get("chart") == "bar" and group else "none",
        "description": part("description", str).strip()[:500]}  # 설명 칸은 테이블에 없어 설정과 함께 둔다


def _amount(t: T):
    """견적·수주 공급가액: 품목 금액 합 (통화 단위 반올림은 화면과 같게 줄마다)."""
    if t.model is SalesQuote:
        l, parent = SalesQuoteLine, SalesQuoteLine.quote_id
        v = l.quantity * l.unit_price * (100 - l.discount_pct) / 100
    else:
        l, parent = SalesOrderLine, SalesOrderLine.order_id
        v = l.quantity * l.unit_price
    line = case((t.model.currency.in_(("KRW", "JPY")), func.round(v, 0)), else_=func.round(v, 2))
    return select(func.coalesce(func.sum(line), 0)).where(parent == t.model.id).correlate(t.model).scalar_subquery()


def _col(t: T, f: F):
    return f.col if f.col is not None else _amount(t)


def _between(f: F, c, a: date | None, b: date | None):
    """날짜 범위 (양 끝 포함). 시각 컬럼은 한국 날짜의 경계로 비교한다."""
    ts = f.kind == "datetime"
    conds = [true()]
    if a:
        conds.append(c >= (kst_day_start(a) if ts else a))
    if b:
        conds.append(c < kst_day_start(b + timedelta(days=1)) if ts else c <= b)
    return and_(*conds)


def _cond(t: T, f: F, op: str, v: str, me: User):
    c = _col(t, f)
    text = f.kind in ("text", "relation")
    if op in EMPTY_OPS:
        e = or_(c.is_(None), c == "") if text else c.is_(None)
        return e if op == "empty" else and_(c.is_not(None), c != "") if text else c.is_not(None)
    if v == "":
        return None  # 값을 아직 안 넣은 조건은 무시
    if text:
        esc = v.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        if op == "contains":
            return c.ilike(f"%{esc}%", escape="\\")
        if op == "starts":
            return c.ilike(f"{esc}%", escape="\\")
        return func.lower(c) == v.lower() if op == "eq" else or_(c.is_(None), func.lower(c) != v.lower())
    if f.kind in ("user", "enum"):
        if f.kind == "user":
            val = me.id if v == "__me__" else int(v) if v.isdecimal() and len(v) < 10 else -1
        else:
            val = v == "1" if set(f.options) == {"0", "1"} else v
        return c == val if op == "eq" else or_(c.is_(None), c != val)
    if f.kind in ("date", "datetime"):
        d = _date(v)
        return _between(f, c, d if op == "gte" else None, d if op == "lte" else None) if d else None
    try:
        n = Decimal(v.replace(",", ""))
    except InvalidOperation:
        return None
    if not n.is_finite():
        return None
    return c == n if op == "eq" else c >= n if op == "gte" else c <= n


def _sf_owner_names(db: Session, t: T) -> dict[int, str]:
    """담당자가 빈 이관 자료(리드·계정·기회)의 원래 Salesforce 소유자 (퇴사자)."""
    obj = {"lead": "Lead", "account": "Account", "opportunity": "Opportunity"}.get(t.key)
    I = SalesforceImport
    return dict(db.execute(select(I.erp_id, I.sf_owner_name).where(I.sf_object == obj, I.result == "imported", I.sf_owner_name.is_not(None))).all()) if obj else {}


def run(db: Session, me: User, t: T, cfg: dict) -> dict:
    """설정(normalize 를 거친 것)을 실행. 묶음·합계는 전체 자료로, 표는 앞의 MAX_ROWS 줄만."""
    p = cfg["period"]
    a, b = period_range(p["key"], _date(p["from"]), _date(p["to"]))
    pf = t.get(p["field"])
    conds = [_between(pf, _col(t, pf), a, b)] if a or b else []
    for f in cfg["filters"]:
        x = _cond(t, t.get(f["field"]), f["op"], f["value"], me)
        if x is not None:
            conds.append(x)
    money = next((f for f in t.fields if f.kind == "money"), None)
    gf = t.get(cfg["group_by"]) if cfg["group_by"] else None
    keys = list(dict.fromkeys([*cfg["columns"], *([gf.key] if gf else []), *([money.key, "currency"] if money else [])]))
    users = dict(db.execute(select(User.id, User.name)).all())
    sf = _sf_owner_names(db, t) if "owner" in keys else {}
    by = t.get(cfg["sort"]["field"])
    sc = select(User.name).where(User.id == by.col).scalar_subquery() if by.kind == "user" else _col(t, by)
    stmt = select(t.model.id, *[_col(t, t.get(k)).label(f"c_{k}") for k in keys]).select_from(t.model)
    for m, on in t.joins:
        stmt = stmt.outerjoin(m, on)
    stmt = stmt.where(*conds).order_by(sc.is_(None), sc.desc() if cfg["sort"]["dir"] == "desc" else sc.asc(), t.model.id.desc())

    def show(f: F, v, rid=None):
        if v is None or v == "":
            return sf.get(rid) if f.kind == "user" else None
        if f.kind == "enum":
            k = str(int(v)) if isinstance(v, bool) else str(v)
            return f.options.get(k, k)
        if f.kind == "user":
            return users.get(v)
        if f.kind == "datetime":
            return str(to_kst(v).date())
        if f.kind == "date":
            return str(v)
        return float(v) if f.kind in ("number", "money") else v

    def add(box: dict, d: dict):
        box[d["currency"]] = box.get(d["currency"], Decimal(0)) + Decimal(str(d[money.key] or 0))

    rows, groups, sums, total = [], {}, {}, 0
    for r in db.execute(stmt):
        d = dict(zip(keys, r[1:]))
        total += 1
        if money:
            add(sums, d)
        label = None
        if gf:
            label = show(gf, d[gf.key], r[0]) or NO_VALUE
            if gf.kind in ("date", "datetime") and label != NO_VALUE:
                label = label[:7]  # 날짜는 달로 묶는다
            g = groups.setdefault(label, {"label": label, "count": 0, "amount": {}})
            g["count"] += 1
            if money:
                add(g["amount"], d)
        if len(rows) < MAX_ROWS:
            rows.append({"id": r[0], "link": f"{t.link}{r[0]}" if t.link else None, "currency": d.get("currency"), "group": label,
                         "cells": [show(t.get(k), d[k], r[0]) for k in cfg["columns"]]})
    if not t.link and rows:  # 활동은 상세 화면이 없어 붙어 있는 자료로 연다
        ids = [r["id"] for r in rows]
        acts = {x.id: x for x in db.scalars(select(t.model).where(t.model.id.in_(ids)))}
        for r in rows:
            r["link"] = _act_link(acts[r["id"]])
    out = [{**g, "amount": {k: float(v) for k, v in g["amount"].items()}} for g in groups.values()]
    if gf and gf.kind == "enum":
        order = list(gf.options.values())
        out.sort(key=lambda g: order.index(g["label"]) if g["label"] in order else 99)
    elif gf and gf.kind in ("date", "datetime"):
        out.sort(key=lambda g: g["label"])
    else:
        out.sort(key=lambda g: (g["label"] == NO_VALUE, -g["count"], g["label"]))
    return {"type": t.key, "type_label": t.label, "config": cfg, "total": total, "truncated": total > len(rows), "rows": rows, "groups": out,
            "amount": {k: float(v) for k, v in sums.items()}, "date_from": a, "date_to": b,
            "columns": [{"key": k, "label": t.get(k).label, "kind": t.get(k).kind} for k in cfg["columns"]]}


def _type(key: str) -> T:
    if key not in TYPES:
        raise HTTPException(400, "보고서 종류를 확인하세요.")
    return TYPES[key]


class RunIn(BaseModel):
    report_type: str
    config: dict = {}


class SaveIn(RunIn):
    name: str = Field(min_length=1, max_length=100)
    is_shared: bool = False
    on_home: bool = False


@router.get("/types")
def types(_: User = Depends(require("sales.read"))):
    return {"types": [{"key": t.key, "label": t.label, "config": normalize(t, {}), "fields": [
        {"key": f.key, "label": f.label, "kind": f.kind, "options": f.options, "groupable": f.kind not in ("number", "money"),
         "ops": OPS[f.kind] | (EMPTY_OPS if f.nullable else {})} for f in t.fields]} for t in TYPES.values()], "periods": PERIODS}


@router.post("/run")
def run_report(data: RunIn, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    t = _type(data.report_type)
    return run(db, me, t, normalize(t, data.config))


def saved_out(r: SalesSavedReport, me: User, names: dict) -> dict:
    t = TYPES.get(r.report_type)
    return {"id": r.id, "name": r.name, "report_type": r.report_type, "type_label": t.label if t else r.report_type,
            "config": normalize(t, json.loads(r.config)) if t else {}, "is_shared": r.is_shared, "on_home": r.on_home, "mine": r.owner_id == me.id,
            "owner_name": names.get(r.owner_id), "updated_at": r.updated_at or r.created_at}


def _names(db: Session) -> dict:
    return dict(db.execute(select(User.id, User.name)).all())


@router.get("/saved")
def saved(db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    R, names = SalesSavedReport, _names(db)
    return [saved_out(r, me, names) for r in db.scalars(select(R).where(or_(R.owner_id == me.id, R.is_shared.is_(True))).order_by(R.name, R.id))]


def _saved(db: Session, me: User, rid: int, mine: bool = False) -> SalesSavedReport:
    r = db.get(SalesSavedReport, rid)
    if not r or (r.owner_id != me.id and not r.is_shared):
        raise HTTPException(404, "저장한 보고서를 찾을 수 없습니다.")
    if mine and r.owner_id != me.id:
        raise HTTPException(403, "내가 만든 보고서만 고칠 수 있습니다. [다른 이름으로 저장]을 이용하세요.")
    return r


@router.get("/saved/{rid}")
def get_saved(rid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    return saved_out(_saved(db, me, rid), me, _names(db))


def _store(db: Session, me: User, r: SalesSavedReport, data: SaveIn) -> None:
    t = _type(data.report_type)
    cfg = normalize(t, data.config)
    name = data.name.strip()
    if not name:
        raise HTTPException(400, "보고서 이름을 입력하세요.")
    if data.on_home:
        if cfg["chart"] == "none":
            raise HTTPException(400, "홈에 올리려면 묶을 필드와 막대 차트를 고르세요.")
        n = db.scalar(select(func.count()).select_from(SalesSavedReport).where(
            SalesSavedReport.owner_id == me.id, SalesSavedReport.on_home.is_(True), SalesSavedReport.id != (r.id or 0)))
        if n >= HOME_MAX:
            raise HTTPException(400, f"홈에는 차트를 {HOME_MAX}개까지 올릴 수 있습니다.")
    r.name, r.report_type, r.config = name, t.key, json.dumps(cfg, ensure_ascii=False)
    r.is_shared, r.on_home = data.is_shared, data.on_home


@router.post("/saved")
def create_saved(data: SaveIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    r = SalesSavedReport(owner_id=me.id)
    _store(db, me, r, data)
    db.add(r)
    db.flush()
    log_change(db, me, "sales_report", r.id, "create", None, {"name": r.name, "is_shared": r.is_shared})
    db.commit()
    return saved_out(r, me, {me.id: me.name})


@router.put("/saved/{rid}")
def update_saved(rid: int, data: SaveIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    r = _saved(db, me, rid, True)

    def snap():
        return {"name": r.name, "is_shared": r.is_shared, "on_home": r.on_home, "config": r.config}

    before = snap()
    _store(db, me, r, data)
    r.updated_at = now_utc()
    log_change(db, me, "sales_report", r.id, "update", before, snap())
    db.commit()
    return saved_out(r, me, {me.id: me.name})


@router.delete("/saved/{rid}")
def delete_saved(rid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    r = _saved(db, me, rid, True)
    log_change(db, me, "sales_report", r.id, "delete", {"name": r.name}, None)
    db.delete(r)
    db.commit()
    return {"ok": True}


@router.get("/home")
def home_charts(db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    """홈에 올린 내 보고서 차트 (묶음만)."""
    R, out = SalesSavedReport, []
    for r in db.scalars(select(R).where(R.owner_id == me.id, R.on_home.is_(True)).order_by(R.id).limit(HOME_MAX)):
        s = saved_out(r, me, {})
        if s["config"] and s["config"]["group_by"]:
            x = run(db, me, TYPES[r.report_type], s["config"])
            out.append({"id": r.id, "name": r.name, "type_label": s["type_label"], "total": x["total"], "groups": x["groups"], "amount": x["amount"]})
    return out
