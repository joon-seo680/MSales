"""Alembic 으로 만든 스키마가 models.py 와 같은지 (임시 SQLite). PostgreSQL 은 ERP_TEST_PG 로 전체 테스트를 돌릴 때 Alembic 을 거친다."""
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
tmp = Path(os.environ.get("ERP_TEST_WORK") or tempfile.mkdtemp()) / "schema.db"
os.environ["DATABASE_URL"] = f"sqlite:///{tmp.as_posix()}"
sys.path.insert(0, str(BACKEND))
from common import check  # noqa: E402

from alembic import command  # noqa: E402
from alembic.autogenerate import compare_metadata  # noqa: E402
from alembic.config import Config  # noqa: E402
from alembic.migration import MigrationContext  # noqa: E402

from app.database import Base, engine  # noqa: E402

cfg = Config(str(BACKEND / "alembic.ini"))
cfg.set_main_option("script_location", str(BACKEND / "migrations"))
command.upgrade(cfg, "head")
with engine.connect() as c:
    diff = compare_metadata(MigrationContext.configure(c, opts={"compare_type": False}), Base.metadata)
check(not diff, f"마이그레이션 = 모델: {diff[:5]}")
engine.dispose()
print("ALL PASSED")
