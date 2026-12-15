"""M.SALES 추가: 수출 서류(5종)·포장 정보·발행 기록, 원가 제안.

서류는 견적에서 만든다. 그 견적의 수주에 PI 번호가 있으면 견적송장·상업송장·포장명세서의 번호로 쓴다.
main 의 출하 화면이 만드는 CI·PL 은 실제 출고 수량 기준이라 성격이 다르다 (MERGE_NOTES 2번).
"""
import re
from decimal import Decimal
from urllib.parse import quote as urlquote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..audit import log_change
from ..clock import today_kst
from ..database import get_db
from ..deps import require
from ..export_pdf import TITLES, export_pdf
from ..models import DOC_TYPES, SalesDocIssue, SalesOrder, SalesQuote, SalesQuoteLine, SalesQuotePacking, SalesQuoteTerms, User
from .sales_docs import _clean, _cur, _get_quote, quote_out

router = APIRouter(prefix="/sales", tags=["영업 수출 서류"])
TERMS = ("price_terms", "warranty_terms", "packing_terms")


class PackingIn(BaseModel):
    quote_line_id: int
    net_weight: Decimal | None = Field(default=None, ge=0, lt=10 ** 9)
    gross_weight: Decimal | None = Field(default=None, ge=0, lt=10 ** 9)
    dimensions: str | None = Field(default=None, max_length=100)
    boxes: int | None = Field(default=None, ge=0, lt=10 ** 9)


class DocInfoIn(BaseModel):
    price_terms: str | None = Field(default=None, max_length=200)
    warranty_terms: str | None = Field(default=None, max_length=200)
    packing_terms: str | None = Field(default=None, max_length=200)
    packing: list[PackingIn] = []


class IssueIn(BaseModel):
    doc_type: str
    lang: str = "en"
    recipient: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=300)


def _packing(db: Session, x: SalesQuote) -> dict[int, SalesQuotePacking]:
    return {k.quote_line_id: k for k in db.scalars(select(SalesQuotePacking).where(SalesQuotePacking.quote_line_id.in_([l.id for l in x.lines])))}


def info_out(db: Session, x: SalesQuote) -> dict:
    t, pk = db.get(SalesQuoteTerms, x.id), _packing(db, x)
    names = dict(db.execute(select(User.id, User.name)).all())

    def num(v):
        return float(v) if v is not None else None

    packing = []
    for l in x.lines:
        k = pk.get(l.id)
        packing.append({"quote_line_id": l.id, "material": l.material.name, "code": l.material.code, "spec": l.material.spec,
                        "quantity": float(l.quantity), "unit": l.material.unit, "net_weight": num(k.net_weight) if k else None,
                        "gross_weight": num(k.gross_weight) if k else None, "dimensions": k.dimensions if k else None, "boxes": k.boxes if k else None})
    return {
        **{f: getattr(t, f) if t else None for f in TERMS}, "packing": packing,
        "doc_types": [{"key": k, "label": v, "langs": list(TITLES[k])} for k, v in DOC_TYPES.items()],
        "issues": [{"id": i.id, "doc_type": i.doc_type, "label": DOC_TYPES.get(i.doc_type, i.doc_type), "lang": i.lang, "recipient": i.recipient,
                    "file_name": i.file_name, "note": i.note, "by": names.get(i.created_by), "created_at": i.created_at}
                   for i in db.scalars(select(SalesDocIssue).where(SalesDocIssue.quote_id == x.id).order_by(SalesDocIssue.id.desc()))]}


@router.get("/quotes/{qid}/documents")
def get_info(qid: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    return info_out(db, _get_quote(db, qid))


@router.put("/quotes/{qid}/documents")
def save_info(qid: int, data: DocInfoIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """서류 조건·포장 정보. 금액이 바뀌지 않으므로 발송·수주한 견적에서도 고칠 수 있다."""
    x = _get_quote(db, qid)
    before = info_out(db, x)
    ids = {l.id for l in x.lines}
    for k in data.packing:
        if k.quote_line_id not in ids:
            raise HTTPException(400, "견적 품목이 바뀌었습니다. 화면을 새로 고친 뒤 다시 저장하세요.")
        if k.net_weight is not None and k.gross_weight is not None and k.gross_weight < k.net_weight:
            raise HTTPException(400, "총중량은 순중량보다 작을 수 없습니다.")
    t = db.get(SalesQuoteTerms, x.id)
    if not t:
        t = SalesQuoteTerms(quote_id=x.id)
        db.add(t)
    for f in TERMS:
        setattr(t, f, _clean(getattr(data, f)))
    have = _packing(db, x)
    for k in data.packing:
        row = have.get(k.quote_line_id)
        if not row:
            row = have[k.quote_line_id] = SalesQuotePacking(quote_line_id=k.quote_line_id)
            db.add(row)
        row.net_weight, row.gross_weight, row.dimensions, row.boxes = k.net_weight, k.gross_weight, _clean(k.dimensions), k.boxes
    db.flush()
    after = info_out(db, x)
    keys = (*TERMS, "packing")
    log_change(db, me, "sales_quote", x.id, "update", {k: before[k] for k in keys}, {k: after[k] for k in keys}, "수출 서류 정보")
    db.commit()
    return after


def _check(doc_type: str, lang: str) -> None:
    if doc_type not in DOC_TYPES:
        raise HTTPException(400, "서류 종류를 확인하세요.")
    if lang not in TITLES[doc_type]:
        raise HTTPException(400, "상업송장은 영문만 있습니다." if doc_type == "ci" else "언어를 확인하세요.")


def doc_data(db: Session, x: SalesQuote, doc_type: str, lang: str) -> dict:
    o, info, c = quote_out(db, x), info_out(db, x), x.customer
    pk = {k["quote_line_id"]: k for k in info["packing"]}
    order = db.scalar(select(SalesOrder).where(SalesOrder.quote_id == x.id, SalesOrder.status != "cancelled").order_by(SalesOrder.id.desc()).limit(1))
    use_pi = bool(order and order.pi_no and doc_type in ("pi", "ci", "pl"))
    owner = db.get(User, x.owner_id) if x.owner_id else None
    day = x.quote_date if doc_type == "quotation" else order.pi_date if use_pi and doc_type == "pi" else today_kst()

    def total(key):  # 하나라도 모르면 합계를 찍지 않는다 (일부만 더한 값은 틀린 숫자)
        vals = [k[key] for k in info["packing"]]
        return sum(vals) if vals and all(v is not None for v in vals) else None

    return {
        "doc_type": doc_type, "lang": lang, "currency": x.currency, "no": order.pi_no if use_pi else x.quote_no, "date": str(day),
        "to": c.legal_name or c.name, "to_address": c.address, "attn": o["contact_name"] or c.contact_name,
        "to_tel": ((x.contact.phone or x.contact.mobile) if x.contact else None) or c.phone, "to_email": o["contact_email"] or c.email,
        "owner": owner.name if owner else None, "owner_email": owner.email if owner else None,
        # 할인한 줄은 할인 후 단가로 (서류에는 할인율을 찍지 않는다). 금액은 견적 금액 그대로
        "lines": [{"code": l["material"]["code"] or "", "name": l["material"]["name"], "spec": l["material"]["spec"], "unit": l["material"]["unit"],
                   "quantity": l["quantity"], "price": l["unit_price"] * (100 - l["discount_pct"]) / 100, "amount": l["amount"], "note": l["note"],
                   **{f: pk[l["id"]][f] for f in ("net_weight", "gross_weight", "dimensions", "boxes")}} for l in o["lines"]],
        "subtotal": o["subtotal"], "tax": o["tax"], "tax_rate": o["tax_rate"], "total": o["total"],
        "net_total": total("net_weight"), "gross_total": total("gross_weight"), "box_total": total("boxes"),
        "payment": x.payment_terms, "price_terms": info["price_terms"], "delivery": x.delivery_terms, "warranty": info["warranty_terms"],
        "packing": info["packing_terms"],
    }


def file_name(x: SalesQuote, doc_type: str, lang: str) -> str:
    title = re.sub(r"\s", "", TITLES[doc_type][lang])
    base = f"{config.COMPANY_SHORT}_{title}_{x.quote_no}_{x.customer.name[:80]}_{lang.upper()}"
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", base).strip() + ".pdf"


@router.get("/quotes/{qid}/documents/{doc_type}")
def preview(qid: int, doc_type: str, lang: str = "en", db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """PDF 보기 (발행 기록을 남기지 않음)."""
    _check(doc_type, lang)
    x = _get_quote(db, qid)
    return Response(export_pdf(doc_data(db, x, doc_type, lang)), media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename*=UTF-8''{urlquote(file_name(x, doc_type, lang))}"})


@router.post("/quotes/{qid}/documents/issue")
def issue(qid: int, data: IssueIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """발행 기록 남기기 (서류를 고객에게 보낼 때)."""
    _check(data.doc_type, data.lang)
    x = _get_quote(db, qid)
    r = SalesDocIssue(quote_id=x.id, doc_type=data.doc_type, lang=data.lang, recipient=_clean(data.recipient), note=_clean(data.note),
                      file_name=file_name(x, data.doc_type, data.lang)[:255], created_by=me.id)
    db.add(r)
    log_change(db, me, "sales_quote", x.id, "issue", None, {"doc": DOC_TYPES[data.doc_type], "lang": data.lang, "recipient": r.recipient})
    db.commit()
    return info_out(db, x)


@router.get("/cost")
def suggest_cost(material_id: int, currency: str = "KRW", db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    """가장 최근 견적에 적은 같은 제품·같은 통화의 원가 (없으면 null)."""
    r = db.execute(select(SalesQuoteLine.cost_price, SalesQuote.quote_no, SalesQuote.quote_date).join(SalesQuote, SalesQuote.id == SalesQuoteLine.quote_id)
                   .where(SalesQuoteLine.material_id == material_id, SalesQuote.currency == _cur(currency), SalesQuoteLine.cost_price.is_not(None))
                   .order_by(SalesQuote.quote_date.desc(), SalesQuote.id.desc()).limit(1)).first()
    return {"cost_price": float(r[0]), "quote_no": r[1], "quote_date": r[2]} if r else None
