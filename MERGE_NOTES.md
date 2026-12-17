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
| 영업기회 `Opportunities.jsx` | 목록(보기 선택)·상세·칸반 | `Opportunities.jsx` |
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
| 목표·예측 `Forecast.jsx` | main 과 같음 | 같은 이름 |
| 보고서 `Reports.jsx` | 저장한 보고서 목록 + 기본 보고서(활동·파이프라인·수주 내역·주간) | `Reports.jsx` (구성이 다름) |
| 새 보고서 `ReportBuilder.jsx` | `reports/new`·`reports/{id}`·`reports/{id}/edit`. 유형 → 열·조건·묶기 → 저장·공유 | 새 화면 |
| 엑셀 가져오기 `Import.jsx`, 담당자 일괄 변경 `Team.jsx` | main 과 같음 | 같은 이름 |
| 첨부파일 `Files.jsx` | 상세 화면마다 붙는 칸 | 새 화면 |

**만들지 않은 것 (main 것을 그대로 쓴다)**: 미수금, 방문 기록·사진, 아침 메일, 거래처 실적, 출하 수량·재고, 서명, M.MFG 메뉴와 사이트 전환.

## 2. main 과 다른 점

상태 값·번호 규칙은 main 과 같다. 다른 점만 적는다.

- **새 칸**: `sales_orders` 의 `pi_no`·`pi_date`·`pi_by`·`payment_term_id`·`shipped_date`·`shipped_by`·`shipped_at`·`closed_at`, `sales_quote_lines.cost_price`(원가, 모르면 비움), `sales_leads.country`(국가)·`sales_leads.is_unread`(소유자 읽지 않음), `production_orders.sales_order_id`
- **새 표**
  - 흐름: `sales_payment_terms`, `sales_payment_term_lines`, `sales_order_installments`
  - 서류: `sales_quote_terms`, `sales_quote_packing`, `sales_doc_issues`
  - 파일·보고서: `sales_files`, `sales_saved_reports`
  - 일정: `sales_events`, `sales_projects`
  - 목록: `sales_recent_views`(사용자별 최근 조회. 리드·계정·기회), `sales_follows`(팔로우), `sales_notes`(노트)
  - 글: `sales_groups`, `sales_group_members`, `sales_posts`, `sales_post_comments`, `sales_post_likes`, `sales_post_mentions`
- **이관**: `salesforce_imports` 표와 `backend/tools/import_salesforce.py` 는 kyw 의 도구(main 의 0012)를 옮긴 것이다. 규칙은 같고 시각만 UTC 로 넣는다. 합칠 때는 main 것을 쓴다.
- **리드 목록** (형준 2026-12-16, Salesforce 목록과 같게)
  - 열 순서: 작성 일자·회사·국가·이름·리드 소스·소유자·리드 상태·최종 수정 일자·소유자 읽지 않음. 최근 조회 항목만 이름·직급·회사·전화·휴대폰·이메일·리드 상태·소유자 별칭 순이다(`RECENT_COLUMNS`). 상태 값과 라벨은 main 그대로다(`접촉중` 등).
  - 상태 탭 대신 목록 이름을 눌러 고른다. 영업도 '내 것'이 아니라 전체로 시작한다.
  - 열 제목을 누르면 오름차순·내림차순이 바뀐다. 검색은 모든 열에서 찾고, 열별 필터도 있다. 목록을 한 번에 받아 화면에서 계산한다(공통 `ListView.jsx`·`listCalc.js`, 열 정의는 `leadColumns.js`·`accountColumns.js`·`oppColumns.js`). 5,000건을 넘으면 서버로 옮겨야 한다.
  - 담당자가 빈 이관 리드는 `salesforce_imports.sf_owner_name` 을 회색으로 보여 준다.
  - `GET leads` 에 `view=recent|unread`, `status=all`. `POST leads/{id}/viewed` 가 최근 조회와 읽음을 기록한다.
  - main 의 '전체' 탭은 빈 값이 전송되지 않아 진행 중만 나온다. 리드는 `all` 로 고쳤고, 고객 문의(`Cases.jsx`)에는 아직 남아 있다.
- **계정 목록** (형준 2026-12-16, Salesforce '모든 계정'과 같게)
  - 열: 계정 레코드 유형·업체명·국가·계정 소유자 별칭·최종 수정 일자·사업부·마지막 활동·소유자 이름·직원 수. 최근 조회 항목만 Salesforce 처럼 업체명·국가·사업부·계정 레코드 유형·전화·마지막 활동·계정 소유자 별칭 순이다(`RECENT_COLUMNS`). 보기는 모든 계정·최근 조회·내 계정·해외·국내·경쟁사·신규 등록·휴면.
  - **새 칸은 만들지 않았다.** 레코드 유형과 마지막 활동은 `salesforce_imports.raw`, 사업부는 이관 때 설명에 넣은 `사업부: X` 줄에서 읽는다. 그래서 유형·사업부를 화면에서 따로 고칠 수 없다. 고치게 하려면 `sales_accounts` 에 칸을 더해야 한다.
  - 백업에 레코드 유형 이름표가 없다. 고객·경쟁사만 확인했고 나머지 세 개는 '유형 미확인 A·B·C'로 나온다(`SF_RECORD_TYPES`). 영업부에서 이름을 받아 적는다.
  - `GET accounts?view=all|recent`, `POST accounts/{id}/viewed`. `view` 를 안 주면 main 과 같은 응답이다.
- **계정 상세** (형준 2026-12-17, Salesforce 계정 화면과 같게. `AccountDetail.jsx`·`Timeline.jsx`·`RowMenu.jsx`, 서버 `sales_account.py`)
  - 왼쪽 관련됨(중복 안내, 기회·연락처·파일·노트·견적·수주·프로젝트·VOC 카드, 6개까지 + 모두 보기)·세부 사항, 오른쪽 활동(달마다 묶음, 일정 포함)·Chatter.
  - **새 표 2개** (0004): `sales_follows`(사용자별 팔로우), `sales_notes`(제목+본문). 사용자가 2026-12-17 승인했다. 팔로우한 계정의 글은 Chatter '팔로우하는 계정'에 모인다.
  - **권한이 main 과 다르다** (사용자 결정): 영업(`sales.write`)이 `PUT accounts/{id}` 로 고객 기본정보(이름·주소·전화·사업자번호 등, `EDITABLE`)를 고치고 `DELETE accounts/{id}` 로 지운다. main 은 `customer.write`(관리자·구매·회계)만 된다. 결제조건·서류 설정은 여기서도 못 고친다. 합칠 때 main 작업자와 정한다.
  - 삭제는 연결된 자료가 하나도 없을 때만 된다. 합칠 때 M.MFG 쪽 연결(출고·미수금 등)을 `LINKED` 에 더해야 한다.
  - 백업에 파일 내용이 없어 계정에 붙은 파일 250개·노트 69개의 목록만 `salesforce_imports`(`ContentDocumentLink`)에 넣었다. 노트는 앞 255자까지다.
  - 넣지 않은 것: 원화 환산 금액(통화는 환산하지 않는 규칙), 계정 계층(백업의 상위 계정이 모두 비어 있음).
- **기회 목록·상세** (형준 2026-12-16, 예전 앱과 같게)
  - 보기: 기회 파이프라인(처음)·수주·내 기회·이번 달·다음 달·마감일 초과·모든 기회·최근 조회. 칸반은 보기 중 하나로 옮겼다. 단계 값과 이름은 main 그대로다.
  - 상세: 화살표 단계 막대, 세부 정보·제품·활동·단계 이력 탭. `GET opportunities/{id}/history` 는 변경 이력에서 만든다. Salesforce 의 옛 단계 이력은 백업에 없다.
- **보고서** (형준 2026-12-16, 예전 앱과 같게)
  - 메뉴는 '보고서' 하나다. '보고서 작성기'는 [새 보고서]로 들어간다. 예전 주소 `/sales/report-builder` 는 보고서로 넘긴다.
  - 조건에 계정(`customer_id`)·사업부(`division`)를 더했다. 사업부 목록은 `GET reports-meta`.
  - **활동 보고서의 세는 기준이 main 과 다르다**: 메모를 빼고 업무는 완료한 것만 센다. '미완료 할 일' 열은 없앴다. 계정별 묶음과 접촉 계정 수를 더했다.
  - 담당자가 빈 이관 기회는 원래 Salesforce 소유자 이름으로 묶는다.
  - 저장한 보고서의 설명은 새 칸 없이 `config` JSON 안에 둔다. 새 보고서는 '공유'가 켜진 채로 시작한다.
- **글자 크기** (형준 2026-12-16): 예전 앱(3001)만큼 키웠다. 화면 코드의 `text-[13px]` 은 main 값 그대로 두고 빌드할 때만 키운다(`frontend/postcss-font-scale.js`). main 에 합치면서 크기를 그대로 두려면 이 플러그인만 빼면 된다. 입력 칸의 고정 폭(`w-[130px]` 등)은 약 17% 넓혔다.
- **메뉴 순서**: 예전 앱과 같게 영업(리드·거래처·영업기회·견적·수주) → 고객 관리 → 업무·협업 → 분석 → 기준정보.
- **화면 이름**: 사용자 요청으로 기존 Salesforce 이름을 쓴다. main 과 다른 것은 거래처 → 계정, 영업기회 → 기회, 고객 문의 → VOC, 활동 메뉴 → 업무, 목표·예측 → 예측, 제품·가격표 → 제품, 글·그룹 → Chatter·그룹이다. 화면·오류 문구·엑셀 제목만 바꿨고 API 주소, 표·칸 이름, 저장값, 코드 주석은 main 그대로다. 엑셀 가져오기는 예전 제목(거래처명·영업기회명)도 받는다. 합칠 때 main 화면 이름을 어느 쪽으로 할지 정해야 한다.
- **국가 이름**: 리드도 거래처 이관표와 같은 한국어 이름으로 맞춘다(`backend/app/countries.py`). US·USA·United States → 미국. 리드를 저장하거나 엑셀로 가져올 때도 적용된다. 거래처 화면에서 직접 적는 국가에는 아직 적용하지 않았다. 원래 값은 `salesforce_imports.raw` 에 있다.
- **시험용 리드 제외**: kyw 의 이관 규칙에 없는 것을 하나 더했다. 회사·이름이 시험용이거나 양식 시험 봇 메일인 리드 37건을 뺀다(`is_test_lead`). 그래서 리드는 1,859건이 아니라 1,822건이다. 거래처 `test` 와 딸린 연락처·영업기회 1건씩도 뺀다(`TEST_ACCOUNTS`). main 에도 적용할지 정한다.
- **리드 목록 제한**: main 은 1,000건에서 잘라 이관 뒤 진행 중 리드 1,302건 중 302건이 표시 없이 빠진다. 여기서는 5,000건으로 늘렸다. **main 도 고쳐야 한다** (`sales_mgmt.py` `list_leads`).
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
- 본문 폭: main 은 최대 1600px 로 가운데에 두지만 여기서는 화면 전체 폭을 쓴다 (`components/Layout.jsx`).
- PDF 열기: 누르면 새 탭부터 띄우고 받은 뒤 그 탭 안에 끼워 넣어 보여 준다 (`api.js` 의 `openFile`). 탭 주소를 PDF 로 바꾸면 Acrobat 확장이 가로채 느리고 흐릿하다. 대신 쓸 글꼴은 서버를 켤 때 미리 읽는다 (`pdf.warm_up`).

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

- 이관 자료(2026-12-15)를 로컬 SQLite 에 넣고 관리자로 화면 92개를 PC·휴대폰 폭에서 열었다. 오류와 가로 넘침이 없었다. 저장·수정은 실제 자료로 해 보지 않았다.
- 이관 자료에는 수주서가 없어 수주·수주 진행 현황은 비어 있다. 이 화면들은 가상 자료로만 봤다.
- 견적 품목의 원가(`cost_price`)는 비어 있다. Salesforce `NetPrice__c` 가 원가로 보이지만 영업부 확인 결정(docs/09)대로 이관 기록 원본에만 둔다.
- S3 보관은 `moto` 가 없어 건너뛰었다.
- ERP DB 연결(`ERP_LINK`): 2026-12-17 테스트 DB(210)에 붙였다. 조회는 실제 DB 에서, 저장은 ERP 구조의 임시 DB 와 되돌린 트랜잭션으로 확인했다.
- Dockerfile·docker-compose 는 아직 없다.
