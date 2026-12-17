"""M.SALES 4단계: 엑셀 가져오기 — 거래처·연락처·리드·영업기회를 한 번에 올리기.

양식 내려받기 → 채워서 올리기 → 미리보기(신규/갱신/변경없음/오류) → 확정. 오류가 있는 줄은 건너뛴다.
- 거래처: 같은 이름이 있으면 영업정보(구분·등급·업종·웹사이트·담당자·설명)만 갱신 (M.MFG 고객 정보는 안 바꿈)
- 연락처: 같은 거래처에 같은 이메일(없으면 같은 이름)이 있으면 갱신
- 리드: 전환 안 된 리드 중 같은 이메일(없으면 같은 회사·이름)이 있으면 갱신
- 영업기회: 항상 새로 (같은 거래처에 같은 이름이 있으면 오류)
"""
import base64
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from pydantic import BaseModel
from sqlalchemy import func, select, true
from sqlalchemy.orm import Session

from .. import excel
from .. import countries
from ..audit import log_change
from ..clock import now_utc, today_kst
from ..database import get_db
from ..deps import PERMISSIONS, SALES_OWNER_ROLES, require
from ..models import (ACCOUNT_RATINGS, ACCOUNT_TYPES, CURRENCIES, OPP_STAGES, Customer, SalesAccount, SalesContact,
                      SalesLead, SalesOpportunity, User)
from .customers import CustomerIn, _apply as apply_customer, to_out as customer_out

router = APIRouter(prefix="/sales/import", tags=["영업 엑셀 가져오기"])

# (헤더, 필드, 필수, 설명)
COLUMNS = {
    "accounts": [
        ("계정명", "name", True, "M.MFG 고객 이름과 같으면 그 고객의 영업정보를 갱신"),
        ("국내/해외", "region", False, "국내 또는 해외 (비우면 국내)"),
        ("사업자번호", "biz_no", False, "국내만"), ("대표자", "ceo", False, ""), ("주소", "address", False, ""),
        ("국가", "country", False, "해외만"), ("전화", "phone", False, ""), ("이메일", "email", False, ""),
        ("통화", "currency", False, "KRW·USD 등 (국내는 KRW)"),
        ("구분", "account_type", False, "잠재고객·고객·협력사"), ("등급", "rating", False, "상·중·하"),
        ("업종", "industry", False, ""), ("웹사이트", "website", False, ""),
        ("담당자", "owner", False, "M.SALES 사용자 이름 또는 아이디 (비우면 올린 사람)"), ("설명", "description", False, ""),
    ],
    "contacts": [
        ("계정명", "customer", True, "이미 등록된 계정"), ("이름", "name", True, ""), ("직책", "title", False, ""),
        ("부서", "department", False, ""), ("전화", "phone", False, ""), ("휴대폰", "mobile", False, ""),
        ("이메일", "email", False, ""), ("주 담당자", "is_primary", False, "Y 면 주 담당자"), ("메모", "note", False, ""),
    ],
    "leads": [
        ("이름", "name", True, ""), ("회사", "company", True, ""), ("직책", "title", False, ""), ("전화", "phone", False, ""),
        ("휴대폰", "mobile", False, ""), ("이메일", "email", False, ""), ("경로", "source", False, "전시회·웹·소개 등"),
        ("업종", "industry", False, ""), ("등급", "rating", False, "상·중·하"), ("국내/해외", "region", False, "국내 또는 해외"), ("국가", "country", False, ""),
        ("담당자", "owner", False, "M.SALES 사용자 이름 또는 아이디 (비우면 올린 사람)"), ("설명", "description", False, ""),
    ],
    "opportunities": [
        ("기회명", "name", True, ""), ("계정명", "customer", True, "이미 등록된 계정"),
        ("단계", "stage", False, "발굴·제안·견적·협상 (비우면 발굴)"), ("금액", "amount", False, "숫자"),
        ("통화", "currency", False, "비우면 계정 통화"), ("마감 예정일", "close_date", True, "2027-03-31 형식"),
        ("확률", "probability", False, "% (비우면 단계 기본값)"), ("경로", "source", False, ""),
        ("다음 단계", "next_step", False, ""), ("담당자", "owner", False, "M.SALES 사용자 이름 또는 아이디 (비우면 올린 사람)"),
        ("설명", "description", False, ""),
    ],
}
TITLES = {"accounts": "계정", "contacts": "연락처", "leads": "리드", "opportunities": "기회"}
MAX_ROWS = 3000


def _kind(kind: str) -> list:
    if kind not in COLUMNS:
        raise HTTPException(404, "가져올 수 있는 것은 계정·연락처·리드·기회입니다.")
    return COLUMNS[kind]


@router.get("/{kind}/template")
def template(kind: str, _: User = Depends(require("sales.write"))):
    cols = _kind(kind)
    wb = Workbook()
    ws = wb.active
    ws.title = TITLES[kind]
    req = PatternFill("solid", fgColor="FDE2E2")
    opt = PatternFill("solid", fgColor="E8EEF7")
    for i, (h, _f, must, _d) in enumerate(cols, 1):
        c = ws.cell(1, i, h + (" *" if must else ""))
        c.font = Font(bold=True)
        c.fill = req if must else opt
        ws.column_dimensions[c.column_letter].width = max(12, len(h) * 2 + 4)
    ws.freeze_panes = "A2"
    g = wb.create_sheet("설명")
    g.append(["칸", "필수", "설명"])
    for c in g[1]:
        c.font = Font(bold=True)
    for h, _f, must, d in cols:
        g.append([h, "필수" if must else "", d])
    g.append([])
    g.append(["첫 시트의 1행(제목)은 지우거나 바꾸지 마세요. 2행부터 한 줄에 하나씩 넣습니다. 칸 순서는 바꿔도 됩니다."])
    g.column_dimensions["A"].width, g.column_dimensions["C"].width = 14, 60
    return excel.response(wb, f"M.SALES_{TITLES[kind]}_양식.xlsx")


def _norm(h) -> str:
    """제목 칸 비교용. 예전 양식의 이름(거래처명·영업기회명)도 받는다."""
    s = str(h or "").replace("*", "").replace(" ", "").strip()
    return s.replace("거래처", "계정").replace("영업기회", "기회")


def _text(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    return s or None


def parse(content: bytes, kind: str) -> list[dict]:
    cols = _kind(kind)
    try:
        wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "엑셀(.xlsx) 파일을 읽을 수 없습니다.")
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    by_name = {_norm(h): f for h, f, _m, _d in cols}
    head_i, idx = None, {}
    for i, r in enumerate(rows[:10]):  # 제목 줄 찾기 (위에 안내 줄이 있어도 됨)
        found = {by_name[_norm(v)]: j for j, v in enumerate(r) if _norm(v) in by_name}
        if all(f in found for _h, f, m, _d in cols if m):
            head_i, idx = i, found
            break
    if head_i is None:
        need = ", ".join(h for h, _f, m, _d in cols if m)
        raise HTTPException(400, f"제목 줄을 찾지 못했습니다. [양식 내려받기]의 양식을 쓰세요 (필수 칸: {need}).")
    out = []
    for n, r in enumerate(rows[head_i + 1:], start=head_i + 2):
        it = {f: (r[j] if j < len(r) else None) for f, j in idx.items()}
        if all(_text(v) is None for v in it.values()):
            continue
        it = {f: (v if isinstance(v, (datetime, date)) else _text(v)) for f, v in it.items()}
        it["row"] = n
        out.append(it)
        if len(out) > MAX_ROWS:
            raise HTTPException(400, f"한 번에 {MAX_ROWS}줄까지 올릴 수 있습니다.")
    for it in out:
        it["errors"], it["warnings"] = [], []
        for h, f, must, _d in cols:
            if must and not it.get(f):
                it["errors"].append(f"{h} 없음")
    return out


class ImportIn(BaseModel):
    filename: str | None = None
    content_b64: str
    apply: bool = False  # false = 미리보기만


def _owners(db: Session) -> dict[str, int]:
    users = db.scalars(select(User).where(User.is_active.is_(True), User.role.in_(SALES_OWNER_ROLES))).all()
    out = {}
    for u in users:
        out.setdefault(u.username.lower(), u.id)
        out.setdefault((u.name or "").strip().lower(), u.id)
    return out


def _pick(label_map: dict, v, what: str, it: dict):
    """한글 표시값(또는 코드) → 코드. 모르는 값이면 오류."""
    if not v:
        return None
    for code, label in label_map.items():
        lab = label[0] if isinstance(label, tuple) else label
        if v in (code, lab):
            return code
    it["errors"].append(f"{what} '{v}'를 모르겠습니다 ({', '.join((l[0] if isinstance(l, tuple) else l) for l in label_map.values())})")
    return None


def _region(v, it) -> bool:
    if not v or v in ("국내", "N", "n"):
        return False
    if v in ("해외", "Y", "y"):
        return True
    it["errors"].append(f"국내/해외 '{v}'를 모르겠습니다")
    return False


def _date(v, it, what):
    if not v:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v).replace(".", "-").replace("/", "-")[:10])
    except ValueError:
        it["errors"].append(f"{what} '{v}' 날짜 형식 (2027-03-31)")


def _num(v, it, what):
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v).replace(",", "").strip())
    except InvalidOperation:
        it["errors"].append(f"{what} '{v}' 숫자가 아닙니다")


def _customer_by_name(db: Session, name: str | None) -> Customer | None:
    if not name:
        return None
    return db.scalar(select(Customer).where(func.lower(Customer.name) == name.strip().lower()))


def _changes(obj, values: dict) -> list[str]:
    return [f for f, v in values.items() if v is not None and getattr(obj, f) != v]


@router.post("/{kind}")
def import_rows(kind: str, data: ImportIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    try:
        content = base64.b64decode(data.content_b64)
    except ValueError:
        raise HTTPException(400, "파일 내용을 읽을 수 없습니다.")
    items = parse(content, kind)
    owners = _owners(db)
    default_owner = me.id if me.role in SALES_OWNER_ROLES else None
    reason = f"M.SALES 엑셀 가져오기 {data.filename or ''}".strip()
    seen: set = set()  # 같은 파일 안 중복
    result = []
    for it in items:
        owner = default_owner
        if it.get("owner"):
            owner = owners.get(it["owner"].lower())
            if not owner:
                it["errors"].append(f"담당자 '{it['owner']}'를 찾을 수 없습니다 (M.SALES 사용자 이름·아이디)")
        handler = {"accounts": _do_account, "contacts": _do_contact, "leads": _do_lead, "opportunities": _do_opp}[kind]
        label, status, changes = handler(db, me, it, owner, seen, data.apply, reason)
        if it["errors"]:
            status = "error"
        result.append({"row": it["row"], "label": label, "status": status, "changes": changes,
                       "errors": it["errors"], "warnings": it["warnings"]})
    if data.apply:
        db.commit()
    else:
        db.rollback()
    count = lambda st: sum(1 for r in result if r["status"] == st)  # noqa: E731
    return {"applied": data.apply, "kind": kind,
            "summary": {"total": len(result), "new": count("new"), "update": count("update"), "same": count("same"),
                        "error": count("error"), "warnings": sum(1 for r in result if r["warnings"])},
            "items": result}


def _dup(seen: set, key, it: dict) -> None:
    if key in seen:
        it["errors"].append("파일 안에 같은 줄이 또 있습니다")
    seen.add(key)


def _do_account(db, me, it, owner, seen, apply, reason):
    name = it.get("name")
    label = name or ""
    is_foreign = _region(it.get("region"), it)
    atype = _pick(ACCOUNT_TYPES, it.get("account_type"), "구분", it)
    rating = _pick(ACCOUNT_RATINGS, it.get("rating"), "등급", it)
    if name:
        _dup(seen, name.lower(), it)
    c = _customer_by_name(db, name)
    sales = {"account_type": atype, "rating": rating, "industry": it.get("industry"), "website": it.get("website"),
             "description": it.get("description"), "owner_id": owner if it.get("owner") else None}
    if c:
        acc = db.get(SalesAccount, c.id)
        changes = _changes(acc, sales) if acc else [f for f, v in sales.items() if v is not None] or ["영업정보"]
        if it.get("biz_no") or it.get("address") or it.get("ceo"):
            it["warnings"].append("이미 있는 고객이라 고객 정보(사업자번호·주소 등)는 바꾸지 않습니다 (영업정보만)")
        if apply and changes and not it["errors"]:
            if not acc:
                acc = SalesAccount(customer_id=c.id, owner_id=owner)
                db.add(acc)
            before = {f: getattr(acc, f, None) for f in sales}
            for f, v in sales.items():
                if v is not None:
                    setattr(acc, f, v)
            acc.updated_at = now_utc()
            db.flush()
            log_change(db, me, "sales_account", c.id, "import", before, {f: getattr(acc, f) for f in sales}, reason)
        return label, ("update" if changes else "same"), changes
    info = None
    if name:
        try:
            info = CustomerIn(name=name, is_foreign=is_foreign, biz_no=it.get("biz_no"), ceo=it.get("ceo"),
                              address=it.get("address"), country=it.get("country"), phone=it.get("phone"),
                              email=it.get("email"), currency=(it.get("currency") or ("USD" if is_foreign else "KRW")).upper())
        except ValueError as e:
            it["errors"].append(f"값 확인: {e.errors()[0]['loc'][0]}")
    if info and info.currency not in CURRENCIES:
        it["errors"].append(f"통화는 {', '.join(CURRENCIES)} 중 하나입니다")
    if info and not is_foreign and info.currency != "KRW":
        it["errors"].append("국내 고객의 통화는 KRW 입니다")
    if apply and info and not it["errors"]:
        c = Customer()
        try:
            apply_customer(db, c, info)
        except HTTPException as e:
            it["errors"].append(e.detail)
            return label, "error", []
        db.add(c)
        db.flush()
        db.add(SalesAccount(customer_id=c.id, owner_id=owner, account_type=atype or "prospect", rating=rating,
                            industry=it.get("industry"), website=it.get("website"), description=it.get("description"),
                            updated_at=now_utc()))
        log_change(db, me, "customer", c.id, "create", None, customer_out(c), reason=reason)
    return label, "new", []


CONTACT_F = ["title", "department", "phone", "mobile", "email", "note"]


def _do_contact(db, me, it, owner, seen, apply, reason):
    c = _customer_by_name(db, it.get("customer"))
    label = f"{it.get('customer') or ''} {it.get('name') or ''}".strip()
    if it.get("customer") and not c:
        it["errors"].append(f"계정 '{it['customer']}'가 없습니다. 계정을 먼저 올리세요")
    if it.get("email") and "@" not in it["email"]:
        it["errors"].append("이메일 형식")
    primary = (it.get("is_primary") or "").upper() in ("Y", "O", "예", "주")
    if not c or it["errors"]:
        return label, "new", []
    _dup(seen, (c.id, (it.get("email") or it.get("name") or "").lower()), it)
    stmt = select(SalesContact).where(SalesContact.customer_id == c.id)
    x = (db.scalar(stmt.where(func.lower(SalesContact.email) == it["email"].lower())) if it.get("email") else None) or \
        db.scalar(stmt.where(SalesContact.name == it["name"], SalesContact.email.is_(None) if it.get("email") else true()))
    vals = {f: it.get(f) for f in CONTACT_F} | {"name": it["name"]}
    if x:
        changes = _changes(x, vals) + (["is_primary"] if primary and not x.is_primary else [])
        if apply and changes and not it["errors"]:
            before = {f: getattr(x, f) for f in vals} | {"is_primary": x.is_primary}
            for f, v in vals.items():
                if v is not None:
                    setattr(x, f, v)
            if primary:
                _set_primary(db, c.id, x)
            db.flush()
            log_change(db, me, "sales_contact", x.id, "import", before, {f: getattr(x, f) for f in vals} | {"is_primary": x.is_primary}, reason)
        return label, ("update" if changes else "same"), changes
    if apply and not it["errors"]:
        x = SalesContact(customer_id=c.id, owner_id=owner, created_by=me.id, **vals)
        db.add(x)
        db.flush()
        if primary:
            _set_primary(db, c.id, x)
        log_change(db, me, "sales_contact", x.id, "create", None, vals | {"customer": c.name}, reason)
    return label, "new", []


def _set_primary(db, customer_id, x):
    for o in db.scalars(select(SalesContact).where(SalesContact.customer_id == customer_id, SalesContact.is_primary.is_(True))):
        o.is_primary = False
    x.is_primary = True


LEAD_F = ["name", "company", "title", "phone", "mobile", "email", "source", "industry", "country", "description"]


def _do_lead(db, me, it, owner, seen, apply, reason):
    label = f"{it.get('company') or ''} {it.get('name') or ''}".strip()
    rating = _pick(ACCOUNT_RATINGS, it.get("rating"), "등급", it)
    is_foreign = _region(it.get("region"), it)
    if it.get("email") and "@" not in it["email"]:
        it["errors"].append("이메일 형식")
    if it["errors"]:
        return label, "new", []
    _dup(seen, (it.get("email") or f"{it['company']}|{it['name']}").lower(), it)
    open_ = select(SalesLead).where(SalesLead.status != "converted")
    x = (db.scalar(open_.where(func.lower(SalesLead.email) == it["email"].lower()).limit(1)) if it.get("email") else None) or \
        db.scalar(open_.where(SalesLead.company == it["company"], SalesLead.name == it["name"]).limit(1))
    vals = {f: it.get(f) for f in LEAD_F} | {"rating": rating, "country": countries.normalize(it.get("country"))}
    if x:
        changes = _changes(x, vals)
        if apply and changes and not it["errors"]:
            before = {f: getattr(x, f) for f in vals}
            for f, v in vals.items():
                if v is not None:
                    setattr(x, f, v)
            x.updated_at = now_utc()
            db.flush()
            log_change(db, me, "sales_lead", x.id, "import", before, {f: getattr(x, f) for f in vals}, reason)
        return label, ("update" if changes else "same"), changes
    if db.scalar(select(SalesLead.id).where(SalesLead.status == "converted", func.lower(SalesLead.email) == (it.get("email") or "").lower()).limit(1)):
        it["warnings"].append("같은 이메일의 리드가 이미 전환됐습니다 (새 리드로 등록)")
    if apply and not it["errors"]:
        x = SalesLead(**vals, is_foreign=is_foreign, status="new", owner_id=owner, created_by=me.id,
                      is_unread=owner is not None and owner != me.id)
        db.add(x)
        db.flush()
        log_change(db, me, "sales_lead", x.id, "create", None, vals, reason)
    return label, "new", []


def _do_opp(db, me, it, owner, seen, apply, reason):
    label = it.get("name") or ""
    c = _customer_by_name(db, it.get("customer"))
    if it.get("customer") and not c:
        it["errors"].append(f"계정 '{it['customer']}'가 없습니다. 계정을 먼저 올리세요")
    stage = _pick({k: v for k, v in OPP_STAGES.items() if k not in ("won", "lost")}, it.get("stage"), "단계", it) or "prospecting"
    amount = _num(it.get("amount"), it, "금액")
    prob = _num(it.get("probability"), it, "확률")
    if prob is not None and not (0 <= prob <= 100):
        it["errors"].append("확률은 0~100")
    close = _date(it.get("close_date"), it, "마감 예정일")
    cur = (it.get("currency") or (c.currency if c else "KRW")).upper()
    if cur not in CURRENCIES:
        it["errors"].append(f"통화는 {', '.join(CURRENCIES)} 중 하나입니다")
    if amount is not None and amount < 0:
        it["errors"].append("금액은 0 이상")
    if close and close < today_kst():
        it["warnings"].append("마감 예정일이 지났습니다")
    if c and it.get("name"):
        _dup(seen, (c.id, it["name"].lower()), it)
        if db.scalar(select(SalesOpportunity.id).where(SalesOpportunity.customer_id == c.id,
                                                       func.lower(SalesOpportunity.name) == it["name"].lower()).limit(1)):
            it["errors"].append("같은 계정에 같은 이름의 기회가 이미 있습니다")
    if apply and not it["errors"]:
        o = SalesOpportunity(name=it["name"], customer_id=c.id, stage=stage, amount=amount or 0, currency=cur,
                             probability=int(prob) if prob is not None else OPP_STAGES[stage][1], close_date=close,
                             source=it.get("source"), next_step=it.get("next_step"), description=it.get("description"),
                             owner_id=owner, created_by=me.id)
        db.add(o)
        db.flush()
        log_change(db, me, "sales_opportunity", o.id, "create", None,
                   {"name": o.name, "customer": c.name, "stage": stage, "amount": o.amount, "close_date": close}, reason)
    return label, "new", []
