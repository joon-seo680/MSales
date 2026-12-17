# M.SALES

영업관리 앱. React 18 + Vite + Tailwind / FastAPI + SQLAlchemy 2 / PostgreSQL(개발은 SQLite).
나중에 mmfg-erp 와 합친다. 지킬 규칙은 `docs/11_형준_repo_CLAUDE.md`, 다른 점은 `MERGE_NOTES.md`.

**`sf_migration_Data/` 는 실제 고객 개인정보라 커밋하지 않는다** (`.gitignore` 에 있음).

## 실행 (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt   # PostgreSQL·S3 를 쓰면 requirements-aws.txt 도
.venv\Scripts\python tools\make_env.py                    # .env 와 첫 관리자 비밀번호
cd ..\frontend; npm install; npm run build; cd ..\backend
.venv\Scripts\python -X utf8 -m uvicorn app.main:app --port 8100
```

http://127.0.0.1:8100. 화면만 고칠 때는 `frontend` 에서 `npm run dev` (5174, API 는 8100 으로 넘김).

가상 자료 넣기 (빈 DB 에서만, 서버를 켠 채로):

```powershell
$env:DEMO_ADMIN_PASSWORD = "관리자 비밀번호"
.venv\Scripts\python -X utf8 tools\seed_demo.py
```

## Salesforce 자료 이관 (로컬 확인용)

```powershell
cd backend
$src = "..\sf_migration_Data\SF이관_20261215\2_salesforce_backup"
.venv\Scripts\python -X utf8 tools\import_salesforce.py --src $src --report ..\data\sf_import_report           # 시험 실행 (되돌림)
.venv\Scripts\python -X utf8 tools\import_salesforce.py --src $src --report ..\data\sf_import_report --apply   # 실제로 넣기
```

`data/` 에 실제 개인정보가 들어간다. 커밋하거나 밖으로 보내지 않는다 (`.gitignore` 에 있음).

## ERP DB 연결 (`ERP_LINK=1`)

ERP(mmfg-erp) 테스트 DB 를 바로 바라보게 한다. ERP 표의 구조는 바꾸지 않고, 이름이 `msales_` 로 시작하는 표와 뷰만 더해 쓴다
(`backend/app/erp_link.py`). ERP 에 없는 표·칸은 `msales_` 표에, 시각은 뷰가 한국 시각 ↔ UTC 로 바꾼다. 운영 DB 에는 붙이지 않는다.

1. 접속 계정에 새 표를 만들 권한이 있어야 한다 (`GRANT CREATE ON SCHEMA public`).
2. `backend/.env` 에 `DATABASE_URL=postgresql+psycopg://계정:비밀번호@호스트:포트/erp` 와 `ERP_LINK=1`. 서버를 켜면 표와 뷰를 만든다.
3. ERP 사용자의 비밀번호는 볼 수 없어 M.SALES 비밀번호를 따로 둔다. 처음에는 `ADMIN_INITIAL_PASSWORD` 가 관리자 비밀번호가 되고, 나머지는 관리자가 [사용자] 화면에서 정한다.

- 사용자 등록·수정과 생산지시 등록은 ERP 에서만 된다. 거래처·리드·기회·견적·수주·활동은 양쪽에서 같은 자료를 고친다.
- ERP 자료를 새로 채우면(`refresh_test.sh`) `msales_` 표도 지워진다. 표는 자동으로 다시 만들지만 안의 자료(비밀번호·노트·일정·프로젝트·리드 국가 등)는 사라진다.
- ERP 가 뷰에서 쓰는 칸을 지우거나 형식을 바꾸면 뷰 때문에 막힌다. 그때는 `msales_` 뷰를 지우고 ERP 를 올린 뒤 이 서버를 다시 켠다.
- 로컬 DB 로 되돌리기: `.env` 에서 `DATABASE_URL` 을 비우고 `ERP_LINK=0`.
- 시험: `ERP_TEST_PG`(관리자 주소)와 `ERP_TEST_ERP`(mmfg-erp/backend 폴더)를 주고 `tests/run_tests.py`.

## 테스트

```powershell
cd backend
.venv\Scripts\python -X utf8 tests\run_tests.py        # 전체 (임시 DB, 포트 8765)
.venv\Scripts\python -X utf8 tests\run_tests.py 20     # 번호로 고르기
```
