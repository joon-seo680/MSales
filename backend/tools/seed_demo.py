"""가상 자료 넣기: 화면을 보기 위한 지어낸 회사·사람·거래. 실제 고객 자료는 쓰지 않는다.

서버를 띄운 뒤 API 로 넣는다 (서버의 검사를 그대로 거친다). 거래처가 하나라도 있으면 멈춘다.

  python -X utf8 tools/seed_demo.py                         # http://127.0.0.1:8100
  환경변수: DEMO_BASE(서버 주소), DEMO_ADMIN(기본 admin), DEMO_ADMIN_PASSWORD(관리자 비밀번호),
            DEMO_PASSWORD(만들 계정의 비밀번호, 비우면 무작위)
"""
import json
import os
import random
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.clock import today_kst  # noqa: E402

BASE = os.getenv("DEMO_BASE", "http://127.0.0.1:8100") + "/api"
R = random.Random(20261215)  # 늘 같은 자료
TODAY = today_kst()


def day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def call(token, method, path, body=None):
    req = urllib.request.Request(BASE + urllib.parse.quote(path, safe="/?&=:%,+"), method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"} | ({"Authorization": f"Bearer {token}"} if token else {}))
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path} → {e.code} {e.read().decode('utf-8', 'replace')[:400]}")


def login(user, pw):
    return call(None, "POST", "/auth/login", {"username": user, "password": pw})["access_token"]


USERS = [("sales1", "김가람", "sales"), ("sales2", "이나래", "sales"), ("sales3", "박다온", "sales"),
         ("acct1", "최라온", "accounting"), ("prod1", "정마루", "production"), ("buy1", "한바다", "purchase")]
KR = ["가온테크", "나루정밀", "다솜전자", "라온모빌리티", "마루시스템", "바름물류", "새빛오토", "아토산업", "자람솔루션", "차오름상사",
      "한결특장", "하늘버스"]
FR = [("Northwind Fleet LLC", "US", "USD"), ("Örnek Filo Çözümleri A.Ş.", "Turkey", "USD"), ("Beispiel Transport GmbH", "Germany", "EUR"),
      ("株式会社サンプル運輸", "Japan", "JPY"), ("示例车队科技有限公司", "China", "CNY"), ("Contoso Coach Pty", "Australia", "USD"),
      ("The Very Long Example International Commercial Vehicle Safety Equipment Distribution & Aftermarket Services Company of "
       "Southeast Asia (Singapore) Private Limited", "Singapore", "USD")]
PRODUCTS = [("DEMO-CAM 100", "전방 카메라 2CH", "EA", 185000, 112000), ("DEMO-CAM 200 DMS", "운전자 감시 카메라", "EA", 264000, 171000),
            ("DEMO-HUB 4G", "통신 단말 LTE", "EA", 142000, 96000), ("DEMO-RADAR 60", "후측방 레이더", "EA", 318000, 220000),
            ("DEMO-CABLE 5M", "연장 케이블 5m", "EA", 12000, 5200), ("DEMO-MOUNT 유리 부착형", "거치대", "EA", 8500, 3100),
            ("DEMO-HORN", "외부 경고음", "EA", 24000, 13500)]
RATE = {"KRW": 1, "USD": 1400, "EUR": 1550, "JPY": 9.2, "CNY": 195}
PEOPLE = ["강나무", "고운솔", "남지구", "도담별", "문하늘", "백두산", "서해안", "송아리", "안개꽃", "오로라", "유채꽃", "임시로", "조약돌", "홍시아"]
FOREIGN_PEOPLE = ["Alex Example", "Deniz Örnek", "Max Beispiel", "見本 太郎", "王示例", "Sam Placeholder", "Pat Sample"]


def price(krw: int, cur: str) -> float:
    v = krw / RATE[cur]
    return round(v) if cur in ("KRW", "JPY") else round(v, 2)


def main() -> int:
    admin = login(os.getenv("DEMO_ADMIN", "admin"), os.environ["DEMO_ADMIN_PASSWORD"])
    if call(admin, "GET", "/sales/accounts"):
        sys.exit("거래처가 이미 있습니다. 빈 DB 에서만 실행합니다.")
    pw = os.getenv("DEMO_PASSWORD") or secrets.token_urlsafe(9)
    ids, tok = {}, {}
    for uid, name, role in USERS:
        ids[uid] = call(admin, "POST", "/users", {"username": uid, "name": name, "role": role, "password": pw})["id"]
        tok[uid] = login(uid, pw)
    sales = ["sales1", "sales2", "sales3"]
    mats = [call(admin, "POST", "/materials", {"material_type": "FG", "name": n, "spec": s, "unit": u}) | {"krw": p, "cost": c}
            for n, s, u, p, c in PRODUCTS]
    for m in mats:
        for cur in ("KRW", "USD"):
            call(tok["sales1"], "POST", "/sales/prices", {"material_id": m["id"], "currency": cur, "unit_price": price(m["krw"], cur), "valid_from": day(-300)})

    # 거래처·연락처. 열에 여섯은 담당자 없이 (실제 이관 자료와 같은 모양)
    accts = []
    rows = [(n, None, "KRW") for n in KR] + FR
    for i, (name, country, cur) in enumerate(rows):
        s = sales[i % 3] if i % 5 < 2 else None
        a = call(admin, "POST", "/sales/accounts", {
            "customer": {"name": name, "is_foreign": bool(country), "country": country, "currency": cur, "phone": f"02-0000-{i:04d}",
                         "email": f"contact{i}@example.com", "address": "서울시 예시구 가상로 1" if not country else f"1 Example Street, {country}",
                         **({} if country else {"biz_no": f"000-00-{i:05d}"})},
            "profile": {"owner_id": ids[s] if s else None, "account_type": R.choice(["prospect", "customer", "customer", "partner"]),
                        "rating": R.choice(["hot", "warm", "cold", None]), "industry": R.choice(["운수업", "버스 제조", "부품 유통", None])}})
        person = FOREIGN_PEOPLE[(i - len(KR)) % 7] if country else PEOPLE[i % len(PEOPLE)]
        c = call(admin, "POST", "/sales/contacts", {"customer_id": a["id"], "name": person, "title": R.choice(["구매팀장", "대표", "과장", None]),
                                                    "email": f"person{i}@example.com", "mobile": f"010-0000-{i:04d}", "is_primary": True})
        accts.append({"id": a["id"], "name": name, "cur": cur, "owner": s, "contact": c["id"], "foreign": bool(country)})

    # 리드: 상태별, 담당자 없는 것 포함
    for i in range(26):
        s = sales[i % 3] if i % 3 == 0 else None
        x = call(admin, "POST", "/sales/leads", {
            "name": R.choice(PEOPLE + FOREIGN_PEOPLE), "company": f"가상리드 {i + 1}호" if i != 4 else "🚌 이모지 버스 · 아주 긴 이름의 전시회 방문 회사 " + "예시" * 20,
            "email": f"lead{i}@example.com", "phone": f"031-000-{i:04d}", "source": R.choice(["전시회", "홈페이지", "소개", "전화"]),
            "rating": R.choice(["hot", "warm", "cold", None]), "owner_id": ids[s] if s else None})
        st = ["new", "new", "working", "qualified", "unqualified"][i % 5]
        if st != "new":
            call(admin, "POST", f"/sales/leads/{x['id']}/status", {"status": st, "reason": "가상 사유: 예산 없음" if st == "unqualified" else None})
        if i % 2 == 0:
            call(admin, "POST", "/sales/activities", {"kind": "call", "subject": f"첫 통화 {i + 1}", "activity_date": day(-R.randint(1, 40)), "lead_id": x["id"]})

    # 영업기회
    opps = []
    stages = ["prospecting", "proposal", "quote", "negotiation", "won", "lost"]
    for i in range(34):
        a, st = accts[i % len(accts)], stages[i % 6]
        o = call(admin, "POST", "/sales/opportunities", {
            "name": f"{a['name'][:40]} {R.choice(['신차 장착', '교체 물량', '시범 설치', '연간 공급'])} {i + 1}차", "customer_id": a["id"], "contact_id": a["contact"],
            "stage": st if st != "lost" else "proposal", "amount": price(R.randint(20, 900) * 100000, a["cur"]), "currency": a["cur"],
            "close_date": day(R.randint(-60, 0) if st in ("won", "lost") else R.randint(-10, 100)), "source": R.choice(["전시회", "소개", None]),
            "next_step": R.choice(["견적 회신 확인", "시연 일정 잡기", None]), "owner_id": ids[a["owner"]] if a["owner"] else None})
        if st == "lost":
            call(admin, "POST", f"/sales/opportunities/{o['id']}/stage", {"stage": "lost", "lost_reason": "가상 사유: 가격"})
        opps.append(o | {"acct": a, "st": st})

    # 결제조건 세 가지
    terms = [call(tok["sales1"], "POST", "/sales/payment-terms", t)["id"] for t in (
        {"name": "T/T 30% 선금, 70% 선적 후 30일", "lines": [{"label": "선금", "pct": 30, "basis": "pi", "days": 7}, {"label": "잔금", "pct": 70, "basis": "shipped", "days": 30}]},
        {"name": "T/T 100% 선금", "lines": [{"label": "선금", "pct": 100, "basis": "pi", "days": 14}]},
        {"name": "선적 후 60일 100%", "lines": [{"label": "잔금", "pct": 100, "basis": "shipped", "days": 60}]})]

    def lines(a, n):
        out = []
        for m in R.sample(mats, n):
            out.append({"material_id": m["id"], "quantity": R.choice([5, 10, 30, 100, 250]), "unit_price": price(m["krw"], a["cur"]),
                        "discount_pct": R.choice([0, 0, 3, 5]), "cost_price": price(m["cost"], a["cur"]) if R.random() < .8 else None})
        return out

    # 견적: 작성중·발송·거절·승인 대기 + 수주까지 간 것은 단계마다
    def quote(i, a, opp=None, **kw):
        u = a["owner"] or sales[i % 3]
        when = -R.randint(5, 150)
        return u, when, call(tok[u], "POST", "/sales/quotes", {
            "customer_id": a["id"], "contact_id": a["contact"], "opportunity_id": opp, "title": f"가상 견적 {i + 1}", "quote_date": day(when),
            "valid_until": day(when + 30), "currency": a["cur"], "delivery_terms": "발주 후 4주" if not a["foreign"] else "FOB Busan",
            "payment_terms": "T/T 30% 선금", "lines": lines(a, R.randint(1, 4)), **kw})

    for i in range(10):
        a = accts[(i * 2 + 1) % len(accts)]
        u, _, q = quote(i, a)
        if i % 4 == 1:
            call(tok[u], "POST", f"/sales/quotes/{q['id']}/mark-sent")
        elif i % 4 == 2:
            call(tok[u], "POST", f"/sales/quotes/{q['id']}/mark-sent")
            call(tok[u], "POST", f"/sales/quotes/{q['id']}/reject", {"reason": "가상 사유: 예산 초과"})
    big = [{"material_id": mats[0]["id"], "quantity": 50, "unit_price": 185000, "discount_pct": 15, "cost_price": 112000}]
    u, _, q = quote(10, accts[0], lines=big, title="할인 15% 승인 요청")
    call(tok[u], "POST", f"/sales/quotes/{q['id']}/request-approval", {"note": "대량 구매 조건 (가상)"})

    goal = ["new", "new", "pi", "pi", "pi", "ordered", "ordered", "produced", "produced", "shipped", "shipped", "done", "done", "done"]
    orders = []
    for i, g in enumerate(goal):
        a = accts[(i * 3 + 2) % len(accts)]
        u, when, q = quote(20 + i, a)
        call(tok[u], "POST", f"/sales/quotes/{q['id']}/mark-sent")
        o = call(tok[u], "POST", f"/sales/quotes/{q['id']}/accept", {"order_date": day(when + 3), "due_date": day(when + 45), "customer_po_no": f"PO-DEMO-{i + 1:03d}"})["order"]
        orders.append(o)
        step = goal_order.index(g)
        if step < 1:
            continue
        d = call(tok[u], "POST", f"/sales/deals/{o['id']}/pi", {"pi_date": day(when + 4), "payment_term_id": terms[i % 3]})
        if step >= 2:
            for ln in q["lines"]:
                p = call(tok["prod1"], "POST", "/sales/production-orders", {
                    "material_id": ln["material_id"], "quantity": ln["quantity"], "planned_start": day(when + 6), "planned_end": day(when + 30),
                    "spec_note": "가상 사양: 기본", "sales_order_id": o["id"]})
                if step >= 3:
                    call(tok["prod1"], "POST", f"/sales/production-orders/{p['id']}/complete")
        if step >= 4:
            d = call(tok["acct1"], "POST", f"/sales/deals/{o['id']}/ship", {"shipped_date": day(min(when + 35, 0))})
        if step >= 5:
            for it in d["installments"]:
                call(tok["acct1"], "POST", f"/sales/deals/{o['id']}/installments/{it['id']}/paid", {"paid_date": day(0)})

    # 활동·문의·일정·프로젝트·게시글·목표
    for i in range(90):
        a = accts[i % len(accts)]
        call(tok[a["owner"] or sales[i % 3]], "POST", "/sales/activities", {
            "kind": R.choice(["call", "meeting", "email", "note", "task"]), "subject": R.choice(["납기 확인", "시연 결과 공유", "견적 설명", "설치 일정 조율", "샘플 전달"]),
            "body": "가상 내용입니다.", "activity_date": day(R.randint(-70, 12)) if i % 5 else day(0), "customer_id": a["id"]})
    for i in range(9):
        a = accts[(i * 2) % len(accts)]
        k = call(tok[sales[i % 3]], "POST", "/sales/cases", {
            "customer_id": a["id"], "contact_id": a["contact"], "subject": R.choice(["화면이 간헐적으로 꺼짐", "설치 안내서 요청", "수량 변경 문의"]) + f" ({i + 1})",
            "case_type": ["inquiry", "complaint", "request", "technical"][i % 4], "priority": ["high", "medium", "low"][i % 3], "origin": "email", "due_date": day(i - 3)})
        if i % 3 == 1:
            call(tok[sales[i % 3]], "POST", f"/sales/cases/{k['id']}/status", {"status": "working"})
        if i % 3 == 2:
            call(tok[sales[i % 3]], "POST", f"/sales/cases/{k['id']}/close", {"resolution": "가상 처리: 안내 완료"})
    for i, (title, n) in enumerate([("주간 영업회의", 0), ("가상 전시회 참가", 5), ("고객사 시연", 2), ("월말 마감 점검", 14), ("신제품 교육", -6)]):
        s = sales[i % 3]
        body = ({"all_day": True, "start_date": day(n), "end_date": day(n + 2)} if i == 1 else
                {"start_at": f"{day(n)}T0{i + 1}:00:00+00:00", "end_at": f"{day(n)}T0{i + 2}:30:00+00:00"})
        call(tok[s], "POST", "/sales/events", {"title": title, "location": "회의실 A", **body})
    for i, (name, st, pr) in enumerate([("상반기 전시회 준비", "in_progress", 45), ("버스 시장 조사", "planning", 0), ("대리점 교육", "completed", 100)]):
        call(tok[sales[i]], "POST", "/sales/projects", {"name": name, "status": st, "progress": pr, "start_date": day(-30), "end_date": day(40 - i * 30),
                                                        "customer_id": accts[i]["id"]})
    g = call(tok["sales1"], "POST", "/sales/groups", {"name": "해외영업", "description": "해외 거래처 공유방 (가상)"})
    call(tok["sales2"], "POST", f"/sales/groups/{g['id']}/join")
    p = call(tok["sales1"], "POST", "/sales/posts", {"body": "@이나래 님, 이번 주 시연 자료 확인 부탁드립니다 🙏"})
    call(tok["sales2"], "POST", f"/sales/posts/{p['id']}/comments", {"body": "확인했습니다!"})
    call(tok["sales3"], "POST", f"/sales/posts/{p['id']}/like")
    call(tok["sales2"], "POST", "/sales/posts", {"body": "납기 2주 연장 협의했습니다.", "target_type": "account", "target_id": accts[0]["id"]})
    call(admin, "PUT", "/sales/targets", {"year": TODAY.year, "currency": "KRW", "rows": [{"owner_id": ids[s], "months": [30000000 + k * 5000000] * 12} for k, s in enumerate(sales)]})
    print(f"가상 자료를 넣었습니다. 계정 {', '.join(u[0] for u in USERS)} / 비밀번호 {pw}")
    return 0


goal_order = ["new", "pi", "ordered", "produced", "shipped", "done"]

if __name__ == "__main__":
    sys.exit(main())
