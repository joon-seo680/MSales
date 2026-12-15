# 시간대: 서버는 UTC, 사람이 보는 날짜는 KST (2026-12-15)

## 요구
AWS 에서는 서버(EC2·ECS 컨테이너)와 DB(RDS)를 **UTC** 로 둔다. 화면과 업무 날짜는 지금처럼 **한국 시간(KST, UTC+9)** 이다.

## 지금 main
- **시각 칸 90개**(`created_at`, `approved_at` 등)가 모두 시간대 없는 `DateTime` 이다. 값은 **한국 시각**이다.
- 이 값을 만드는 `datetime.now()` 가 91곳, `date.today()` 가 63곳 있다. SQL `now()` 는 쓰지 않는다.
- `backend/app/config.py` 가 Linux 에서는 프로세스 시간대를 `Asia/Seoul` 로 바꾼다(`time.tzset()`). Windows 에서는 PC 시간대를 그대로 쓴다.
- `Dockerfile` 에도 `TZ=Asia/Seoul` 이 있다.
- 2026-12-11 에 Windows 에서 TZ 처리가 잘못되어 기록 시각이 9시간 늦게 저장된 사고가 있었다. 이 사고 뒤에 `test_44_timezone` 이 생겼다.
- 화면의 `fmtDateTime` 은 시간대 없는 문자열을 브라우저 시각으로 읽는다. 지금은 값이 한국 시각이라서 맞게 보인다.
- 로그인 토큰(JWT)은 이미 UTC 로 만든다.
- SF 이관 도구는 Salesforce 의 UTC 시각에 9시간을 더해(`kst()`) main 의 방식에 맞춘다.

즉 **지금은 "한국 시각을 시간대 없이 저장"** 하고 있다. 사내 Windows PC 에서는 이 방식에 문제가 없다. 그러나 서버를 UTC 로 두면 아래 표의 문제가 생긴다.

## 9시간 차이가 문제가 되는 곳
KST 00:00~08:59 에는 UTC 날짜가 **아직 전날**이다. 매달 1일 오전 9시 전이라면 UTC 로는 **아직 지난달**이다.

| 구분 | 어떻게 다뤄야 하나 | 예 | UTC 서버에서 지금 코드가 하는 일 |
|---|---|---|---|
| 시각 (언제 일어났나) | UTC 로 저장, `timestamptz` | 작성·승인·선적 체크 시각, 로그인 | 시간대 없는 값이라 KST 인지 UTC 인지 알 수 없음 |
| 업무 날짜 | **KST 기준 오늘**, `date` 칸 | 견적일, 출고일, 선적 완료일, 입금 기한 | `date.today()` 가 오전 9시 전이면 전날 |
| 문서 번호의 월 | KST 월 | `QT-202612-0001`, `PI-202612-0001`, `PO2612…` | 1일 오전 9시 전에 지난달 번호 |
| 결산 잠금·월 마감 | KST 월 | 매입마감, 결산 잠금 | 지난달로 판정 |
| 기한 계산 | KST 날짜끼리 | 잔금 D-n, 기한 경과 N일 (docs/12) | 하루 틀어짐 |
| 정해진 시각 작업 | KST 시각으로 비교 | 영업 아침 요약 메일 `SALES_DIGEST_HOUR` | `datetime.now().hour` 가 9시간 늦게 맞음 |
| 기간 조회 | KST 하루를 UTC 구간으로 바꿔 조회 | "12-15 하루" = 12-14 15:00Z ~ 12-15 15:00Z | 경계 9시간 어긋남 |
| 화면 표시 | API 는 `+00:00` 을 붙여 보내고, 화면은 `Asia/Seoul` 로 표시 | 목록·상세의 시각 | 시간대 없는 UTC 를 브라우저가 KST 로 읽어 9시간 이르게 보임 |
| 엑셀·PDF 출력 시각 | KST 로 바꿔 찍음 | "출력일시 …" | UTC 가 찍힘 |

## 코드 규칙 (main·형준·kyw 공통, Claude 가 지킬 형태)
1. `datetime.now()`·`date.today()`·`datetime.utcnow()` 를 직접 쓰지 않는다. 한 파일(예: `app/clock.py`)에 둔 함수만 쓴다.
   - `now_utc()` → `datetime.now(timezone.utc)`. 시각 칸에 저장할 때 쓴다.
   - `today_kst()` → `datetime.now(ZoneInfo("Asia/Seoul")).date()`. 업무 날짜·문서 번호·마감·기한에 쓴다.
   - `to_kst(dt)` → 화면·엑셀·PDF·메일에 찍을 때 쓴다.
2. 시각 칸은 `DateTime(timezone=True)` 로 둔다. 업무 날짜는 `Date` 로 두고 시간대를 붙이지 않는다.
3. D-n·기한 경과 같은 계산은 `today_kst()` 와 `date` 칸끼리만 한다. 시각 칸을 날짜로 자를 때는 먼저 KST 로 바꾼다.
4. SQL 의 `now()`·`CURRENT_DATE` 를 쓰지 않는다. DB 세션 시간대는 UTC(RDS 기본)로 둔다.
5. API 는 시각을 `+00:00`(또는 `Z`)가 붙은 ISO 형식으로 보낸다. 화면은 `toLocaleString('ko-KR', { timeZone: 'Asia/Seoul' })` 로 표시한다. 해외에서 접속한 영업 담당자에게도 같은 값이 보이게 하기 위해서다.
6. 화면의 날짜 입력 기본값(오늘)도 `Asia/Seoul` 기준으로 만든다.
7. Windows 에서 `ZoneInfo("Asia/Seoul")` 를 쓰려면 pip 패키지 `tzdata` 가 필요하다. `requirements` 에 넣는다.
8. 테스트는 프로세스 시간대를 UTC 로 두고 돌린다. "KST 00:30 = 전날 15:30Z", "매달 1일 08:59 KST" 처럼 시계를 고정한 경우를 포함한다.

## 전환 순서 (main 에 넣을 때)
운영 코드라서 main 작업자가 결정하고 적용한다. kyw 는 Docker(UTC)에서 먼저 시험해서 패치로 넘길 수 있다.

1. `app/clock.py` 를 만들고 154곳을 이 함수로 바꾼다. 아직 저장 방식은 그대로(KST)여서 화면 동작이 같다.
2. 화면 표시를 `timeZone: 'Asia/Seoul'` 로 고정한다. 동작은 같다.
3. Alembic 마이그레이션으로 시각 칸을 `timestamptz` 로 바꾼다. 이때 기존 값은 KST 이므로 `ALTER … TYPE timestamptz USING col AT TIME ZONE 'Asia/Seoul'` 로 **한 번만** 변환한다. 날짜(`date`) 칸은 건드리지 않는다.
4. `now_utc()` 가 UTC 를 돌려주게 바꾼다. `config.py` 의 `tzset`, `Dockerfile` 의 `TZ=Asia/Seoul` 을 지운다. `test_44` 를 새 규칙에 맞게 고친다.
5. SF 이관 도구의 `kst()` 는 UTC 값을 그대로 넣도록 바꾼다. 이관을 3번 **전에** 했다면 3번의 변환이 이관 자료도 함께 UTC 로 바꾸므로 따로 할 일이 없다.

3번과 4번은 같은 배포에 넣는다. 둘 사이에 저장된 값은 KST 인지 UTC 인지 구별할 수 없기 때문이다.

## 정해야 할 것
- 전환 시점: 지금 Windows 운영 중에 할지, AWS 로 옮기는 날 운영 DB 를 옮기면서 한 번에 할지.
- 해외 사용자에게도 KST 로 보여 줄지(권장), 아니면 접속한 곳의 시각으로 보여 줄지.
