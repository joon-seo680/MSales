"""회귀 테스트 실행기.

묶음마다 새 임시 DB 로 테스트 서버(포트 8765)를 띄우고 test_*.py 를 차례로 실행한다. 실제 DB·서버는 건드리지 않는다.
서버와 테스트 모두 TZ=UTC 로 돈다 (AWS 와 같은 조건).

  python -X utf8 tests/run_tests.py            # 전부
  python -X utf8 tests/run_tests.py 10 12      # 이 번호가 든 묶음만
  python -X utf8 tests/run_tests.py -v         # 실패하면 출력 전체

PostgreSQL 에서 돌리기: ERP_TEST_PG 에 서버 주소(postgresql+psycopg://사용자@호스트:포트)를 주면
묶음마다 새 DB(msales_test_N)를 만들어 Alembic 으로 스키마를 올린 뒤 같은 테스트를 돌린다.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
PY = sys.executable
PORT = int(os.environ.get("ERP_TEST_PORT", "8765"))  # 다른 실행과 겹치면 바꿈
ERP = os.environ.get("ERP_TEST_ERP", "")  # mmfg-erp/backend 폴더: 그 표 구조를 가진 DB 에 ERP_LINK 로 붙여서 시험 (ERP_TEST_PG 도 필요)
PG = os.environ.get("ERP_TEST_PG", "").rstrip("/")  # 비우면 SQLite

# 같은 DB 를 함께 쓰는 묶음 (앞 테스트가 만든 자료를 뒤 테스트가 씀). 두 번째 값은 그 묶음만의 환경변수
SUITES = [
    (["test_10_crm"], {}),
    (["test_11_quotes"], {}),
    (["test_12_mgmt"], {}),
    (["test_13_service"], {}),
    (["test_14_insight"], {}),
    (["test_15_team"], {}),
    (["test_17_session"], {}),
    (["test_18_security"], {}),
    (["test_20_deals"], {}),
    (["test_21_exportdocs"], {}),
    (["test_22_files"], {}),
    (["test_23_calendar_projects"], {}),
    (["test_24_chatter"], {}),
    (["test_25_report_builder"], {}),
    (["test_26_search_dashboard"], {}),
    (["test_27_concurrency"], {}),
    (["test_32_account_detail"], {}),
    # 시간대: 한국은 새 날·새 달인데 UTC 는 아직 전날·전달인 시각
    (["test_30_kst_midnight"], {"CLOCK_FIXED_UTC": "2026-12-14T15:30:00+00:00"}),  # 한국 12-15 00:30
    (["test_31_kst_month"], {"CLOCK_FIXED_UTC": "2026-12-31T23:59:00+00:00"}),  # 한국 2027-01-01 08:59
]
# 서버 없이 바로 실행하는 테스트
DIRECT = ["test_01_clock", "test_02_rules", "test_03_schema", "test_16_s3_storage"]


def wait_up(proc) -> bool:
    for _ in range(60):
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=2)
            return True
        except Exception:
            time.sleep(0.5)
    return False


def run_file(name: str, env: dict, verbose: bool) -> bool:
    t0 = time.time()
    r = subprocess.run([PY, "-X", "utf8", str(HERE / f"{name}.py")], cwd=BACKEND, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0 and "ALL PASSED" in r.stdout
    print(f"  {'PASS' if ok else 'FAIL'}  {name}  ({time.time() - t0:.1f}s)")
    if not ok:
        out = (r.stdout + r.stderr).strip().splitlines()
        for line in (out if verbose else out[-25:]):
            print("        " + line)
    return ok


def pg_db(i: int) -> str:
    """묶음용 빈 PostgreSQL DB 를 새로 만듦."""
    import psycopg
    name = f"msales_test_{i}"
    with psycopg.connect(PG.replace("+psycopg", "") + "/postgres", autocommit=True) as c:
        c.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        c.execute(f"CREATE DATABASE {name}")
    return link_db(name) if ERP else f"{PG}/{name}"


def link_db(name: str) -> str:
    """ERP 의 표가 있는 DB. 권한은 실제 접속 계정(mmfg_dev)과 같게 하되, 시험이 사용자·생산지시를 만들 수 있게만 풀어 준다."""
    import psycopg
    subprocess.run([PY, "-c", "import app.models; from app.database import Base, engine; Base.metadata.create_all(engine)"], cwd=ERP, check=True,
                   env={**os.environ, "DATABASE_URL": f"{PG}/{name}", "SECRET_KEY": "x" * 40, "PYTHONDONTWRITEBYTECODE": "1"})
    with psycopg.connect(PG.replace("+psycopg", "") + "/" + name, autocommit=True) as c:
        if not c.execute("SELECT 1 FROM pg_roles WHERE rolname = 'link_test'").fetchone():
            c.execute("CREATE ROLE link_test LOGIN PASSWORD 'link_test'")
        c.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO link_test")
        c.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO link_test")
        c.execute("REVOKE SELECT ON users FROM link_test")
        c.execute("GRANT SELECT (id, username, name, name_en, department, email, role, position, is_active, created_at, last_login_at) ON users TO link_test")
        c.execute("ALTER TABLE users ALTER password_hash DROP NOT NULL")
        for col in ("bom_id", "bom_version", "material_warehouse_id", "output_warehouse_id"):
            c.execute(f"ALTER TABLE production_orders ALTER {col} DROP NOT NULL")
        c.execute("GRANT CREATE ON SCHEMA public TO link_test")
    return f"{PG.split('://')[0]}://link_test:link_test@{PG.split('@')[1]}/{name}"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    verbose = "-v" in sys.argv
    pick = lambda names: not args or any(a in n for n in names for a in args)  # noqa: E731
    work = Path(tempfile.mkdtemp(prefix="msales_tests_"))
    base_env = {**os.environ, "TZ": "UTC", "SECRET_KEY": "test-only-secret-key-0123456789abcdef", "ADMIN_INITIAL_PASSWORD": "testpass123", 
                "COMPANY_BIZ_NO": "000-00-00000", "PYTHONIOENCODING": "utf-8",
                "ERP_TEST_BASE": f"http://127.0.0.1:{PORT}/api"}
    for k in ("SMTP_HOST", "GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET"):
        base_env[k] = ""  # 테스트에서 메일이 나가지 않게
    results = []
    try:
        for i, (suite, extra) in enumerate(SUITES):
            if not pick(suite):
                continue
            db = work / f"s{i}.db"
            files = work / f"files{i}"
            env = {**base_env, "DATABASE_URL": pg_db(i) if PG else f"sqlite:///{db.as_posix()}", "FILES_DIR": str(files)}
            if ERP:
                env["ERP_LINK"] = "1"
            if base_env.get("FILES_BACKEND") == "s3":  # 첨부를 S3(시험용 버킷)에: 묶음마다 다른 접두어
                env["S3_PREFIX"] = f"test{i}/files"
            env.update(MAIL_OUTBOX=str(work / f"outbox{i}"), GRAPH_SEND_AS_USER="0", **extra)  # 메일을 보내지 않고 폴더에 남김
            print(f"[{i + 1}] {' '.join(suite)}")
            log = open(work / f"server{i}.log", "w", encoding="utf-8")
            srv = subprocess.Popen([PY, "-m", "uvicorn", "app.main:app", "--port", str(PORT)], cwd=BACKEND, env=env,
                                   stdout=log, stderr=subprocess.STDOUT)
            try:
                if not wait_up(srv):
                    print("  FAIL  테스트 서버가 뜨지 않음:", (work / f"server{i}.log"))
                    results += [(n, False) for n in suite]
                    continue
                for name in suite:
                    results.append((name, run_file(name, env, verbose)))
            finally:
                srv.terminate()
                try:
                    srv.wait(10)
                except subprocess.TimeoutExpired:
                    srv.kill()
                log.close()
        for name in DIRECT:
            if pick([name]):
                print(f"[직접] {name}")
                env = {**base_env, "ERP_TEST_WORK": str(work)}
                results.append((name, run_file(name, env, verbose)))
    finally:
        failed = [n for n, ok in results if not ok]
        print()
        print(f"{len(results) - len(failed)}/{len(results)} 통과" + (f" · 실패: {', '.join(failed)}" if failed else " · ALL PASSED"))
        if not failed:
            shutil.rmtree(work, ignore_errors=True)
        else:
            print("임시 폴더(서버 로그):", work)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
