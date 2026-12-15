"""제품(자재) 등록 — 시험용 최소 기능. 합치면 main 의 자재코드 화면(/api/materials)이 대신한다 (주소·입력 이름이 같다)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import log_change
from ..database import get_db
from ..deps import require
from ..models import MATERIAL_TYPES, Material, User
from ..numbering import next_no

router = APIRouter(prefix="/materials", tags=["제품(자재)"])


class MaterialIn(BaseModel):
    material_type: str = "FG"
    name: str = Field(min_length=1, max_length=200)
    spec: str | None = Field(default=None, max_length=200)
    unit: str = Field(default="EA", min_length=1, max_length=20)


def dup_key(name: str, spec: str | None) -> str:
    return "".join(f"{name}|{spec or ''}".lower().split())[:400]


@router.post("")
def create_material(data: MaterialIn, db: Session = Depends(get_db), me: User = Depends(require("material.write"))):
    if data.material_type not in MATERIAL_TYPES:
        raise HTTPException(400, "품목 유형을 확인하세요.")
    name, spec = data.name.strip(), (data.spec or "").strip() or None
    key = dup_key(name, spec)
    if db.scalar(select(Material).where(Material.dup_key == key)):
        raise HTTPException(409, "같은 품명·규격의 자재가 이미 있습니다.")
    m = Material(code=next_no(db, data.material_type, 6), name=name, spec=spec, unit=data.unit.strip(), material_type=data.material_type,
                 dup_key=key, created_by=me.id)
    db.add(m)
    db.flush()
    log_change(db, me, "material", m.id, "create", None, {"code": m.code, "name": m.name, "spec": m.spec})
    db.commit()
    return {"id": m.id, "code": m.code, "name": m.name, "spec": m.spec, "unit": m.unit, "material_type": m.material_type}
