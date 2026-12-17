"""ERP(mmfg-erp) DB 에 함께 붙어 쓰기 (ERP_LINK=1). ERP 표의 구조는 하나도 바꾸지 않는다.

ERP 표 옆에 이름이 msales_ 로 시작하는 것만 만들고, 모델의 표 이름을 켤 때 그쪽으로 바꾼다. 화면·조회 코드는 그대로다.

- ERP 에 없는 표     → msales_<표> (ERP 표를 가리키는 외래키는 권한이 없어 걸지 않고, 지울 때의 처리는 뷰의 트리거가 한다)
- ERP 에 있는 표     → 뷰 msales_<표>. 시각은 한국 시각(시간대 없음) ↔ timestamptz 로 바꾸고,
                      ERP 에 없거나 볼 수 없는 칸은 msales_<표>_ext 에 둔다. 저장은 INSTEAD OF 트리거가 두 곳으로 나눈다
- 손댈 것이 없는 표   → ERP 표를 바로 쓴다 (code_sequences 등)

ERP 자료를 새로 채우면 msales_ 표도 지워진다 (README 의 'ERP DB 연결').
"""
import logging

from sqlalchemy import MetaData, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

from . import config
from .clock import UtcDateTime

log = logging.getLogger("erp")
PREFIX = "msales_"
DIALECT = postgresql.dialect()
# ERP 에 있어도 M.SALES 쪽에 따로 두는 칸 (이 계정은 ERP 사용자를 고칠 수 없다)
OWN_COLUMNS = {"users": {"last_login_at"}}
# 값이 없을 때 모델이 기대하는 기본값
EXT_DEFAULTS = {("users", "password_hash"): "''", ("users", "failed_logins"): "0", ("users", "sales_digest"): "false",
                ("sales_leads", "is_unread"): "false"}

_blocked: dict[str, list[str]] = {}  # ERP 에서 필수인데 M.SALES 가 모르는 칸이 있어 새로 만들 수 없는 표


def cannot_create(table: str) -> bool:
    """ERP 화면에서만 만들 수 있는 자료인가 (예: BOM·창고가 있어야 하는 생산지시)."""
    return config.ERP_LINK and bool(_blocked.get(table))


def _public(conn) -> dict[str, dict]:
    rows = conn.execute(text("""
        SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod) AS type, a.attnotnull, a.atthasdef OR a.attidentity <> '' AS has_default,
               has_column_privilege(c.oid, a.attnum, 'SELECT') AS readable,
               CASE WHEN a.attname = 'id' THEN pg_get_serial_sequence(format('%I.%I', 'public', c.relname), a.attname) END AS seq
        FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid
        WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r' AND a.attnum > 0 AND NOT a.attisdropped"""))
    out: dict[str, dict] = {}
    for r in rows:
        out.setdefault(r.relname, {})[r.attname] = r
    return out


def _type(col) -> str:
    return col.type.compile(DIALECT)


def _pk(t) -> str:
    pk = list(t.primary_key.columns)
    return pk[0].name if len(pk) == 1 else ""


def _own_tables(own):
    """M.SALES 에만 있는 표: 이름에 msales_ 를 붙이고 ERP 표로 가는 외래키를 뺀 사본."""
    md = MetaData()
    names = {t.key for t in own}
    copies = [t.to_metadata(md) for t in own]
    for copy in copies:
        for fk in list(copy.foreign_key_constraints):
            if fk.elements[0].target_fullname.split(".")[-2] not in names:
                copy.constraints.discard(fk)
                for el in fk.elements:
                    el.parent.foreign_keys.discard(el)
                    copy.foreign_keys.discard(el)
    out = md.sorted_tables  # 외래키를 다 찾은 뒤에 이름을 바꾼다
    for copy in out:
        for x in (*copy.indexes, *copy.constraints):
            if x.name:
                x.name = PREFIX + x.name
    for copy in out:
        copy.name = copy.fullname = PREFIX + copy.key
    return out


def _delete_rules(t, own, ext_fks) -> list[str]:
    """ERP 자료를 M.SALES 에서 지울 때: 딸린 M.SALES 자료를 함께 지우거나(CASCADE), 쓰이고 있으면 막는다."""
    out = []
    for o in own:
        for fk in o.foreign_key_constraints:
            el = fk.elements[0]
            if el.column.table is not t:
                continue
            col = el.parent.name
            if (fk.ondelete or "").upper() == "CASCADE":
                out.append(f"DELETE FROM {PREFIX}{o.key} WHERE {col} = OLD.{el.column.name};")
            else:
                out.append(f"IF EXISTS (SELECT 1 FROM {PREFIX}{o.key} WHERE {col} = OLD.{el.column.name}) THEN "
                           f"RAISE EXCEPTION 'foreign key: % 에서 사용 중', '{o.key}' USING ERRCODE = 'foreign_key_violation'; END IF;")
    for name, col, target in ext_fks:
        if target == t.key:
            out.append(f"IF EXISTS (SELECT 1 FROM {PREFIX}{name}_ext WHERE {col} = OLD.{_pk(t)}) THEN "
                       f"RAISE EXCEPTION 'foreign key: % 에서 사용 중', '{name}' USING ERRCODE = 'foreign_key_violation'; END IF;")
    return out


def _view_sql(t, pub: dict, ext: list, rules: list[str]) -> list[str]:
    name, pk = t.key, _pk(t)
    shared = [c for c in t.columns if c not in ext]
    kst = {c.name for c in shared if isinstance(c.type, UtcDateTime) and pub[c.name].type == "timestamp without time zone"}
    to_pub = lambda c: f"NEW.{c} AT TIME ZONE 'Asia/Seoul'" if c in kst else f"NEW.{c}"  # noqa: E731
    out = []
    if ext:
        out.append(f"CREATE TABLE IF NOT EXISTS {PREFIX}{name}_ext ({pk} {_type(t.c[pk])} PRIMARY KEY)")
        for c in ext:
            uniq = " UNIQUE" if c.unique else ""
            out.append(f"ALTER TABLE {PREFIX}{name}_ext ADD COLUMN IF NOT EXISTS {c.name} {_type(c)}{uniq}")
    sel = []
    for c in t.columns:
        if c in ext:
            d = EXT_DEFAULTS.get((name, c.name))
            sel.append(f"COALESCE(e.{c.name}, {d}) AS {c.name}" if d else f"e.{c.name}")
        else:
            sel.append(f"(p.{c.name} AT TIME ZONE 'Asia/Seoul') AS {c.name}" if c.name in kst else f"p.{c.name}")
    join = f" LEFT JOIN {PREFIX}{name}_ext e ON e.{pk} = p.{pk}" if ext else ""
    out.append(f"DROP VIEW IF EXISTS {PREFIX}{name}")
    out.append(f"CREATE VIEW {PREFIX}{name} AS SELECT {', '.join(sel)} FROM public.{name} p{join}")

    new_id = f"IF NEW.{pk} IS NULL THEN NEW.{pk} := nextval('{pub[pk].seq}'); END IF;" if pub[pk].seq else ""
    cols = [c.name for c in shared]
    ins = f"INSERT INTO public.{name} ({', '.join(cols)}) VALUES ({', '.join(to_pub(c) for c in cols)});"
    upd_cols = [c for c in cols if c != pk]
    changed = f"({', '.join('NEW.' + c for c in upd_cols)}) IS DISTINCT FROM ({', '.join('OLD.' + c for c in upd_cols)})"
    upd = f"IF {changed} THEN UPDATE public.{name} SET {', '.join(f'{c} = {to_pub(c)}' for c in upd_cols)} WHERE {pk} = OLD.{pk}; END IF;"
    ext_ins = ext_upd = ext_del = ""
    if ext:
        en = [c.name for c in ext]
        up = (f"INSERT INTO {PREFIX}{name}_ext ({pk}, {', '.join(en)}) VALUES (NEW.{pk}, {', '.join('NEW.' + c for c in en)}) "
              f"ON CONFLICT ({pk}) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in en)};")
        ext_ins = up
        ext_upd = f"IF ({', '.join('NEW.' + c for c in en)}) IS DISTINCT FROM ({', '.join('OLD.' + c for c in en)}) THEN {up} END IF;"
        ext_del = f"DELETE FROM {PREFIX}{name}_ext WHERE {pk} = OLD.{pk};"
    out.append(f"""CREATE OR REPLACE FUNCTION {PREFIX}{name}_io() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
  IF TG_OP = 'INSERT' THEN {new_id} {ins} {ext_ins} RETURN NEW;
  ELSIF TG_OP = 'UPDATE' THEN {upd} {ext_upd} RETURN NEW;
  ELSE {' '.join(rules)} DELETE FROM public.{name} WHERE {pk} = OLD.{pk}; {ext_del} RETURN OLD;
  END IF;
END $fn$""")
    out.append(f"CREATE TRIGGER {PREFIX}{name}_io INSTEAD OF INSERT OR UPDATE OR DELETE ON {PREFIX}{name} FOR EACH ROW EXECUTE FUNCTION {PREFIX}{name}_io()")
    return out


def setup(engine, metadata) -> None:
    """서버를 켤 때마다: 없는 표를 만들고 뷰를 지금 ERP 구조에 맞춰 다시 만든다. 자료(표)는 지우지 않는다."""
    configure_mappers()  # 관계·외래키를 원래 이름으로 다 이은 다음에 표 이름을 바꾼다
    tables = metadata.sorted_tables
    for t in tables:
        t.name = t.fullname = t.info.setdefault("erp_link_name", t.name)  # 실행 중에 다시 부르면 원래 이름부터
    for t in tables:
        for fk in t.foreign_keys:
            fk.column  # noqa: B018
    with engine.begin() as conn:
        if not conn.execute(text("SELECT has_schema_privilege('public', 'CREATE')")).scalar():
            raise RuntimeError("ERP DB 에 새 표를 만들 권한이 없습니다. DB 관리자에게 GRANT CREATE ON SCHEMA public 을 요청하세요.")
        conn.execute(text("SELECT pg_advisory_xact_lock(4008001)"))  # 서버를 두 개 같이 켜도 한 번에 하나씩
        pub = {k: v for k, v in _public(conn).items() if not k.startswith(PREFIX)}
        own = [t for t in tables if t.key not in pub]
        links = []
        for t in tables:
            if t.key not in pub:
                continue
            p = pub[t.key]
            ext = [c for c in t.columns if c.name not in p or not p[c.name].readable or c.name in OWN_COLUMNS.get(t.key, ())]
            _blocked[t.key] = [c for c, r in p.items() if r.attnotnull and not r.has_default and r.readable and c not in t.columns]
            links.append((t, ext))
        ext_fks = [(t.key, c.name, fk.column.table.key) for t, ext in links for c in ext for fk in c.foreign_keys]
        for copy in _own_tables(own):
            conn.execute(CreateTable(copy, if_not_exists=True))
            for c in copy.columns:  # 나중에 모델에 더한 칸 (비울 수 있는 칸만 — 그 밖에는 여기서 오류로 알 수 있다)
                if c.nullable:
                    conn.execute(text(f"ALTER TABLE {copy.name} ADD COLUMN IF NOT EXISTS {c.name} {_type(c)}"))
            for ix in copy.indexes:
                conn.execute(CreateIndex(ix, if_not_exists=True))
        renamed = {t.key for t in own}
        for t, ext in links:
            rules = _delete_rules(t, own, ext_fks)
            times = any(isinstance(c.type, UtcDateTime) for c in t.columns)
            if _pk(t) and (ext or rules or times):
                renamed.add(t.key)
                for sql in _view_sql(t, pub[t.key], ext, rules):
                    conn.exec_driver_sql(sql.replace("%", "%%"))
    for t in tables:
        t.name = t.fullname = PREFIX + t.key if t.key in renamed else t.key
    if need := {k: v for k, v in _blocked.items() if v}:
        log.warning("ERP 화면에서만 만들 수 있는 자료: %s", need)
