from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- 인증 / 사용자 ----------
class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(ORM):
    id: int
    username: str
    name: str
    department: str | None
    email: str | None = None
    role: str
    position: str | None = "staff"  # 직급: staff 직원 | executive 임원
    is_active: bool
    last_login_at: datetime | None = None


class MeOut(UserOut):
    permissions: list[str]
    idle_minutes: int = 30  # 이 시간 동안 사용이 없으면 화면 잠금 (자동 로그아웃)


class SessionSettings(BaseModel):
    idle_minutes: int = Field(ge=5, le=480)


class TokenOut(BaseModel):
    access_token: str
    user: MeOut


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    name: str = Field(min_length=1, max_length=50)
    department: str | None = None
    email: str | None = Field(default=None, max_length=200)
    role: str
    position: str = "staff"
    password: str = Field(min_length=8)


class UserUpdate(BaseModel):
    name: str | None = None
    department: str | None = None
    email: str | None = Field(default=None, max_length=200)  # "" 이면 지움
    role: str | None = None
    position: str | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class ChangeLogOut(ORM):
    id: int
    entity: str
    entity_id: int
    action: str
    before: str | None
    after: str | None
    reason: str | None
    user_name: str | None
    created_at: datetime
