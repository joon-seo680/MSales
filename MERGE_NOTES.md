# 합칠 때를 위한 기록 (docs/11 6번)

SNU 영업관리 앱의 기능을 main(mmfg-erp)과 같은 스택·이름·값으로 다시 만든 것이다. main 의 M.SALES 화면에서 출발해 새 기능을 더했다.
기능을 바꾸면 같은 커밋에서 이 문서도 고친다.

## 1. 화면 목록 (`frontend/src/sales/`, 주소는 `/sales/...`)

| 화면 | 하는 일 | main 화면 |
|---|---|---|
| 홈 `SalesPages.jsx` | 실적 요약·챙길 수주·파이프라인·할 일, 홈에 둔 보고서 | `SalesPages.jsx` |
| 리드 `Leads.jsx` | 등록·상태·전환 | `Leads.jsx` |
| 거래처 `Accounts.jsx` | 목록·상세·영업정보 | `Accounts.jsx` |
| 연락처 `Contacts.jsx` | 목록·상세 | `Contacts.jsx` |
| 영업기회 `Opportunities.jsx` | 칸반·목록·상세 | `Opportunities.jsx` |
| 견적 `Quotes.jsx` | 작성·승인·발송·수주 + 원가·마진 | `Quotes.jsx` |
| 수출 서류 `ExportDocs.jsx` | 견적에서 서류 PDF 5종과 보낸 기록 | 새 화면 (견적 상세 안) |
| 수주 `Orders.jsx` | 수주서 + 진행 단계 | `Orders.jsx` |
| 수주 진행 현황 `Deals.jsx` | docs/12 흐름의 보드·건 상세 | 새 화면 |
| 결제조건 `PaymentTerms.jsx` | 회차·비율·기준일 관리 | 새 화면 |
| 고객 문의 `Cases.jsx` | 접수·처리·종료 | `Cases.jsx` |
| 제품·가격표 `Products.jsx` | 표준·특별 단가 | `Products.jsx` |
| 활동 `ActivityList.jsx` | 전체 활동 검색 | 새 화면 (기록 칸은 `Activities.jsx`) |
| 캘린더 `Calendar.jsx` / 프로젝트 `Projects.jsx` | 일정·할 일 달력 / 기간·진행률 | 새 화면 |
| 글·그룹 `Chatter.jsx` | 글·댓글·좋아요·@부르기 | 새 화면 |
| 검색 `Search.jsx` | 머리줄 전체 검색 (`/` 키) | 새 화면 |
| 목표·예측 `Forecast.jsx`, 보고서 `Reports.jsx` | main 과 같음 | 같은 이름 |
| 보고서 작성기 `ReportBuilder.jsx` | 열·조건·묶기를 골라 저장·공유 | 새 화면 |
| 엑셀 가져오기 `Import.jsx`, 담당자 일괄 변경 `Team.jsx` | main 과 같음 | 같은 이름 |
| 첨부파일 `Files.jsx` | 상세 화면마다 붙는 칸 | 새 화면 |

**만들지 않은 것 (main 것을 그대로 쓴다)**: 미수금, 방문 기록·사진, 아침 메일, 거래처 실적, 출하 수량·재고, 서명, M.MFG 메뉴와 사이트 전환.

## 2. main 과 다른 점

상태 값·번호 규칙은 main 과 같다. 다른 점만 적는다.

- **새 칸**: `sales_orders` 의 `pi_no`·`pi_date`·`pi_by`·`payment_term_id`·`shipped_date`·`shipped_by`·`shipped_at`·`closed_at`, `sales_quote_lines.cost_price`(원가, 모르면 비움), `production_orders.sales_order_id`
- **새 표**
  - 흐름: `sales_payment_terms`, `sales_payment_term_lines`, `sales_order_installments`
  - 서류: `sales_quote_terms`, `sales_quote_packing`, `sales_doc_issues`
  - 파일·보고서: `sales_files`, `sales_saved_reports`
  - 일정: `sales_events`, `sales_projects`
  - 글: `sales_groups`, `sales_group_members`, `sales_posts`, `sales_post_comments`, `sales_post_likes`, `sales_post_mentions`
- **시간**: UTC 로 저장하고 `+00:00` 을 붙여 보낸다. main 은 아직 한국 시각을 시간대 없이 저장한다. 시간 함수는 `backend/app/clock.py`, `frontend/src/time.js` 에만 있다.
- **권한**
  - 회계·생산·구매도 `sales.access` 를 갖지만 수주 진행 현황과 결제조건만 본다. 합칠 때 이렇게 넓힐지, M.MFG 메뉴에 넣을지 정한다.
  - 새 권한 `deal.read`·`deal.write`(영업)·`deal.ship`·`deal.paid`(회계). `/api/sales/meta` 는 `deal.read` 로 열린다.
  - PI PDF 는 `sales.read` 가 필요해 회계는 아직 못 연다.
- **시험용이라 합칠 때 버릴 것**: `POST /api/materials` 와 제품 등록 창, `POST /api/sales/production-orders` 와 생산완료. main 의 자재코드·생산지시 화면이 대신한다.
- **수출 서류**: CI·PL 을 견적에서 만든다. main 은 출하에서 만든다. '견적서(Quotation)'는 서명 회신용 양식으로 main 견적 PDF 와 따로다.
- **라이브러리**: `tzdata` 하나만 더했다. Windows·슬림 컨테이너에 시간대 자료가 없어 `Asia/Seoul` 을 못 찾기 때문이다.

## 3. 새 서버 기능 (`/api/sales` 아래)

| 경로 | 입력 → 출력 | 검사 |
|---|---|---|
| `GET·POST·PUT payment-terms` | 이름·회차(비율·기준 `pi`/`shipped`·일수) | 합계 100%, 이름 중복 |
| `GET deals`, `deals/{id}` | 단계·담당·검색 → 보드, 건 상세·이력 | |
| `POST deals/{id}/pi`, `/term` | PI 일자·결제조건 → PI 번호, 회차 금액·기한 | 앞날 불가, 한 번만, 입금 뒤 조건 변경 불가 |
| `POST deals/{id}/ship`, `/unship` | 선적일 | 회계만, PI 먼저, 선적 기준 입금이 있으면 취소 불가 |
| `POST deals/{id}/installments/{iid}/paid`, `/unpaid` | 입금일 | 회계만, 선적 기준 회차는 선적 뒤 |
| `production-orders` (목록·연결) | 수주 연결 | 수주에 있는 제품만 |
| `quotes/{id}/documents` | 서류 조건·포장 정보, PDF(`quotation pi ci pl po`), 보낸 기록 | |
| `files/{종류}/{id}`, `file/{id}` | 올리기·내려받기·삭제 | 크기·형식, 저장은 `storage.py`(폴더 또는 S3) |
| `report-builder/*` | 종류·열·조건·묶기 → 표, 저장한 보고서 | `report_registry.py` 에 등록된 필드만 |
| `calendar`, `events`, `projects` | 기간 → 일정·할 일 | 끝이 시작보다 빠르면 안 됨 |
| `posts`, `groups`, `people` | 글·댓글·좋아요·구성원 | 비공개 그룹은 구성원만 |
| `search`, `dashboard` | 검색어 → 종류별 결과 | DB `ilike` (검색 서버 없음) |

## 4. UX 결정

- 수주 하나의 진행을 한 줄 단계 막대로 보여 주고 '다음 할 일'을 강조한다. 부서가 달라도 같은 화면을 본다.
- 발주 완료·공장 출하는 생산지시에서 자동으로 읽는다(버튼 없음). 선적과 모든 입금이 끝나면 자동으로 종결한다.
- 원가를 모르는 품목이 있으면 마진을 0 으로 치지 않고 보여 주지 않는다.
- 통화는 환산하지 않는다. 여러 통화면 원화를 크게, 나머지는 아래 줄에 둔다.
- 담당자가 없는 자료는 빈칸이나 '담당 없음'으로 보이고, 영업은 '내 것'으로 시작하되 전체로 바꿀 수 있다.

## 5. 주요 흐름 (따라 해 보기)

1. **리드 → 전환**: 리드 → 새 리드 → 접촉중 → 적격 → [전환] 에서 새 거래처나 기존 거래처, 영업기회 이름 입력
2. **기회 단계 이동**: 영업기회 칸반에서 카드를 옮긴다. 실주는 사유를 적어야 한다.
3. **견적 → 발송 → 수주**: 새 견적 → 품목·원가 → (할인 10% 이상이면 승인 요청, 관리자 승인) → 발송 처리 → 수주
4. **수주 → 종결**: 수주 진행 현황 → PI 발행(영업) → 생산지시 연결·완료(생산) → 선적 완료·입금 확인(회계) → 자동 종결
5. **담당자 없는 자료**: 거래처에서 담당자를 '전체'로 → 담당 칸이 빈 거래처 열기 → 관리자는 담당자 일괄 변경

## 6. 아직 정해지지 않은 것 (docs/12 초안대로 만든 부분)

1. PI = 수주 1:1 로 만들었다.
2. 발주 완료 기준은 사양과 완료 예정일이 있는 생산지시. 외주 생산은 미정.
3. 분할 출하·선적은 나누지 않았다 (모두 끝난 날, 선적일 하나).
4. 선적·입금 체크는 회계와 관리자만.
5. PI 양식과 영문 제품명은 회사 양식이 없어 임시다.
6. 입금 확인은 `sales_payments` 와 연결하지 않는다.
7. 이관 수주 404건은 이 흐름에 넣지 않는다.

## 7. 확인하지 못한 것

- 실제 자료로 열어 보지 않았다. 지어낸 자료(`backend/tools/seed_demo.py`)로만 봤다. 활동 1만 건 목록도 실제 양으로는 확인 전이다.
- S3 보관은 `moto` 가 없어 건너뛰었다.
- PostgreSQL 은 개발 중에 돌렸고, 마지막 수정 뒤에는 SQLite 로만 다시 돌렸다.
- Dockerfile·docker-compose 는 아직 없다.
