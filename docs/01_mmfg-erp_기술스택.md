# 01. mmfg-erp 기술 스택 (병합의 기준)

출처: `mmfg-erp/README.md`, `mmfg-erp/CLAUDE.md`, `backend/requirements*.txt`, `Dockerfile` (2026-12-14 작성, 2026-12-15 main `430e2be` 기준으로 고침)

## 한눈에
| 층 | 기술 | 위치 |
|---|---|---|
| 화면 | **React 18 + Vite + Tailwind CSS** (JavaScript, JSX) | `frontend/src/pages/*.jsx`(M.MFG), `frontend/src/sales/`(M.SALES), API 호출 `src/api.js` |
| 서버 | **Python 3.12 + FastAPI + SQLAlchemy 2 + Pydantic 2**, uvicorn | `backend/app/` — 진입점 `main.py`, 라우터 `routers/*.py`(모두 `/api` 접두어) |
| DB | **PostgreSQL 17** (운영, 2026-12-11 SQLite 에서 전환) + **Alembic** 마이그레이션 | `backend/migrations/versions/` (main 0001~0011, kyw 이관 표 0012) |
| 인증 | 아이디·비밀번호 + **JWT**(pyjwt), 역할별 권한표 | `app/deps.py` 의 `PERMISSIONS` |
| 출력 | PDF: reportlab (기본 글꼴에 없는 글자는 대체 글꼴로: Windows arial·msgothic·msyh·seguisym, Linux DejaVu·Droid Sans Fallback·Symbola — `kyw` 브랜치 2026-12-15), 엑셀: openpyxl, 엑셀→PDF: Windows=Excel / Linux=LibreOffice, 화면→PDF: Edge·Chrome·Chromium | `pdf.py`, `excel.py`, `quote_pdf.py`, `export_docs.py` |
| 시간대 | 지금은 한국 시각을 시간대 없이 저장. Linux 에서는 `config.py` 가 프로세스를 `Asia/Seoul` 로 바꿈. **AWS 에서는 서버·DB 를 UTC 로** 바꿔야 함 → [13](13_시간대_KST_UTC.md) | `config.py`, `Dockerfile` `TZ` |
| 메일 | SMTP 또는 Microsoft 365(Graph) | `.env` 의 `MAIL_METHOD` |
| 첨부 파일 | 로컬 폴더 ↔ **S3** 를 같은 방식으로 | `app/storage.py` (`FILES_BACKEND=local|s3`) |
| 외부 연동 | MOVON 발주현황 동기화 | `movon_sync.py` |
| 테스트 | 자체 테스트 묶음 (임시 DB, 포트 8765) | `backend/tests/run_tests.py` |

고정 버전(`requirements.txt`, 운영 Python 3.12 기준): fastapi 0.161.1, starlette 1.9.0, pydantic 2.14.1, uvicorn 0.54.0, sqlalchemy 2.1.6, pyjwt 2.15.1, reportlab 5.1.0, openpyxl 3.1.5, pdfplumber, pypdf.
AWS 용 추가(`requirements-aws.txt`): alembic 1.20.1, psycopg 3.3.10, boto3.

## 구조
- 한 서버가 API(`/api/...`)와 빌드된 화면(`frontend/dist`)을 함께 내보낸다 → 포트 하나(운영 8000)로 동작.
- 사이트 두 개: **M.MFG**(구매·생산·재고·원가) / **M.SALES**(영업, `/sales`). 같은 로그인, **역할**에 따라 이동. 영업 역할은 M.SALES 만.
- 데이터 모델 66개 표 (`backend/app/models.py`). M.SALES 표는 `sales_*` 접두어. 거래처는 M.MFG 고객(`customers`)과 **같은 자료**이고 영업정보만 `sales_accounts` 에 따로 둔다.
- 서버 시작 시 PostgreSQL 이면 Alembic 으로 DB 를 최신으로 올림(`DB_AUTO_MIGRATE`, 기본 1).

## 지켜야 할 코드 규칙 (병합 기능도 동일하게)
- 화면 문구·오류 메시지는 **한국어**, 기존 화면 스타일을 따른다.
- 변경·삭제는 `audit.py` 로 **변경이력**을 남긴다. 사용 중인 자료는 삭제 대신 사용중지.
- 저장 요청(GET 이외)은 **쓰기 잠금**을 잡고 시작(`database.py`). 메일·PDF 같은 긴 작업은 `write_lock_released(db)` 안에서.
- 문서번호는 `numbering.py` 만 쓴다 (예: 견적 `QT-YYYYMM-NNNN`, 설계 중인 PI `PI-YYYYMM-NNNN`). 월은 KST 기준.
- 동시 수정 방지 version 번호(`versioning.py`).
- DB 컬럼 추가 시 **Alembic 마이그레이션 + `main.py` 의 `ADDED_COLUMNS`(SQLite)** 두 곳 모두.
- 재고 규칙: 삭제 대신 반대 거래, 마이너스 재고 금지, 결산 확정월 잠금.
- 새 기능은 `tests/test_NN_이름.py` 추가 + README 해당 단계 갱신.

## 운영 방식 (지금)
- 사내 PC 한 대(`F:\ERP`)에서 작업 스케줄러로 자동 실행(`server_loop.bat`, 포트 8000), PostgreSQL 포트 5433.
- 매일 23:00 `tools\backup_db.py` → OneDrive 백업.
- 외부 접속은 Tailscale.
- 저장소 규칙: 기본 브랜치 `main` (main 작업자가 커밋·push). **이 폴더 작업자는 main 에 커밋·push 하지 않고 `feature/MSales/kyw` 에서만** 작업, main 에는 패치로 전달.

## AWS 준비 상태 (README "AWS(Linux) 서버로 옮길 때")
- `Dockerfile`: 화면 빌드(node 20) + Python 3.12 + Chromium + LibreOffice + 나눔고딕(kyw 패치 0004 로 DejaVu·Droid Sans Fallback·Symbola 추가), 워커 1개, `/api/health` 헬스체크. 맑은 고딕·굴림은 Windows 라이선스라 이미지에 넣지 않음.
- `docker-compose.yml`: PostgreSQL 16 + 앱, `http://localhost:8080` (빈 DB, admin / admin1234) — **로컬 테스트에 이것을 그대로 쓴다.**
- 설정은 모두 환경변수(`backend/.env.example`): `DATABASE_URL`, `SECRET_KEY`(32자 이상 필수), `FILES_BACKEND=s3`, `S3_BUCKET`, `MOVON_SYNC_IN_SERVER=0` 등.
- 전제: HTTPS 는 ALB + ACM, 회사 IP 만 허용. MOVON 이 사내망이면 AWS 에서 닿을 길(VPN 등) 필요.
- 이전 전 확인할 것: LibreOffice 로 만든 서류(CI·PL 등)가 Excel 과 같게 나오는지.
