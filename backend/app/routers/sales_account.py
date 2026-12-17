"""M.SALES 추가: Salesforce 처럼 쓰는 계정 상세 — 편집·삭제·팔로우·노트·중복 찾기·백업에만 있는 예전 파일 목록."""
import json
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .. import targets
from ..audit import log_change
from ..clock import now_utc
from ..database import get_db
from ..deletion import hard_delete
from ..deps import require
from ..models import (TARGET_TYPES, Customer, SalesAccount, SalesActivity, SalesCase, SalesContact, SalesEvent, SalesFile, SalesFollow, SalesforceImport,
                      SalesLead, SalesNote, SalesOpportunity, SalesOrder, SalesPayment, SalesPrice, SalesProject, SalesQuote, SalesRecentView, User)
from .customers import CustomerIn, _apply as apply_customer, to_out as customer_out
from .sales import ProfileIn, _apply_profile, _clean, _customer, _names, _profile_out

router = APIRouter(prefix="/sales", tags=["계정 상세"])

# 영업이 계정 화면에서 고칠 수 있는 고객 기본정보. 결제조건·서류 설정은 계속 M.MFG 고객 화면에서만 고친다
EDITABLE = ("name", "is_foreign", "legal_name", "biz_no", "ceo", "biz_type", "biz_item", "address", "country", "phone", "email", "currency")


# ---------- 상세에 덧붙이는 정보 ----------
def norm_name(v: str | None) -> str:
    """업체명 비교용: 주식회사·Co., Ltd. 같은 말과 띄어쓰기·부호를 뺀다."""
    n = re.sub(r"\(주\)|㈜|주식회사|\(유\)|유한회사", "", (v or "").lower())
    n = re.sub(r"\b(co|ltd|limited|inc|incorporated|corp|corporation|llc|gmbh)\b\.?", "", n)
    return re.sub(r"[\W_]+", "", n)


def digits(v: str | None) -> str:
    return re.sub(r"\D", "", v or "")


def duplicates(db: Session, c: Customer) -> list[dict]:
    """같은 업체로 보이는 다른 계정: 이름(정리한 것)·사업자번호·전화 가운데 하나라도 같으면."""
    name, biz, tel = norm_name(c.name), digits(c.biz_no), digits(c.phone)
    out = []
    for x in db.execute(select(Customer.id, Customer.name, Customer.biz_no, Customer.phone).where(Customer.id != c.id).order_by(Customer.name)):
        why = [label for label, same in (("업체명", name and norm_name(x.name) == name), ("사업자번호", biz and digits(x.biz_no) == biz),
                                         ("전화", len(tel) >= 8 and digits(x.phone) == tel)) if same]
        if why:
            out.append({"id": x.id, "name": x.name, "why": why})
    return out


def _sf_docs(db: Session, cid: int) -> tuple[list[dict], list[dict]]:
    """Salesforce 백업에 목록만 있는 파일과, 앞부분만 있는 노트. 원본은 없으므로 보기만 한다."""
    I = SalesforceImport
    files, notes, seen = [], [], set()
    for iid, owner, raw in db.execute(select(I.id, I.sf_owner_name, I.raw).where(I.sf_object == "ContentDocumentLink", I.erp_table == "customers", I.erp_id == cid)):
        r = json.loads(raw or "{}")
        if r.get("ContentDocumentId") in seen:  # 합친 계정 양쪽에 붙어 있던 같은 파일
            continue
        seen.add(r.get("ContentDocumentId"))
        base = {"id": f"sf{iid}", "from_sf": True, "by": owner, "created_at": r["CreatedDate"][:19].replace(" ", "T") + "+00:00"}
        if r.get("FileType") == "SNOTE":
            notes.append(base | {"title": r.get("Title") or "(제목 없음)", "body": r.get("TextPreview") or "", "updated_at": None, "can_edit": False})
        else:
            files.append(base | {"file_name": r.get("PathOnClient") or r.get("Title") or "파일", "size": int(r.get("ContentSize") or 0), "viewable": False})
    return files, notes


def note_out(n: SalesNote, names: dict, me: User) -> dict:
    return {"id": n.id, "title": n.title, "body": n.body, "by": names.get(n.created_by), "created_at": n.created_at, "updated_at": n.updated_at,
            "from_sf": False, "can_edit": me.role == "admin" or n.created_by == me.id}


def detail_extra(db: Session, c: Customer, me: User) -> dict:
    F, I = SalesFollow, SalesforceImport
    mine = db.scalars(select(SalesNote).where(SalesNote.target_type == "account", SalesNote.target_id == c.id)).all()
    names = _names(db, [n.created_by for n in mine])
    files, sf_notes = _sf_docs(db, c.id)
    followers = set(db.scalars(select(F.user_id).where(F.entity == "account", F.entity_id == c.id)))
    raw = json.loads(db.scalar(select(I.raw).where(I.sf_object == "Account", I.erp_table == "customers", I.erp_id == c.id, I.result == "imported").limit(1)) or "{}")
    ship = [" ".join(x for x in (raw.get("ShippingStreet"), raw.get("ShippingCity"), raw.get("ShippingState"), raw.get("ShippingPostalCode")) if x), raw.get("ShippingCountry")]
    key = lambda x: x["created_at"] if isinstance(x["created_at"], str) else x["created_at"].isoformat()  # noqa: E731
    return {"duplicates": duplicates(db, c), "following": me.id in followers, "follower_count": len(followers),
            "notes": sorted([note_out(n, names, me) for n in mine] + sf_notes, key=key, reverse=True),
            "sf_files": sorted(files, key=key, reverse=True), "shipping_address": "\n".join(x for x in ship if x) or None}


# ---------- 편집·삭제 ----------
class AccountEdit(BaseModel):
    customer: CustomerIn
    profile: ProfileIn


@router.put("/accounts/{cid}")
def update_account(cid: int, data: AccountEdit, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """고객 기본정보 + 영업정보를 한 번에. 보내지 않은 칸과 EDITABLE 이 아닌 칸(결제조건 등)은 그대로 둔다."""
    c = _customer(db, cid)
    before = customer_out(c)
    sent = {k: v for k, v in data.customer.model_dump(exclude_unset=True).items() if k in EDITABLE}
    apply_customer(db, c, CustomerIn.model_construct(**{f: getattr(c, f) for f in CustomerIn.model_fields} | sent))
    if customer_out(c) != before:
        log_change(db, me, "customer", cid, "update", before, customer_out(c), reason="M.SALES 계정 편집")
    p = db.get(SalesAccount, cid)
    old = _profile_out(p) if p else None
    if not p:
        p = SalesAccount(customer_id=cid)
        db.add(p)
    _apply_profile(db, p, data.profile)
    if _profile_out(p) != old:
        log_change(db, me, "sales_account", cid, "update" if old else "create", old, _profile_out(p))
    db.commit()
    return {"id": cid}


LINKED = ((SalesOpportunity, "기회"), (SalesContact, "연락처"), (SalesActivity, "활동"), (SalesQuote, "견적"), (SalesOrder, "수주"), (SalesCase, "VOC"),
          (SalesProject, "프로젝트"), (SalesEvent, "일정"), (SalesPrice, "단가"), (SalesPayment, "입금"))


@router.delete("/accounts/{cid}")
def delete_account(cid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    """연결된 자료가 하나도 없는 계정만 지운다 (ERP 고객과 같은 행이라 함께 지워진다)."""
    c = _customer(db, cid)
    n = lambda stmt: db.scalar(select(func.count()).select_from(stmt.subquery()))  # noqa: E731
    used = [(label, n(select(m.id).where(m.customer_id == cid))) for m, label in LINKED]
    used += [("전환한 리드", n(select(SalesLead.id).where(SalesLead.converted_customer_id == cid))),
             ("파일", n(select(SalesFile.id).where(SalesFile.target_type == "account", SalesFile.target_id == cid))),
             ("노트", n(select(SalesNote.id).where(SalesNote.target_type == "account", SalesNote.target_id == cid)))]
    if any(k for _, k in used):
        raise HTTPException(409, f"연결된 자료가 있어 삭제할 수 없습니다: {', '.join(f'{label} {k}건' for label, k in used if k)}")
    db.execute(delete(SalesRecentView).where(SalesRecentView.entity == "account", SalesRecentView.entity_id == cid))
    I = SalesforceImport  # 나중에 같은 번호를 쓰는 새 계정에 예전 이관 기록이 붙지 않게 끊는다
    db.execute(update(I).where(I.erp_table == "customers", I.erp_id == cid).values(erp_id=None, result="excluded", reason="이관 뒤 화면에서 삭제함"))
    hard_delete(db, me, c, "customer", customer_out(c) | {"profile": _profile_out(db.get(SalesAccount, cid))})
    return {"ok": True}


# ---------- 팔로우 ----------
@router.post("/accounts/{cid}/follow")
def follow(cid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    _customer(db, cid)
    if not db.scalar(select(SalesFollow.id).where(SalesFollow.user_id == me.id, SalesFollow.entity == "account", SalesFollow.entity_id == cid)):
        db.add(SalesFollow(user_id=me.id, entity="account", entity_id=cid))
        db.commit()
    return {"following": True}


@router.delete("/accounts/{cid}/follow")
def unfollow(cid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.read"))):
    db.execute(delete(SalesFollow).where(SalesFollow.user_id == me.id, SalesFollow.entity == "account", SalesFollow.entity_id == cid))
    db.commit()
    return {"following": False}


# ---------- 노트 ----------
class NoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str | None = Field(default=None, max_length=20000)


def _apply_note(n: SalesNote, data: NoteIn) -> None:
    n.title, n.body = data.title.strip(), _clean(data.body) or ""
    if not n.title:
        raise HTTPException(400, "제목을 입력하세요.")


def _note(db: Session, me: User, nid: int) -> SalesNote:
    n = db.get(SalesNote, nid)
    if not n:
        raise HTTPException(404, "노트를 찾을 수 없습니다.")
    if n.created_by != me.id and me.role != "admin":
        raise HTTPException(403, "내가 쓴 노트만 고치거나 지울 수 있습니다.")
    return n


@router.post("/notes/{target_type}/{target_id}")
def add_note(target_type: str, target_id: int, data: NoteIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    if target_type not in TARGET_TYPES:
        raise HTTPException(400, "자료 종류를 확인하세요.")
    targets.get_target(db, target_type, target_id)
    n = SalesNote(target_type=target_type, target_id=target_id, created_by=me.id)
    _apply_note(n, data)
    db.add(n)
    db.flush()
    log_change(db, me, "sales_note", n.id, "create", None, {"target": f"{target_type}:{target_id}", "title": n.title, "body": n.body})
    db.commit()
    return note_out(n, {me.id: me.name}, me)


@router.put("/note/{nid}")
def update_note(nid: int, data: NoteIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    n = _note(db, me, nid)
    before = {"title": n.title, "body": n.body}
    _apply_note(n, data)
    n.updated_at = now_utc()
    log_change(db, me, "sales_note", n.id, "update", before, {"title": n.title, "body": n.body})
    db.commit()
    return note_out(n, _names(db, [n.created_by]), me)


@router.delete("/note/{nid}")
def delete_note(nid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    n = _note(db, me, nid)
    hard_delete(db, me, n, "sales_note", {"target": f"{n.target_type}:{n.target_id}", "title": n.title, "body": n.body})
    return {"ok": True}
