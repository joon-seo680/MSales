# 03. Salesforce 백업 (migration_data)

위치: `migration_data/salesforce/WE_00D2x000006NgGUEA0_1/` — Salesforce 주간 데이터 내보내기(Weekly Export) 형식. **CSV 454개, 57MB, 전부 CSV** (첨부 파일 본문은 없음).

> 2026-12-14 처음 분석한 문서다. 아래 "확인 필요" 대부분은 그 뒤 [07](07_이관_전_정리.md)·[08](08_매핑표.md) 에서 결정됐다: SF ID 는 새 표 `salesforce_imports` 에 보관, 담당자는 재직 영업만 연결·퇴사자는 비움, 통화는 SF `CurrencyIsoCode` 그대로, 첨부·Case·Campaign·OpportunityHistory 는 옮기지 않음. 지금 기준은 07·08 이다.

> 영업 고객·연락처·이메일 등 **개인정보와 거래 정보**가 들어 있다. 공유 폴더·git·외부 서비스에 올리지 않는다.

## 핵심 객체 (2026-12-14 CSV 파서로 센 건수)
| SF 객체 | 건수 | 칸 수 | ERP 대응 (초안) |
|---|---|---|---|
| Account | 1,372 | 58 | `customers` + `sales_accounts` |
| Contact | 1,686 | 62 | `sales_contacts` |
| Lead | 3,359 | 58 | `sales_leads` |
| Opportunity | 1,324 | 47 | `sales_opportunities` |
| OpportunityLineItem | 2,210 | 21 | `sales_opportunity_lines` |
| OpportunityHistory | 3,988 | 21 | 변경이력(audit) 또는 버림 (확인 필요) |
| OpportunityContactRole | 118 | 11 | 대응 없음 (확인 필요) |
| Quote | 1,203 | 76 | `sales_quotes` |
| QuoteLineItem | 2,362 | 23 | 견적 품목 표 |
| Product2 | 265 | 43 | ERP 자재(`materials`) — **SF 제품 ↔ ERP 자재코드 매칭 필요** |
| Pricebook2 / PricebookEntry | 1 / 395 | | `sales_prices` (표준 단가) |
| ProductData__c | 111 | 24 | 사용자 정의 객체 — 내용 확인 필요 |
| Task | 14,002 | 50 | `sales_activities` (할 일·통화·메일) |
| Event | 1,768 | 51 | `sales_activities` (미팅) |
| EmailMessage | 501 | 41 | `sales_activities` (메일, `email_to/cc`) |
| Case | 45 | 36 | `sales_cases` |
| User | 106 | 83 | ERP `users` 담당자 매칭 (퇴사자 처리 방법 확인 필요) |
| Campaign / CampaignMember | 24 / 2,547 | | 대응 없음 — 리드 경로·전시회 태그로 흡수할지 확인 필요 |
| ContentVersion / ContentDocumentLink | 2,499 / 4,623 | | 파일 **목록만** 있음, 파일 본문 없음 |
| FeedPost / FeedComment (Chatter) | 254 / 75 | | 활동 메모로 옮길지 확인 필요 |
| Note | 0 | | — |

나머지(약 420개)는 시스템·설정·보안 점검 등 Salesforce 내부 객체로, 대부분 옮길 대상이 아니다 (EventRelation·TaskRelation 은 활동의 관련자 연결 — 활동 이전 시 참고).

## 이전할 때 주의할 점 (초안)
- SF 레코드 ID(18자리)를 ERP 쪽에 보관할 칸이 없다 → 다시 가져오기·대조용으로 `sf_id` 같은 칸을 둘지 결정 필요.
- 거래처는 M.MFG 고객과 같은 자료 → 이미 ERP 에 있는 고객과 **이름·사업자번호로 매칭**해야 중복이 안 생김.
- 단계·상태값 매핑: SF 기회 단계/리드 상태 → ERP 단계(발굴·제안·견적·협상·수주·실주), 리드(신규·접촉중·적격·전환·부적격).
- 통화: ERP 는 영업기회·견적마다 통화를 갖는다 — SF 통화 칸 확인 필요.
- ERP 에 이미 **엑셀 가져오기**(거래처·연락처·리드·영업기회, `sales_import.py`)가 있어 일부는 이 기능을 그대로 쓸 수 있다. 견적·활동·사례는 별도 스크립트 필요.
- 첨부 파일 본문은 백업에 없다 → 필요하면 SF 에서 따로 내려받아야 함 (확인 필요).
- SF 계약이 끝나기 전에 빠진 것이 없는지 확인 (계약 종료일 확인 필요).

## 이관 전 결정이 필요한 데이터 패턴 (2026-12-14 분석)
분석 스크립트: 세션 임시 폴더 `sf_analyze.py` (정식 도구 만들 때 mmfg-erp `tools/` 로 옮김)

### 1. 담당자 (User 106명)
- Standard 사용자 28명(활성 8), 나머지는 Chatter 전용·라이선스 관리·자동화 계정. **실제로 자료를 가진 사용자 42명.**
- 자료 대부분이 **비활성(퇴사·이동) 사용자** 소유: 예) Song Jeff(비활성, 2023-08 마지막 로그인) 거래처 348·기회 204·견적 184, Jeon IH(비활성) 업무 2,422.
- 활성이면서 자료가 많은 사람: Baek Bob(리드 1,947·기회 316), Lee Fabian(기회 289·견적 258), 서정훈, 김종일, Lee Daniel.
- 일정(Event) 1~8건만 가진 활성 사용자 20여 명 — 영업이 아닌 회의 참석자로 보임.
- 한글 이름 칸(`KoreanName__c`)은 일부만 채워져 있음.

### 2. 제품 (Product2 265개) ↔ ERP 자재
- ERP 자재: 코드는 비워도 됨(코드 미지정), **품명+규격 중복 금지**, 영업 제품 = 용역 제외·기본 완제품.
- SF: ProductCode 빈 제품 59개(그중 견적·기회에 쓰인 것 41), 코드 중복 15종, 이름 중복 15종(대부분 Service, 사용 0건), 비활성인데 과거 사용 34개.
- **제품이 아닌 항목이 품목으로 쓰임**: `Shipping Expenses`(코드 없음, 기회 66·견적 103줄).
- 견적·기회 품목은 모두 제품이 연결돼 있음(연결 없음 0).

### 3. 거래처 (Account 1,372개) ↔ ERP 고객
- ERP 고객: **이름(name) 중복 금지(unique)**, 사업자번호는 선택(국내만 형식 정리). → 사업자번호가 없어도 넣을 수는 있음. 막히는 것은 **같은 이름**.
- SF: 국내/해외·유형 칸이 전부 비어 있음 → 국가 칸으로 판단해야 함. 국가 빈칸 405(BillingCountry 까지 보면 132).
- 사업자번호 있음 140 / 1,372. 국가=한국 436개 중 300개는 사업자번호 없음 (예: `가온(경기도택시조합)`, `파워나비` — 관련 자료가 많은 거래처).
- 해외 거래처의 외국 사업자번호가 사업자번호 칸에 들어 있음 3건 (`SIN1802012T7` 등).
- **이름이 완전히 같은 거래처 36그룹(그중 33그룹은 양쪽 모두 연락처·기회 등 자료 있음)**, 대소문자·(주)·Co.,Ltd 차이만 있는 것까지 61그룹 (예: `Skyguardian` / `Sky guardian`, `trysome` / `Trysome`).
- 자사 `모본주식회사` 가 거래처로 등록돼 연락처 6·업무 272건 (사내 업무 기록으로 보임). (정정: 처음에 548건이라 한 것은 중복 집계)
- 운영 ERP 고객 목록은 이 PC 에 없음 → 운영 고객과의 매칭은 운영 고객 목록(엑셀 내려받기)을 받아야 확인 가능.
