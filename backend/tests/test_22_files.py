"""첨부파일: 올리기·받기·지우기, 막는 파일, 권한, 자료 삭제 막기."""
import base64

from common import call, check, customer, login, pdf_b64, uniq, user

login()
_, st = user("파일영업")
_, acct = user("회계", "accounting")
c = customer()
u = f"/sales/files/account/{c['id']}"
f = call("POST", u, {"name": "계약서 🚀 sözleşme.pdf", "content_b64": pdf_b64()}, token=st)
check(f["viewable"] and f["size"] > 100 and f["by"] == "파일영업", "올리기")
check(call("GET", f"/sales/file/{f['id']}?inline=true", token=st, raw=True)[:4] == b"%PDF", "열기")
h = call("POST", u, {"name": "../../x<script>.html", "content_b64": base64.b64encode(b"<b>hi</b>").decode()}, token=st)
check("/" not in h["file_name"] and not h["viewable"], f"이름 정리: {h['file_name']}")
call("POST", u, {"name": "a.exe", "content_b64": "AAAA"}, token=st, expect=400)
call("POST", u, {"name": "a.txt", "content_b64": ""}, token=st, expect=400)
call("POST", u, {"name": "a.txt", "content_b64": "@@@"}, token=st, expect=400)
call("POST", "/sales/files/account/999999", {"name": "a.txt", "content_b64": "AAAA"}, token=st, expect=404)
call("POST", "/sales/files/user/1", {"name": "a.txt", "content_b64": "AAAA"}, token=st, expect=400)
call("GET", u, token=acct, expect=403)
call("GET", f"/sales/file/{f['id']}", token=acct, expect=403)
check(len(call("GET", u, token=st)) == 2, "목록")
# 첨부가 있는 자료는 못 지움
ld = call("POST", "/sales/leads", {"name": "홍길동", "company": uniq("회사")}, token=st)
lf = call("POST", f"/sales/files/lead/{ld['id']}", {"name": "명함.png", "content_b64": "AAAA"}, token=st)
call("DELETE", f"/sales/leads/{ld['id']}", token=st, expect=409)
call("DELETE", f"/sales/file/{lf['id']}", token=st)
call("GET", f"/sales/file/{lf['id']}", token=st, expect=404)
call("DELETE", f"/sales/leads/{ld['id']}", token=st)
print("ALL PASSED")
