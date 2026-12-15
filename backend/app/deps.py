from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .security import decode_token

_bearer = HTTPBearer(auto_error=False)

# 기능별 권한표. 요구사항서 5장 "부서별 역할과 권한" 기준 (자재·BOM은 개발/생산이 선 등록, 나머지는 조회).
PERMISSIONS = {
    # main 과 같은 이름·같은 역할 (이 저장소가 쓰는 것만). sales.access 는 아래 주의 참고
    # 영업·경영지원 흐름(docs/12)을 보는 회계·생산·구매도 이 사이트에 들어온다 — 보이는 메뉴는 '수주 진행 현황' 뿐.
    # main 에서는 mfg.access 가 있으므로 합칠 때 sales.access 를 넓힐지 M.MFG 메뉴에 넣을지 정한다 (MERGE_NOTES 2번)
    "sales.access": {"admin", "sales", "accounting", "production", "purchase"},
    "sales.read": {"admin", "sales"},
    "sales.write": {"admin", "sales"},
    "order.read": {"admin", "production", "purchase", "accounting", "sales"},
    "sales.manage": {"admin"},  # 영업 목표·견적 할인 승인
    "material.write": {"admin", "production"},  # 시험용 제품 등록 (main 은 자재코드 화면)
    "user.manage": {"admin"},
    "log.read": {"admin", "accounting"},
    "customer.read": {"admin", "production", "purchase", "accounting"},
    "customer.write": {"admin", "purchase", "accounting"},
    "mo.read": {"admin", "production", "purchase", "accounting"},
    "mo.write": {"admin", "production"},
    # [추가] 영업·경영지원 흐름 (docs/12)
    "deal.read": {"admin", "sales", "accounting", "production", "purchase"},
    "deal.write": {"admin", "sales"},  # PI 발행·결제조건
    "deal.ship": {"admin", "accounting"},  # 선적 완료
    "deal.paid": {"admin", "accounting"},  # 입금 확인
}


def get_current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    user_id = decode_token(cred.credentials) if cred else None
    user = db.get(User, user_id) if user_id else None
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "로그인이 필요합니다.")
    return user


def require(permission: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in PERMISSIONS[permission]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "권한이 없습니다.")
        return user

    return checker


SALES_OWNER_ROLES = {"sales"}  # M.SALES 담당자가 될 수 있는 역할 (관리자는 영업 담당이 아님)


def permissions_for(role: str) -> list[str]:
    return sorted(p for p, roles in PERMISSIONS.items() if role in roles)


def is_executive(user: User) -> bool:
    """직급이 임원인 사용자 (결재 승인권자)."""
    return (user.position or "staff") == "executive"
