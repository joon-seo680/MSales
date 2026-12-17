"""보고서 작성기에서 쓸 수 있는 필드 목록 (화이트리스트). 여기 없는 필드는 열·조건·묶기·정렬에 쓸 수 없다."""
from dataclasses import dataclass

from .models import (ACCOUNT_RATINGS, ACCOUNT_TYPES, ACTIVITY_KINDS, CASE_ORIGIN, CASE_PRIORITY, CASE_STATUS, CASE_TYPES, CURRENCIES, LEAD_STATUS,
                     OPP_STAGES, ORDER_STATUS, PROJECT_STATUS, QUOTE_STATUS, Customer, SalesAccount, SalesActivity, SalesCase, SalesLead,
                     SalesOpportunity, SalesOrder, SalesProject, SalesQuote)

CUR = {c: c for c in CURRENCIES}
NATION = {"1": "해외", "0": "국내"}  # 키가 "0"·"1" 인 선택지는 예/아니오 컬럼
DONE = {"1": "완료", "0": "미완료"}
STAGES = {k: v[0] for k, v in OPP_STAGES.items()}


@dataclass
class F:
    key: str
    label: str
    kind: str  # text enum date datetime number money user relation
    col: object = None  # 견적·수주의 금액만 None (품목 합계로 계산)
    options: dict | None = None
    nullable: bool = True


@dataclass
class T:
    key: str
    label: str
    model: type
    link: str  # 상세 화면 주소 앞부분
    joins: list  # [(모델, 조건)] 모두 outer join
    fields: list[F]
    columns: list[str]
    period: str
    sort: tuple[str, str]

    def get(self, key) -> F | None:
        return next((f for f in self.fields if f.key == key), None)


C, A, L, O, Q, S, V, K, P = (Customer, SalesAccount, SalesLead, SalesOpportunity, SalesQuote, SalesOrder, SalesActivity, SalesCase, SalesProject)


def _cust() -> F:
    return F("customer", "계정", "relation", C.name)


def _opp() -> F:
    return F("opportunity", "기회", "relation", O.name)


TYPES: dict[str, T] = {t.key: t for t in [
    T("lead", "리드", L, "/sales/leads/", [], [
        F("company", "회사", "text", L.company, nullable=False), F("name", "이름", "text", L.name, nullable=False),
        F("status", "상태", "enum", L.status, LEAD_STATUS, False), F("source", "경로", "text", L.source), F("industry", "업종", "text", L.industry),
        F("rating", "등급", "enum", L.rating, ACCOUNT_RATINGS), F("is_foreign", "국내/해외", "enum", L.is_foreign, NATION, False), F("country", "국가", "text", L.country),
        F("email", "이메일", "text", L.email), F("phone", "전화", "text", L.phone), F("owner", "담당자", "user", L.owner_id),
        F("converted_at", "전환일", "datetime", L.converted_at), F("created_at", "등록일", "datetime", L.created_at, nullable=False),
    ], ["company", "name", "status", "source", "owner", "created_at"], "created_at", ("created_at", "desc")),
    T("account", "계정", C, "/sales/accounts/", [(A, A.customer_id == C.id)], [
        F("name", "계정", "text", C.name, nullable=False), F("account_type", "유형", "enum", A.account_type, ACCOUNT_TYPES),
        F("rating", "등급", "enum", A.rating, ACCOUNT_RATINGS), F("industry", "업종", "text", A.industry), F("country", "국가", "text", C.country),
        F("is_foreign", "국내/해외", "enum", C.is_foreign, NATION, False), F("currency", "통화", "enum", C.currency, CUR, False),
        F("employees", "직원 수", "number", A.employees), F("owner", "담당자", "user", A.owner_id),
        F("created_at", "등록일", "datetime", C.created_at, nullable=False),
    ], ["name", "account_type", "rating", "country", "owner", "created_at"], "created_at", ("created_at", "desc")),
    T("opportunity", "기회", O, "/sales/opportunities/", [(C, C.id == O.customer_id)], [
        F("name", "기회", "text", O.name, nullable=False), _cust(), F("stage", "단계", "enum", O.stage, STAGES, False),
        F("amount", "금액", "money", O.amount, nullable=False), F("currency", "통화", "enum", O.currency, CUR, False),
        F("probability", "확률(%)", "number", O.probability, nullable=False), F("source", "경로", "text", O.source),
        F("next_step", "다음 할 일", "text", O.next_step), F("lost_reason", "실패 사유", "text", O.lost_reason),
        F("owner", "담당자", "user", O.owner_id), F("close_date", "마감 예정일", "date", O.close_date, nullable=False),
        F("created_at", "등록일", "datetime", O.created_at, nullable=False),
    ], ["name", "customer", "stage", "amount", "close_date", "owner"], "close_date", ("close_date", "desc")),
    T("quote", "견적", Q, "/sales/quotes/", [(C, C.id == Q.customer_id), (O, O.id == Q.opportunity_id)], [
        F("quote_no", "견적번호", "text", Q.quote_no, nullable=False), F("title", "건명", "text", Q.title), _cust(), _opp(),
        F("status", "상태", "enum", Q.status, QUOTE_STATUS, False), F("amount", "공급가액", "money", nullable=False),
        F("currency", "통화", "enum", Q.currency, CUR, False), F("owner", "담당자", "user", Q.owner_id),
        F("quote_date", "견적일", "date", Q.quote_date, nullable=False), F("valid_until", "유효기간", "date", Q.valid_until),
        F("sent_at", "발송일", "datetime", Q.sent_at),
    ], ["quote_no", "customer", "status", "amount", "quote_date", "owner"], "quote_date", ("quote_date", "desc")),
    T("order", "수주", S, "/sales/orders/", [(C, C.id == S.customer_id), (O, O.id == S.opportunity_id)], [
        F("order_no", "수주번호", "text", S.order_no, nullable=False), F("pi_no", "PI 번호", "text", S.pi_no),
        F("customer_po_no", "고객 발주번호", "text", S.customer_po_no), _cust(), _opp(),
        F("status", "상태", "enum", S.status, ORDER_STATUS, False), F("amount", "공급가액", "money", nullable=False),
        F("currency", "통화", "enum", S.currency, CUR, False), F("owner", "담당자", "user", S.owner_id),
        F("order_date", "수주일", "date", S.order_date, nullable=False), F("due_date", "납기일", "date", S.due_date),
        F("shipped_date", "선적일", "date", S.shipped_date),
    ], ["order_no", "customer", "status", "amount", "order_date", "owner"], "order_date", ("order_date", "desc")),
    T("activity", "활동", V, "", [(C, C.id == V.customer_id), (O, O.id == V.opportunity_id)], [
        F("subject", "제목", "text", V.subject, nullable=False), F("kind", "종류", "enum", V.kind, ACTIVITY_KINDS, False), _cust(), _opp(),
        F("is_done", "완료", "enum", V.is_done, DONE, False), F("owner", "담당자", "user", V.owner_id),
        F("activity_date", "날짜", "date", V.activity_date, nullable=False),
    ], ["activity_date", "kind", "subject", "customer", "owner"], "activity_date", ("activity_date", "desc")),
    T("case", "VOC", K, "/sales/cases/", [(C, C.id == K.customer_id)], [
        F("case_no", "VOC 번호", "text", K.case_no, nullable=False), F("subject", "제목", "text", K.subject, nullable=False), _cust(),
        F("case_type", "유형", "enum", K.case_type, CASE_TYPES, False), F("priority", "중요도", "enum", K.priority, CASE_PRIORITY, False),
        F("status", "상태", "enum", K.status, CASE_STATUS, False), F("origin", "접수 경로", "enum", K.origin, CASE_ORIGIN),
        F("owner", "담당자", "user", K.owner_id), F("due_date", "처리 기한", "date", K.due_date),
        F("closed_at", "종료일", "datetime", K.closed_at), F("created_at", "접수일", "datetime", K.created_at, nullable=False),
    ], ["case_no", "subject", "customer", "priority", "status", "owner", "created_at"], "created_at", ("created_at", "desc")),
    T("project", "프로젝트", P, "/sales/projects/", [(C, C.id == P.customer_id), (O, O.id == P.opportunity_id)], [
        F("name", "프로젝트", "text", P.name, nullable=False), _cust(), _opp(), F("status", "상태", "enum", P.status, PROJECT_STATUS, False),
        F("progress", "진행률(%)", "number", P.progress, nullable=False), F("owner", "담당자", "user", P.owner_id),
        F("start_date", "시작일", "date", P.start_date), F("end_date", "종료일", "date", P.end_date),
        F("created_at", "등록일", "datetime", P.created_at, nullable=False),
    ], ["name", "customer", "status", "progress", "end_date", "owner"], "created_at", ("created_at", "desc")),
]}

_TEXT = {"contains": "포함", "eq": "같음", "neq": "같지 않음", "starts": "(으)로 시작"}
_PICK = {"eq": "같음", "neq": "같지 않음"}
_NUM = {"eq": "같음", "gte": "이상", "lte": "이하"}
_DAY = {"gte": "이후", "lte": "이전"}
OPS = {"text": _TEXT, "relation": {"contains": "포함", "eq": "같음"}, "enum": _PICK, "user": _PICK, "number": _NUM, "money": _NUM, "date": _DAY, "datetime": _DAY}
EMPTY_OPS = {"empty": "비어 있음", "not_empty": "비어 있지 않음"}
