"""M.SALES 표. main(mmfg-erp) 과 같은 이름·같은 칸을 쓴다 (docs/11 1번).

- 앞부분(users ~ production_orders)은 main 에 이미 있는 M.MFG 표 중 M.SALES 가 쓰는 것만 옮긴 것이다. 합칠 때는 main 것을 쓴다.
- 가운데(M.SALES)는 main 의 sales_* 표 그대로다. 더한 칸은 '[추가]' 로 표시했다.
- 끝부분(추가한 표)은 main 에 없다. 이유는 MERGE_NOTES.md 2번.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .clock import UtcDateTime, now_utc
from .database import Base
ROLES = {
    "admin": "관리자",
    "production": "개발/생산",
    "purchase": "구매/자재",
    "accounting": "회계",
    "sales": "영업",  # 영업 전용 M.SALES 만 사용 (M.MFG 화면·자료는 못 봄)
}
POSITIONS = {"staff": "직원", "executive": "임원"}

# 품목 유형과 자재코드 접두어 (임시 규칙: 접두어-6자리 순번)
MATERIAL_TYPES = {
    "RM": "원자재",
    "SF": "반제품",
    "FG": "완제품",
    "SV": "용역",  # 라이팅비·재작업비 등. 발주·입고·매입마감은 하지만 재고에는 잡지 않는다
}
NON_STOCK_TYPES = ("SV",)


CURRENCIES = ["KRW", "USD", "EUR", "JPY", "CNY"]


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(50))
    department: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(200))  # 발주서 메일 회신·참조용
    role: Mapped[str] = mapped_column(String(20))
    position: Mapped[str | None] = mapped_column(String(20), default="staff")  # 직급: staff 직원 | executive 임원 (임원은 결재 승인)
    signature: Mapped[str | None] = mapped_column(String(200))  # 서명 그림 (FILES_DIR/signature/ 아래 PNG)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    last_login_at: Mapped[datetime | None] = mapped_column(UtcDateTime)  # 마지막 로그인 (잠금 화면에서 다시 로그인 포함)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 연속 로그인 실패 횟수
    locked_until: Mapped[datetime | None] = mapped_column(UtcDateTime)  # 로그인 실패가 많아 이 시각까지 로그인 막힘
    sales_digest: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # M.SALES 아침 요약 메일 받기


class CodeSequence(Base):
    """자재코드 자동채번용 접두어별 마지막 번호."""
    __tablename__ = "code_sequences"

    prefix: Mapped[str] = mapped_column(String(30), primary_key=True)
    last_no: Mapped[int] = mapped_column(Integer, default=0)


class Customer(Base):
    """고객(매출처): 판매 출고의 상대. 해외면 Commercial Invoice·Packing List, 국내면 세금계산서 기초자료를 만든다."""
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, index=True)  # 출고 '장소/업체'에 쓰는 이름
    is_foreign: Mapped[bool] = mapped_column(Boolean, default=False)
    legal_name: Mapped[str | None] = mapped_column(String(300))  # 정식 상호 (서류에 찍힘. 비우면 name)
    biz_no: Mapped[str | None] = mapped_column(String(20))  # 국내: 사업자등록번호
    ceo: Mapped[str | None] = mapped_column(String(100))
    biz_type: Mapped[str | None] = mapped_column(String(100))  # 업태
    biz_item: Mapped[str | None] = mapped_column(String(100))  # 종목
    address: Mapped[str | None] = mapped_column(String(500))
    country: Mapped[str | None] = mapped_column(String(100))  # 해외
    contact_name: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(200))  # 세금계산서·서류 받는 메일
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    payment_terms: Mapped[str | None] = mapped_column(String(200))
    incoterms: Mapped[str | None] = mapped_column(String(50))  # 해외: FOB·CIF·DAP 등
    pl_merge_weight: Mapped[bool] = mapped_column(Boolean, default=False)  # PL 중량(N.W·G.W) 칸을 품목 전체로 합침
    cipl_list: Mapped[bool] = mapped_column(Boolean, default=False)  # CI·PL 엑셀에 LIST 시트(면장용) 추가
    broker_list: Mapped[bool] = mapped_column(Boolean, default=True)  # 관세사 메일 첨부에 LIST 시트 넣기
    note: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str | None] = mapped_column(String(30), unique=True, index=True)  # 비어 있으면 '코드 미지정'
    name: Mapped[str] = mapped_column(String(200))
    spec: Mapped[str | None] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(100), index=True)  # SPEC (RESISTOR, CAP,MLCC 등 분류)
    material_type: Mapped[str] = mapped_column(String(2))
    unit: Mapped[str] = mapped_column(String(20))
    division: Mapped[str | None] = mapped_column(String(50))  # 사업부
    origin: Mapped[str | None] = mapped_column(String(50))  # 원산지 (수출 CI의 C/O 기본값)
    maker: Mapped[str | None] = mapped_column(String(100))  # 제조사
    wafer_origin: Mapped[str | None] = mapped_column(String(50))  # 웨이퍼 제조국 (IC, 수출 LIST)
    process_origin: Mapped[str | None] = mapped_column(String(50))  # 실제 조립·포장 공정국 (DIODE·TR·LED 등, 수출 LIST)
    safety_stock: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))  # 이하이면 재고부족 경고
    lead_time: Mapped[str | None] = mapped_column(String(50))  # 납기 (예: 4주, 30일) — 구매 계획 납기의 기본값
    mpq: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))  # MPQ 최소 포장 수량 (릴 등) — 구매 계획 부족분을 이 배수로 올림
    note: Mapped[str | None] = mapped_column(Text)
    # 중복검사용 정규화 키 (품명+규격, 공백/대소문자 무시)
    dup_key: Mapped[str] = mapped_column(String(400), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc, onupdate=now_utc)

    @property
    def ref(self) -> str:
        """메시지·이력 표시용: 코드가 없으면 품명."""
        return self.code or f"(코드미지정) {self.name}"

    @property
    def sort_key(self) -> tuple:
        return (self.code is None, self.code or "", self.name)


class ChangeLog(Base):
    """수정 전후 값, 처리자, 일시, 사유를 남기는 공통 이력."""
    __tablename__ = "change_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity: Mapped[str] = mapped_column(String(50), index=True)
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(30))
    before: Mapped[str | None] = mapped_column(Text)  # JSON
    after: Mapped[str | None] = mapped_column(Text)  # JSON
    reason: Mapped[str | None] = mapped_column(String(500))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc, index=True)

    user: Mapped[User | None] = relationship()


class AppSetting(Base):
    """회사 공통 설정 (키 → JSON 문자열). 예: customs_broker = 관세사 사무실·메일."""
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=now_utc, onupdate=now_utc)


MO_STATUS = {"approved": "지시확정", "completed": "생산완료", "cancelled": "취소"}


class ProductionOrder(Base):
    """생산지시. main 에 이미 있는 표의 일부 칸만 옮긴 것 (BOM·창고·투입 품목 없음). 합칠 때는 main 표에 sales_order_id 만 더한다."""
    __tablename__ = "production_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit: Mapped[str] = mapped_column(String(20))
    planned_start: Mapped[date] = mapped_column(Date, index=True)
    planned_end: Mapped[date | None] = mapped_column(Date)
    spec_note: Mapped[str | None] = mapped_column(Text)  # 사양서 (내용 또는 문서 위치)
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="approved", index=True)  # MO_STATUS
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    sales_order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), index=True)  # [추가] 어느 수주를 만드는 지시인지

    material: Mapped[Material] = relationship()


# ---------- M.SALES (영업관리) ----------
# 영업기회 단계: (이름, 기본 확률%). 순서대로 진행, won/lost 는 종료 단계
OPP_STAGES = {
    "prospecting": ("발굴", 10),
    "proposal": ("제안", 30),
    "quote": ("견적", 50),
    "negotiation": ("협상", 75),
    "won": ("수주", 100),
    "lost": ("실주", 0),
}
OPP_CLOSED = ("won", "lost")
ACTIVITY_KINDS = {"call": "통화", "meeting": "미팅", "email": "메일", "note": "메모", "task": "할 일"}
ACCOUNT_TYPES = {"prospect": "잠재고객", "customer": "고객", "partner": "협력사"}
ACCOUNT_RATINGS = {"hot": "상", "warm": "중", "cold": "하"}


class SalesAccount(Base):
    """거래처(고객 customers)의 영업 정보: 담당 영업·업종·등급 등. 고객 기본정보는 M.MFG 고객 화면에서 관리."""
    __tablename__ = "sales_accounts"

    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)  # 담당 영업
    account_type: Mapped[str | None] = mapped_column(String(20))  # ACCOUNT_TYPES
    rating: Mapped[str | None] = mapped_column(String(20))  # ACCOUNT_RATINGS
    industry: Mapped[str | None] = mapped_column(String(100))
    website: Mapped[str | None] = mapped_column(String(200))
    employees: Mapped[int | None] = mapped_column(Integer)
    annual_revenue: Mapped[Decimal | None] = mapped_column(Numeric(18, 0))  # 연매출 (원)
    payment_days: Mapped[int | None] = mapped_column(Integer)  # 결제 기일: 출고 후 며칠 안에 받나 (비우면 결제조건의 'N일' 또는 기본값)
    description: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class SalesContact(Base):
    """연락처: 거래처의 담당자."""
    __tablename__ = "sales_contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str | None] = mapped_column(String(100))  # 직책
    department: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(50))
    mobile: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(200))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)  # 주 담당자
    note: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)

    customer: Mapped[Customer] = relationship()


class SalesOpportunity(Base):
    """영업기회: 거래처와 진행 중인 건. 단계(OPP_STAGES)·예상 금액·마감 예정일."""
    __tablename__ = "sales_opportunities"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("sales_contacts.id"))
    stage: Mapped[str] = mapped_column(String(20), index=True, default="prospecting")
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    probability: Mapped[int] = mapped_column(Integer, default=10)  # %
    close_date: Mapped[date] = mapped_column(Date, index=True)  # 마감 예정일 (종료되면 실제 종료일)
    source: Mapped[str | None] = mapped_column(String(50))  # 경로: 소개·전시회·웹 등
    next_step: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    lost_reason: Mapped[str | None] = mapped_column(String(300))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    customer: Mapped[Customer] = relationship()
    contact: Mapped[SalesContact | None] = relationship()
    lines: Mapped[list["SalesOpportunityLine"]] = relationship(order_by="SalesOpportunityLine.seq", cascade="all, delete-orphan")


class SalesOpportunityLine(Base):
    """영업기회 제품 품목: 어떤 제품을 몇 개·얼마에 팔려는지. 품목이 있으면 영업기회 금액 = 품목 금액 합계."""
    __tablename__ = "sales_opportunity_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("sales_opportunities.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(24, 6), default=0)
    note: Mapped[str | None] = mapped_column(String(200))

    material: Mapped["Material"] = relationship()


class SalesActivity(Base):
    """활동: 통화·미팅·메일·메모·할 일. 거래처·연락처·영업기회에 붙는다."""
    __tablename__ = "sales_activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # ACTIVITY_KINDS
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    activity_date: Mapped[date] = mapped_column(Date, index=True)  # 한 날 (할 일은 마감일)
    is_done: Mapped[bool] = mapped_column(Boolean, default=True)  # 할 일만 미완료로 시작
    done_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("sales_contacts.id"), index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("sales_opportunities.id"), index=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("sales_leads.id"), index=True)  # 리드 (전환하면 거래처·연락처도 채움)
    case_id: Mapped[int | None] = mapped_column(ForeignKey("sales_cases.id"), index=True)  # 고객 문의 (4단계)
    email_to: Mapped[str | None] = mapped_column(String(500))  # 메일: 받는 사람 (M.SALES 에서 보낸 메일 기록)
    email_cc: Mapped[str | None] = mapped_column(String(500))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)


# ---------- M.SALES 3단계: 리드·목표 ----------
LEAD_STATUS = {"new": "신규", "working": "접촉중", "qualified": "적격", "unqualified": "부적격", "converted": "전환"}


class SalesLead(Base):
    """리드(잠재고객): 아직 거래처가 아닌 문의·명함·전시회 방문자. 적격이면 거래처·연락처·영업기회로 전환."""
    __tablename__ = "sales_leads"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))  # 사람 이름
    company: Mapped[str] = mapped_column(String(200), index=True)
    title: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(50))
    mobile: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str | None] = mapped_column(String(50))  # 경로
    industry: Mapped[str | None] = mapped_column(String(100))
    rating: Mapped[str | None] = mapped_column(String(20))  # ACCOUNT_RATINGS
    is_foreign: Mapped[bool] = mapped_column(Boolean, default=False)
    country: Mapped[str | None] = mapped_column(String(100))  # 국가 (countries.normalize 로 한 이름: 미국·일본 …)
    is_unread: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # 소유자가 아직 안 열어 봄
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)  # LEAD_STATUS
    description: Mapped[str | None] = mapped_column(Text)
    unqualified_reason: Mapped[str | None] = mapped_column(String(300))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    converted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    converted_customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    converted_contact_id: Mapped[int | None] = mapped_column(ForeignKey("sales_contacts.id"))
    converted_opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("sales_opportunities.id"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class SalesRecentView(Base):
    """사용자별 최근 조회 (목록의 '최근 조회 항목'). 같은 자료를 다시 열면 시각만 바뀐다."""
    __tablename__ = "sales_recent_views"
    __table_args__ = (UniqueConstraint("user_id", "entity", "entity_id", name="uq_sales_recent_view"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    entity: Mapped[str] = mapped_column(String(20))  # lead
    entity_id: Mapped[int] = mapped_column(Integer)
    viewed_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)


class SalesFollow(Base):
    """사용자가 팔로우하는 자료 (지금은 계정만). 팔로우한 계정의 글을 Chatter 에서 모아 본다."""
    __tablename__ = "sales_follows"
    __table_args__ = (UniqueConstraint("user_id", "entity", "entity_id", name="uq_sales_follow"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    entity: Mapped[str] = mapped_column(String(20))  # account
    entity_id: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)


class SalesNote(Base):
    """자료에 붙이는 노트 (제목+본문). 날짜별 활동 기록인 '메모' 활동과 다르다."""
    __tablename__ = "sales_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    target_type: Mapped[str] = mapped_column(String(20), index=True)  # TARGET_TYPES
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class SalesTarget(Base):
    """월 영업 목표 (수주 금액). owner_id 없으면 팀 전체 목표. 실적 = 그 달 수주한 영업기회 금액 (같은 통화)."""
    __tablename__ = "sales_targets"
    __table_args__ = (UniqueConstraint("owner_id", "year", "month", "currency", name="uq_sales_target"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    month: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


APPROVAL_STATUS = {"pending": "승인 대기", "approved": "승인", "rejected": "반려"}


# ---------- M.SALES 4단계: 고객 문의(케이스) ----------
CASE_TYPES = {"inquiry": "문의", "complaint": "불만·클레임", "request": "요청", "technical": "기술지원"}
CASE_PRIORITY = {"high": "높음", "medium": "보통", "low": "낮음"}
CASE_STATUS = {"new": "접수", "working": "처리중", "waiting": "고객 회신 대기", "closed": "종료"}
CASE_ORIGIN = {"phone": "전화", "email": "메일", "visit": "방문", "web": "웹", "other": "기타"}


class SalesCase(Base):
    """고객 문의·불만·요청. 접수 → 처리중 → (고객 회신 대기) → 종료(처리 결과 필수)."""
    __tablename__ = "sales_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_no: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("sales_contacts.id"))
    subject: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    case_type: Mapped[str] = mapped_column(String(20), default="inquiry")  # CASE_TYPES
    priority: Mapped[str] = mapped_column(String(20), default="medium")  # CASE_PRIORITY
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)  # CASE_STATUS
    origin: Mapped[str | None] = mapped_column(String(20))  # CASE_ORIGIN
    material_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id"))  # 관련 제품
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"))  # 관련 수주
    due_date: Mapped[date | None] = mapped_column(Date)  # 처리 기한
    resolution: Mapped[str | None] = mapped_column(Text)  # 처리 결과
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    customer: Mapped[Customer] = relationship()
    contact: Mapped[SalesContact | None] = relationship()
    material: Mapped["Material | None"] = relationship()


# ---------- M.SALES 2단계: 가격표·견적·수주 ----------
QUOTE_STATUS = {"draft": "작성중", "sent": "발송", "accepted": "수주", "rejected": "거절"}
ORDER_STATUS = {"open": "진행", "closed": "완료", "cancelled": "취소"}


class SalesPrice(Base):
    """가격표: 제품(자재) 판매 단가. customer_id 가 있으면 그 거래처 특별 단가. 적용일(valid_from)이 가장 늦은 것이 현재 단가."""
    __tablename__ = "sales_prices"

    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    valid_from: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)

    material: Mapped[Material] = relationship()
    customer: Mapped[Customer | None] = relationship()


class SalesQuote(Base):
    """견적서. 작성중 → 발송 → 수주(수주서 생성) / 거절."""
    __tablename__ = "sales_quotes"

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_no: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("sales_contacts.id"))
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("sales_opportunities.id"), index=True)
    title: Mapped[str | None] = mapped_column(String(200))  # 건명
    quote_date: Mapped[date] = mapped_column(Date, index=True)
    valid_until: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=10)  # 부가세율 % (해외 0)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # QUOTE_STATUS
    delivery_terms: Mapped[str | None] = mapped_column(String(200))  # 납기
    payment_terms: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text)  # 비고 (견적서에 찍힘)
    reject_reason: Mapped[str | None] = mapped_column(String(300))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    sent_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # 할인 승인 (3단계): 할인율이 기준 이상이면 발송·수주 전에 관리자 승인. APPROVAL_STATUS
    approval_status: Mapped[str | None] = mapped_column(String(20))
    approval_requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approval_requested_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    approval_note: Mapped[str | None] = mapped_column(String(300))  # 요청 사유
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    approved_discount: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))  # 승인한 최대 할인율 (이보다 올리면 다시 승인)
    approval_comment: Mapped[str | None] = mapped_column(String(300))  # 승인·반려 의견
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    customer: Mapped[Customer] = relationship()
    contact: Mapped[SalesContact | None] = relationship()
    opportunity: Mapped[SalesOpportunity | None] = relationship()
    lines: Mapped[list["SalesQuoteLine"]] = relationship(cascade="all, delete-orphan", order_by="SalesQuoteLine.seq")


class SalesQuoteLine(Base):
    __tablename__ = "sales_quote_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("sales_quotes.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(24, 6))  # 할인 전 단가
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0)
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(24, 6))  # [추가] 원가 단가 (견적 통화). 모르면 비움 — 0 으로 치지 않는다
    note: Mapped[str | None] = mapped_column(String(200))

    material: Mapped[Material] = relationship()


class SalesOrder(Base):
    """수주: 견적 수락(또는 직접 등록)으로 생김. M.MFG 판매 출고가 이 수주를 가리키면 출하 수량이 쌓인다."""
    __tablename__ = "sales_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    quote_id: Mapped[int | None] = mapped_column(ForeignKey("sales_quotes.id"))
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("sales_opportunities.id"))
    customer_po_no: Mapped[str | None] = mapped_column(String(100))  # 고객 발주번호
    order_date: Mapped[date] = mapped_column(Date, index=True)
    due_date: Mapped[date | None] = mapped_column(Date)  # 납기 요청일
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=10)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # ORDER_STATUS
    note: Mapped[str | None] = mapped_column(Text)
    close_reason: Mapped[str | None] = mapped_column(String(300))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # [추가] 영업·경영지원 흐름 (docs/12)
    pi_no: Mapped[str | None] = mapped_column(String(30), unique=True)  # PI-YYYYMM-NNNN
    pi_date: Mapped[date | None] = mapped_column(Date)
    pi_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    payment_term_id: Mapped[int | None] = mapped_column(ForeignKey("sales_payment_terms.id"))
    shipped_date: Mapped[date | None] = mapped_column(Date)  # 선적일
    shipped_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    shipped_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    customer: Mapped[Customer] = relationship()
    quote: Mapped[SalesQuote | None] = relationship()
    opportunity: Mapped[SalesOpportunity | None] = relationship()
    payment_term: Mapped["SalesPaymentTerm | None"] = relationship()
    installments: Mapped[list["SalesOrderInstallment"]] = relationship(cascade="all, delete-orphan", order_by="SalesOrderInstallment.seq")
    lines: Mapped[list["SalesOrderLine"]] = relationship(cascade="all, delete-orphan", order_by="SalesOrderLine.seq")


class SalesOrderLine(Base):
    __tablename__ = "sales_order_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(24, 6))  # 할인 반영 단가
    note: Mapped[str | None] = mapped_column(String(200))

    material: Mapped[Material] = relationship()


# ---------- M.SALES: 수금 ----------
# 미수금 화면은 main 것을 그대로 쓴다. 회차 입금(sales_order_installments.payment_id)이 가리킬 표라 정의만 둔다
PAYMENT_KINDS = {"payment": "입금", "offset": "할인·상계", "opening": "기초 미수금"}
PAYMENT_METHODS = {"transfer": "계좌이체", "note": "어음", "card": "카드", "cash": "현금", "etc": "기타"}


class SalesPayment(Base):
    """수금: 거래처가 보낸 돈(입금)·할인·상계(미수금 차감), 기초 미수금(미수 관리 시작 전 남은 미수금, 미수금에 더함).
    미수금 = 판매 출고 청구액(국내는 부가세 포함) + 기초 미수금 - 입금 - 할인·상계. 통화별로 따로 셈."""
    __tablename__ = "sales_payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="payment")  # PAYMENT_KINDS
    pay_date: Mapped[date] = mapped_column(Date, index=True)
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    method: Mapped[str | None] = mapped_column(String(20))  # PAYMENT_METHODS (입금만)
    sales_order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), index=True)  # 참고용 (어느 수주 대금인지)
    note: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)

    customer: Mapped[Customer] = relationship()


# ======================= 추가한 표 (main 에 없음 — MERGE_NOTES.md 2번) =======================

# ---------- 영업·경영지원 흐름 (docs/12) ----------
PAY_BASIS = {"pi": "PI 발행일", "shipped": "선적일"}
DEAL_STAGES = {
    "new": "PI 발행 전", "pi": "PI 발행", "ordered": "발주 완료", "produced": "공장 출하", "shipped": "선적 완료",
    "done": "종결", "cancelled": "취소",
}


class SalesPaymentTerm(Base):
    """결제조건 틀: 선수금 30% · 잔금 70% 처럼 회차로 나눈 것."""
    __tablename__ = "sales_payment_terms"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    note: Mapped[str | None] = mapped_column(String(300))

    lines: Mapped[list["SalesPaymentTermLine"]] = relationship(cascade="all, delete-orphan", order_by="SalesPaymentTermLine.seq")


class SalesPaymentTermLine(Base):
    __tablename__ = "sales_payment_term_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    term_id: Mapped[int] = mapped_column(ForeignKey("sales_payment_terms.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    label: Mapped[str] = mapped_column(String(50))  # 선수금·잔금
    pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))  # 합계 100
    basis: Mapped[str] = mapped_column(String(20))  # PAY_BASIS
    days: Mapped[int] = mapped_column(Integer, default=0)  # 기준일 + N일


class SalesOrderInstallment(Base):
    """수주의 입금 회차. 결제조건을 고를 때 복사해 두므로, 틀을 나중에 고쳐도 이 수주는 바뀌지 않는다."""
    __tablename__ = "sales_order_installments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    label: Mapped[str] = mapped_column(String(50))
    pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    basis: Mapped[str] = mapped_column(String(20))
    days: Mapped[int] = mapped_column(Integer, default=0)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))  # 끝전은 마지막 회차에
    due_date: Mapped[date | None] = mapped_column(Date, index=True)  # 기준일이 정해지면 채움
    paid_date: Mapped[date | None] = mapped_column(Date)
    paid_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    paid_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("sales_payments.id"))  # 미수금 화면의 입금과 잇기 (지금은 비움)


# ---------- 수출 서류 ----------
DOC_TYPES = {"quotation": "견적서 (Quotation)", "pi": "견적송장 (Proforma Invoice)", "ci": "상업송장 (Commercial Invoice)",
             "pl": "포장명세서 (Packing List)", "po": "발주서 (Purchase Order)"}


class SalesQuoteTerms(Base):
    """견적의 수출 서류 조건. main 견적에 이미 있는 납기·결제조건은 그대로 쓰고 나머지만 둔다."""
    __tablename__ = "sales_quote_terms"

    quote_id: Mapped[int] = mapped_column(ForeignKey("sales_quotes.id", ondelete="CASCADE"), primary_key=True)
    price_terms: Mapped[str | None] = mapped_column(String(200))  # FOB Busan 등
    warranty_terms: Mapped[str | None] = mapped_column(String(200))
    packing_terms: Mapped[str | None] = mapped_column(String(200))


class SalesQuotePacking(Base):
    """포장명세서 줄 (견적 품목마다 한 줄)."""
    __tablename__ = "sales_quote_packing"

    quote_line_id: Mapped[int] = mapped_column(ForeignKey("sales_quote_lines.id", ondelete="CASCADE"), primary_key=True)
    net_weight: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))  # kg
    gross_weight: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dimensions: Mapped[str | None] = mapped_column(String(100))  # 예: 60x40x35 cm
    boxes: Mapped[int | None] = mapped_column(Integer)


class SalesDocIssue(Base):
    """서류 발행 기록: 누가 언제 어떤 서류를 누구 앞으로 만들었나."""
    __tablename__ = "sales_doc_issues"

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("sales_quotes.id", ondelete="CASCADE"), index=True)
    doc_type: Mapped[str] = mapped_column(String(20))  # DOC_TYPES
    lang: Mapped[str] = mapped_column(String(2))
    recipient: Mapped[str | None] = mapped_column(String(200))
    file_name: Mapped[str] = mapped_column(String(255))
    note: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)


# ---------- 첨부파일 · 저장 보고서 ----------
TARGET_TYPES = {"account": "계정", "contact": "연락처", "lead": "리드", "opportunity": "기회", "quote": "견적",
                "order": "수주", "case": "VOC", "project": "프로젝트", "product": "제품"}


class SalesFile(Base):
    """첨부파일. 파일은 storage.py 로 FILES_DIR/sales_files/{target_type}/{target_id}/ 아래에 둔다."""
    __tablename__ = "sales_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    target_type: Mapped[str] = mapped_column(String(20), index=True)  # TARGET_TYPES
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    file: Mapped[str] = mapped_column(String(300))
    file_name: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str | None] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)


class SalesSavedReport(Base):
    """보고서 작성기에서 저장한 보고서. config 는 JSON (열·조건·묶기·정렬·차트)."""
    __tablename__ = "sales_saved_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    report_type: Mapped[str] = mapped_column(String(20))
    config: Mapped[str] = mapped_column(Text)
    is_shared: Mapped[bool] = mapped_column(Boolean, default=False)  # 다른 사람도 보기
    on_home: Mapped[bool] = mapped_column(Boolean, default=False)  # 홈에 차트로 (최대 4개)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


# ---------- 캘린더 · 프로젝트 ----------
class SalesEvent(Base):
    """캘린더 일정 (시작·끝 시각이 있는 약속). 하루짜리 기록은 활동(sales_activities)을 쓴다."""
    __tablename__ = "sales_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(200))
    start_at: Mapped[datetime] = mapped_column(UtcDateTime, index=True)
    end_at: Mapped[datetime] = mapped_column(UtcDateTime)
    all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("sales_opportunities.id"), index=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)

    customer: Mapped[Customer | None] = relationship()
    opportunity: Mapped[SalesOpportunity | None] = relationship()


PROJECT_STATUS = {"planning": "계획", "in_progress": "진행 중", "on_hold": "보류", "completed": "완료", "cancelled": "취소"}


class SalesProject(Base):
    """프로젝트: 여러 활동·기회를 묶어 기간과 진행률로 보는 일."""
    __tablename__ = "sales_projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="planning", index=True)  # PROJECT_STATUS
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date, index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)  # 0~100
    description: Mapped[str | None] = mapped_column(Text)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("sales_opportunities.id"), index=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    customer: Mapped[Customer | None] = relationship()
    opportunity: Mapped[SalesOpportunity | None] = relationship()


# ---------- Chatter (글·댓글·그룹) ----------
class SalesGroup(Base):
    __tablename__ = "sales_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(String(500))
    is_private: Mapped[bool] = mapped_column(Boolean, default=False)  # 멤버만 봄
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)

    members: Mapped[list["SalesGroupMember"]] = relationship(cascade="all, delete-orphan")


class SalesGroupMember(Base):
    __tablename__ = "sales_group_members"

    group_id: Mapped[int] = mapped_column(ForeignKey("sales_groups.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    is_manager: Mapped[bool] = mapped_column(Boolean, default=False)


class SalesPost(Base):
    """글. target_type 이 없으면 회사 전체 글, 'group' 이면 그룹 글, 나머지는 그 자료에 붙은 글."""
    __tablename__ = "sales_posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    target_type: Mapped[str | None] = mapped_column(String(20), index=True)
    target_id: Mapped[int | None] = mapped_column(Integer, index=True)
    body: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc, index=True)

    comments: Mapped[list["SalesPostComment"]] = relationship(cascade="all, delete-orphan", order_by="SalesPostComment.id")
    likes: Mapped[list["SalesPostLike"]] = relationship(cascade="all, delete-orphan")
    mentions: Mapped[list["SalesPostMention"]] = relationship(cascade="all, delete-orphan")


class SalesPostComment(Base):
    __tablename__ = "sales_post_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("sales_posts.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)


class SalesPostLike(Base):
    __tablename__ = "sales_post_likes"

    post_id: Mapped[int] = mapped_column(ForeignKey("sales_posts.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


class SalesPostMention(Base):
    """@이름 으로 부른 사람 (알림에 보임). 댓글에서 부르면 comment_id 도 채운다."""
    __tablename__ = "sales_post_mentions"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("sales_posts.id", ondelete="CASCADE"), index=True)
    comment_id: Mapped[int | None] = mapped_column(ForeignKey("sales_post_comments.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class SalesforceImport(Base):
    """Salesforce 백업 이관 기록 (tools/import_salesforce.py). SF 행마다 한 줄: 옮긴 곳·합친 곳·제외 사유·원래 담당자·원본.
    같은 SF ID 는 다시 옮기지 않는다. main 의 같은 이름 표(kyw 의 0012)와 같은 칸이고 시각만 UTC 다."""
    __tablename__ = "salesforce_imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    sf_object: Mapped[str] = mapped_column(String(40), index=True)  # Account, Contact, Task …
    sf_id: Mapped[str] = mapped_column(String(18), unique=True, index=True)
    erp_table: Mapped[str | None] = mapped_column(String(40))
    erp_id: Mapped[int | None] = mapped_column(Integer)
    result: Mapped[str] = mapped_column(String(10), index=True)  # imported 옮김 | merged 합침 | excluded 제외
    reason: Mapped[str | None] = mapped_column(String(300))
    sf_owner_name: Mapped[str | None] = mapped_column(String(100))  # 원래 Salesforce 담당자 (담당자를 비운 경우에도 남음)
    raw: Mapped[str | None] = mapped_column(Text)  # 원본 행 (JSON, 빈 칸 제외)
    imported_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now_utc)
