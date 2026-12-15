"""Alembic 실행 환경: DB 주소는 app.config.DATABASE_URL, 비교 기준은 app.models 의 모델."""
from alembic import context

from app import models  # noqa: F401  (모든 테이블을 Base.metadata 에 등록)
from app.clock import UtcDateTime
from app.database import Base, engine

target_metadata = Base.metadata


def render_item(type_, obj, autogen_context):
    """UtcDateTime 은 마이그레이션에 표준 형식(timestamptz)으로 적는다 — 앱 코드에 매이지 않게."""
    if type_ == "type" and isinstance(obj, UtcDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def run_migrations_offline() -> None:
    context.configure(url=str(engine.url), target_metadata=target_metadata, literal_binds=True,
                      dialect_opts={"paramstyle": "named"}, compare_type=True, render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, compare_type=True, render_item=render_item,
                          render_as_batch=conn.dialect.name == "sqlite")  # SQLite 는 ALTER 가 약해 테이블 재생성 방식
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
