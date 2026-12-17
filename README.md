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

## 테스트

```powershell
cd backend
.venv\Scripts\python -X utf8 tests\run_tests.py        # 전체 (임시 DB, 포트 8765)
.venv\Scripts\python -X utf8 tests\run_tests.py 20     # 번호로 고르기
```
