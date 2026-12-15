"""M.SALES 추가: 첨부파일 (거래처·리드·영업기회·견적·수주·문의·프로젝트·제품). 파일은 storage.py (로컬 폴더 또는 S3)."""
import base64
import binascii
import re
import secrets
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config, targets
from ..audit import log_change
from ..database import get_db
from ..deps import require
from ..models import TARGET_TYPES, SalesFile, User
from ..storage import file_response

router = APIRouter(prefix="/sales", tags=["영업 첨부파일"])
MAX_MB = 20
# 실행 파일은 받지 않는다. 내려줄 때는 늘 '첨부'로 보내 브라우저가 열어 실행하지 않게 한다 (PDF·그림만 화면에서 열기 허용)
BLOCKED = {".exe", ".bat", ".cmd", ".com", ".scr", ".js", ".vbs", ".ps1", ".msi", ".jar", ".lnk", ".hta"}
INLINE = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


class UploadIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    content_b64: str


def _ext(name: str) -> str:
    m = re.search(r"\.[A-Za-z0-9]{1,10}$", name)
    return m.group(0).lower() if m else ""


def file_out(f: SalesFile, names: dict) -> dict:
    return {"id": f.id, "file_name": f.file_name, "size": f.size, "mime": f.mime, "created_at": f.created_at, "by": names.get(f.created_by),
            "viewable": _ext(f.file_name) in INLINE}


def _type(t: str) -> None:
    if t not in TARGET_TYPES:
        raise HTTPException(400, "자료 종류를 확인하세요.")


@router.get("/files/{target_type}/{target_id}")
def list_files(target_type: str, target_id: int, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    _type(target_type)
    rows = db.scalars(select(SalesFile).where(SalesFile.target_type == target_type, SalesFile.target_id == target_id)
                      .order_by(SalesFile.id.desc())).all()
    names = dict(db.execute(select(User.id, User.name)).all())
    return [file_out(f, names) for f in rows]


@router.post("/files/{target_type}/{target_id}")
def upload(target_type: str, target_id: int, data: UploadIn, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    _type(target_type)
    targets.get_target(db, target_type, target_id)
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", data.name).strip() or "파일"
    ext = _ext(name)
    if ext in BLOCKED:
        raise HTTPException(400, f"{ext} 파일은 올릴 수 없습니다.")
    if len(data.content_b64) > MAX_MB * 1024 * 1024 * 4 // 3 + 100:
        raise HTTPException(400, f"파일은 {MAX_MB}MB 까지 올릴 수 있습니다.")
    try:
        raw = base64.b64decode(data.content_b64.split(",")[-1], validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "파일을 읽을 수 없습니다.")
    if not raw:
        raise HTTPException(400, "빈 파일입니다.")
    # 저장 이름은 서버가 정한다 (원래 이름은 DB 에만) — 긴 이름·한글·이모지 이름에서도 안전
    rel = f"sales_files/{target_type}/{target_id}/{secrets.token_hex(12)}{ext}"
    path = config.FILES_DIR / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    f = SalesFile(target_type=target_type, target_id=target_id, file=rel, file_name=name, mime=INLINE.get(ext, "application/octet-stream"),
                  size=len(raw), created_by=me.id)
    db.add(f)
    db.flush()
    log_change(db, me, "sales_file", f.id, "create", None, {"target": f"{target_type}:{target_id}", "file_name": name, "size": len(raw)})
    db.commit()
    return file_out(f, {me.id: me.name})


def _get(db: Session, fid: int) -> SalesFile:
    f = db.get(SalesFile, fid)
    if not f:
        raise HTTPException(404, "첨부파일을 찾을 수 없습니다.")
    return f


@router.get("/file/{fid}")
def download(fid: int, inline: bool = False, db: Session = Depends(get_db), _: User = Depends(require("sales.read"))):
    f = _get(db, fid)
    path = config.FILES_DIR / f.file
    if not path.exists():
        raise HTTPException(404, "보관된 파일이 없습니다. 관리자에게 알려 주세요.")
    show = inline and _ext(f.file_name) in INLINE
    return file_response(path, media_type=INLINE[_ext(f.file_name)] if show else "application/octet-stream", headers={
        "Content-Disposition": f"{'inline' if show else 'attachment'}; filename*=UTF-8''{quote(f.file_name)}", "X-Content-Type-Options": "nosniff"})


@router.delete("/file/{fid}")
def remove(fid: int, db: Session = Depends(get_db), me: User = Depends(require("sales.write"))):
    f = _get(db, fid)
    path = config.FILES_DIR / f.file
    log_change(db, me, "sales_file", f.id, "delete", {"target": f"{f.target_type}:{f.target_id}", "file_name": f.file_name}, None)
    db.delete(f)
    db.commit()
    path.unlink(missing_ok=True)
    return {"ok": True}
