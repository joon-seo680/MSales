"""동시에 저장해도 문서번호가 겹치지 않고, 같은 수주의 PI 는 한 번만 발행된다."""
import json
import threading
import urllib.error
import urllib.request

from common import BASE, _token, call, check, customer, login, material, today_kst, uniq

login()
today = today_kst().isoformat()
c, m = customer(), material(mtype="FG")


def many(n, path, body):
    gate, out = threading.Barrier(n), []

    def one():
        req = urllib.request.Request(BASE + path, method="POST", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {_token['v']}"})
        gate.wait()
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                out.append((r.status, json.loads(r.read())))
        except urllib.error.HTTPError as e:
            out.append((e.code, None))
    ts = [threading.Thread(target=one) for _ in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return out


body = {"customer_id": c["id"], "lines": [{"material_id": m["id"], "quantity": 1, "unit_price": 1}]}
r = many(12, "/sales/quotes", {**body, "quote_date": today})
check([s for s, _ in r] == [200] * 12 and len({x["quote_no"] for _, x in r}) == 12, "견적번호 12개 모두 다름")
o = call("POST", "/sales/orders", {**body, "order_date": today})
t = call("POST", "/sales/payment-terms", {"name": uniq("전액"), "lines": [{"label": "전액", "pct": 100, "basis": "pi"}]})
r = many(6, f"/sales/deals/{o['id']}/pi", {"pi_date": today, "payment_term_id": t["id"]})
check(sorted(s for s, _ in r) == [200] + [400] * 5, "PI 는 한 번만")
r = many(5, "/sales/accounts", {"customer": {"name": uniq("동시 상사")}})
check(sorted(s for s, _ in r)[0] == 200 and [s for s, _ in r].count(200) == 1, "같은 이름 거래처는 하나만")
print("ALL PASSED")
