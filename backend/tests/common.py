"""테스트 공용: API 호출과 자주 쓰는 기준정보 만들기. 실행기(run_tests.py)가 띄운 테스트 서버에 붙는다."""
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.clock import today_kst  # noqa: E402, F401  (테스트의 오늘 = 서버의 오늘. CLOCK_FIXED_UTC 도 같이 따른다)

BASE = os.environ.get("ERP_TEST_BASE", "http://127.0.0.1:8765/api")
_token = {"v": None}
_seq = {"n": 0}


def call(method, path, body=None, expect=200, token=None, raw=False):
    path = urllib.parse.quote(path, safe="/?&=:%,+")  # 한글 검색어 등
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    t = token if token is not None else _token["v"]
    if t:
        req.add_header("Authorization", f"Bearer {t}")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            status, content = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, content = e.code, e.read()
    data = content if raw and status == 200 else (json.loads(content or b"null") if content[:1] in (b"{", b"[", b"n", b'"') or not content else content)
    mark = "OK " if status == expect else "FAIL"
    detail = data.get("detail") if isinstance(data, dict) else ""
    print(f"[{mark}] {method} {path} -> {status}" + (f" {str(detail)[:300]}" if status != 200 and detail else ""))
    assert status == expect, str(data)[:300]
    return data


def login(user="admin", pw="testpass123"):
    _token["v"] = call("POST", "/auth/login", {"username": user, "password": pw})["access_token"]
    return _token["v"]


def check(cond, msg):
    print(("[OK ] " if cond else "[FAIL] ") + msg)
    assert cond, msg


def uniq(prefix="T"):
    _seq["n"] += 1
    return f"{prefix}{os.getpid() % 10000:04d}{_seq['n']:03d}"


def biz_no():
    _seq["n"] += 1
    n = (os.getpid() * 1000 + _seq["n"]) % 10 ** 10
    d = f"{n:010d}"
    return f"{d[:3]}-{d[3:5]}-{d[5:]}"


def material(name=None, mtype="RM", unit="EA", **kw):
    return call("POST", "/materials", {"material_type": mtype, "name": name or uniq("MAT-"), "unit": unit, **kw})


def customer(name=None, **kw):
    """거래처 하나 (해외면 is_foreign=True)."""
    name = name or uniq("거래처")
    return {**call("POST", "/sales/accounts", {"customer": {"name": name, **kw}}), "name": name}


def user(name, role="sales", pw="userpass123", **kw):
    """계정을 만들고 그 사람의 토큰을 돌려준다. (id, 토큰)"""
    uid = uniq("u").lower()
    u = call("POST", "/users", {"username": uid, "name": name, "role": role, "password": pw, **kw})
    return u["id"], call("POST", "/auth/login", {"username": uid, "password": pw}, token="")["access_token"]


def pdf_b64(text="TEST PDF"):
    from reportlab.pdfgen import canvas
    b = BytesIO()
    c = canvas.Canvas(b)
    c.drawString(100, 700, text)
    c.save()
    return base64.b64encode(b.getvalue()).decode()
