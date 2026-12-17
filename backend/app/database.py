from contextlib import contextmanager

from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import DATABASE_URL, ERP_LINK

is_sqlite = DATABASE_URL.startswith("sqlite")
engine = create_engine(
    DATABASE_URL,
    # timeout: 다른 요청이 쓰는 중이면 이만큼(초) 기다렸다가 씀 (기본 5초 → 짧으면 "database is locked")
    connect_args={"check_same_thread": False, "timeout": 30} if is_sqlite
    else {"connect_timeout": 10} if ERP_LINK else {},
    pool_pre_ping=ERP_LINK,  # ERP DB 를 새로 채우면 연결이 끊기므로 쓰기 전에 확인
)

# 쓰기용 엔진: 트랜잭션을 시작할 때 바로 쓰기 잠금을 잡는다 (SQLite BEGIN IMMEDIATE).
# "재고 읽기 → 검사 → 차감", "번호 읽기 → +1 → 저장" 이 다른 요청과 섞이지 않고 한 번에 하나씩 처리됨
# (마이너스 재고·같은 문서번호·결산 확정 중 들어온 거래 방지). 조회(GET)는 잠금 없이 동시에 읽는다.
# PostgreSQL 에는 BEGIN IMMEDIATE 가 없으므로 트랜잭션 시작 때 같은 역할의 잠금(advisory lock)을 잡는다 — 커밋·롤백하면 풀림.
write_engine = engine.execution_options(sqlite_begin="IMMEDIATE", erp_write_lock=True)
WRITE_LOCK_KEY = 4_008_000

if not is_sqlite:
    @event.listens_for(engine, "begin")
    def _pg_begin(conn):
        if conn.get_execution_options().get("erp_write_lock") and conn.dialect.name == "postgresql":
            conn.exec_driver_sql(f"SELECT pg_advisory_xact_lock({WRITE_LOCK_KEY})")

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")  # 여러 사용자가 동시에 읽을 때 잠금 완화
        cur.close()
        # 파이썬 sqlite3 는 기본으로 SELECT 앞에 트랜잭션을 열지 않아 읽기와 쓰기가 한 트랜잭션으로 묶이지 않는다.
        # 자동 BEGIN 을 끄고 아래 begin 이벤트에서 직접 BEGIN 을 보낸다 (SQLAlchemy 문서의 pysqlite 권장 방식)
        dbapi_conn.isolation_level = None

    @event.listens_for(engine, "begin")
    def _sqlite_begin(conn):
        mode = conn.get_execution_options().get("sqlite_begin", "")
        conn.exec_driver_sql(f"BEGIN {mode}".strip())

# 기본 세션(서버 시작 작업·MOVON 동기화 등)은 쓰기용. 화면 요청은 get_db 가 메서드에 따라 고른다
SessionLocal = sessionmaker(bind=write_engine, autoflush=False, expire_on_commit=False)

READ_METHODS = {"GET", "HEAD", "OPTIONS"}


class Base(DeclarativeBase):
    pass


def get_db(request: Request):
    db = SessionLocal(bind=engine if request.method in READ_METHODS else write_engine)
    try:
        yield db
    finally:
        db.close()


@contextmanager
def write_lock_released(db: Session):
    """오래 걸리는 바깥 작업(메일 발송·PDF 변환 등) 동안 쓰기 잠금을 놓는다.
    그 사이 다른 사용자가 저장할 수 있으므로, 블록 안에서는 읽기만 하고 저장은 블록이 끝난 뒤에 한다.
    블록에 들어가기 전에 바꾼 내용은 저장(commit)된다."""
    db.commit()
    db.bind = engine
    try:
        yield
    finally:
        db.rollback()  # 읽기 트랜잭션 끝 (바꾼 것은 없음)
        db.bind = write_engine
