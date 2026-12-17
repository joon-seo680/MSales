"""M.SALES 서버. `/api/...` 와 빌드된 화면(frontend/dist)을 함께 내보낸다 (main 과 같은 구조)."""
from contextlib import asynccontextmanager
import logging
import re
import threading

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

from . import config, erp_link, pdf
from . import targets  # noqa: F401  (첨부파일·글이 붙은 자료를 지울 때의 처리 등록)
from .clock import today_kst
from .database import Base, SessionLocal, engine, is_sqlite
from .models import AppSetting, User
from .routers import (
    auth, customers, export, logs, materials, sales, sales_account, sales_calendar, sales_chatter, sales_deals, sales_docs, sales_exportdocs,
    sales_files, sales_import, sales_insight, sales_mgmt, sales_reportbuilder, sales_search, sales_service, sales_team, users,
)
from .security import hash_password


def alembic_upgrade() -> None:
    """PostgreSQL: 스키마는 Alembic(backend/migrations)으로 최신 버전까지 올린다."""
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(config.BASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(config.BASE_DIR / "migrations"))
    command.upgrade(cfg, "head")


def init_db() -> None:
    if is_sqlite:  # 시험용 임시 DB
        config.ROOT_DIR.joinpath("data").mkdir(exist_ok=True)
        Base.metadata.create_all(engine)
    elif config.ERP_LINK:  # ERP DB: 구조 변경(Alembic)을 절대 하지 않는다
        erp_link.setup(engine, Base.metadata)
    elif config.DB_AUTO_MIGRATE:
        alembic_upgrade()
    with SessionLocal() as db:
        if db.get(AppSetting, "login_tracking_since") is None:
            db.add(AppSetting(key="login_tracking_since", value=today_kst().isoformat()))
        if db.scalar(select(User).limit(1)) is None and config.ADMIN_INITIAL_PASSWORD:
            db.add(User(username=config.ADMIN_USERNAME, name="관리자", role="admin",
                        password_hash=hash_password(config.ADMIN_INITIAL_PASSWORD)))
        if config.ERP_LINK and config.ADMIN_INITIAL_PASSWORD and db.scalar(select(User).where(User.password_hash != "").limit(1)) is None:
            # ERP 사용자의 비밀번호는 볼 수 없어 M.SALES 비밀번호를 따로 둔다. 아무도 없으면 관리자 것만 처음 값으로
            if admin := db.scalar(select(User).where(User.username == config.ADMIN_USERNAME)):
                admin.password_hash = hash_password(config.ADMIN_INITIAL_PASSWORD)
        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    config.check_secret_key()
    init_db()
    threading.Thread(target=pdf.warm_up, daemon=True).start()  # 첫 PDF 가 늦지 않게, 서버 시작은 기다리지 않음
    yield


_docs = config.ENABLE_API_DOCS  # API 문서(/docs·/redoc·/openapi.json)는 개발할 때만
app = FastAPI(title="M.SALES", lifespan=lifespan, docs_url="/docs" if _docs else None, redoc_url="/redoc" if _docs else None,
              openapi_url="/openapi.json" if _docs else None)
log = logging.getLogger("erp")


@app.exception_handler(IntegrityError)
def _integrity_error(_: Request, e: IntegrityError):
    """DB 제약 위반을 500 대신 한국어 안내로 (예: 동시에 저장해 같은 번호·코드가 겹침)."""
    msg = str(e.orig)
    log.warning("DB 제약 위반: %s", msg)
    if "UNIQUE" in msg.upper():
        detail = "같은 번호나 코드가 이미 있습니다. 다른 사용자가 방금 저장했을 수 있으니 화면을 새로고침한 뒤 다시 저장하세요."
    elif "FOREIGN KEY" in msg.upper():
        detail = "연결된 자료가 없거나 다른 자료에서 사용 중이라 저장할 수 없습니다. 화면을 새로고침한 뒤 다시 확인하세요."
    else:
        detail = "필수 값이 비어 있거나 저장할 수 없는 값이 있습니다. 입력 내용을 확인하세요."
    return JSONResponse({"detail": detail}, status_code=409)


@app.exception_handler(OperationalError)
def _operational_error(_: Request, e: OperationalError):
    """다른 사용자의 긴 저장(일괄 업로드 등)이 끝나지 않아 기다리다 실패한 경우."""
    msg = str(e.orig)
    if "locked" in msg or "busy" in msg:
        log.warning("DB 잠금 대기 초과: %s", msg)
        return JSONResponse({"detail": "다른 사용자의 저장 작업이 길어져 처리하지 못했습니다. 잠시 뒤 다시 시도하세요."},
                            status_code=503)
    log.error("DB 오류: %s", msg)
    return JSONResponse({"detail": "데이터베이스 오류가 발생했습니다. 관리자에게 알려 주세요."}, status_code=500)


@app.exception_handler(ProgrammingError)
def _programming_error(_: Request, e: ProgrammingError):
    """ERP DB 에 붙어 쓸 때 (ERP_LINK): 접속 계정이 고칠 수 없는 자료 (ERP 사용자 등)."""
    if getattr(e.orig, "sqlstate", None) == "42501":
        log.warning("DB 권한 없음: %s", e.orig)
        return JSONResponse({"detail": "이 정보는 ERP(M.MFG)에서만 등록하거나 바꿀 수 있습니다."}, status_code=403)
    if config.ERP_LINK and getattr(e.orig, "sqlstate", None) == "42P01":  # ERP 자료를 새로 채워 msales_ 표가 사라짐 → 다시 만든다
        log.warning("msales_ 표가 없어 다시 만듦: %s", e.orig)
        init_db()
        return JSONResponse({"detail": "ERP 자료가 새로 채워져 M.SALES 표를 다시 만들었습니다. 다시 시도하세요."}, status_code=503)
    log.error("DB 오류: %s", e.orig)
    return JSONResponse({"detail": "데이터베이스 오류가 발생했습니다. 관리자에게 알려 주세요."}, status_code=500)


# 화면 주소와 겹치는 것이 없도록 새 기능은 저마다 다른 경로를 쓴다 (목록은 MERGE_NOTES.md 3번)
for r in (auth, users, logs, export, customers, materials, sales, sales_account, sales_docs, sales_mgmt, sales_service, sales_import, sales_insight, sales_team,
          sales_deals, sales_exportdocs, sales_files, sales_reportbuilder, sales_calendar, sales_chatter, sales_search):
    app.include_router(r.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"ok": True}


_build_cache: dict = {}


@app.get("/api/version")
def version():
    """지금 서버에 올라간 화면 빌드 (index.html 이 불러오는 JS 파일 경로).
    열려 있는 화면이 자기 것과 비교해서 다르면 '업데이트되었습니다' 안내를 띄운다. 로그인 없이 조회."""
    index = config.FRONTEND_DIST / "index.html"
    try:
        mtime = index.stat().st_mtime
    except OSError:
        return {"build": None}
    if _build_cache.get("mtime") != mtime:
        m = re.search(r'<script[^>]*type="module"[^>]*src="([^"]+)"', index.read_text(encoding="utf-8"))
        _build_cache.update(mtime=mtime, build=m.group(1) if m else None)
    return {"build": _build_cache["build"]}


# 빌드된 React 화면 제공 (npm run build 후). 개발 중에는 Vite 개발서버(5174)를 사용.
if config.FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        file = (config.FRONTEND_DIST / path).resolve()
        if path and file.is_file() and file.is_relative_to(config.FRONTEND_DIST.resolve()) and file.name != "index.html":
            # 휴대폰 앱(PWA): 앱 설정·서비스 워커는 늘 새로 받게 (바꾼 내용이 바로 반영되도록)
            if file.suffix == ".webmanifest":
                return FileResponse(file, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})
            if file.name == "sw.js":
                return FileResponse(file, media_type="text/javascript", headers={"Cache-Control": "no-cache"})
            return FileResponse(file)
        # index.html 은 캐시하지 않음: 새로고침하면 항상 새 빌드를 받도록
        return FileResponse(config.FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-cache"})
