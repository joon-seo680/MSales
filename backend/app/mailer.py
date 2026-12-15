import base64
import json
import smtplib
import time
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage

from . import config


def _use_graph() -> bool:
    return config.MAIL_METHOD == "graph"


def _sheets(raw: bytes, name: str) -> list[str] | None:
    """테스트 보관함용: 엑셀 첨부의 시트 이름."""
    if not name.lower().endswith(".xlsx"):
        return None
    from io import BytesIO

    from openpyxl import load_workbook
    try:
        return load_workbook(BytesIO(raw), read_only=True).sheetnames
    except Exception:
        return None


def smtp_configured() -> bool:
    """메일 발송 설정이 되어 있는지 (SMTP 또는 Microsoft Graph)."""
    if config.MAIL_OUTBOX:
        return True
    if _use_graph():
        return bool(config.GRAPH_TENANT_ID and config.GRAPH_CLIENT_ID
                    and config.GRAPH_CLIENT_SECRET and (config.GRAPH_SEND_AS_USER or config.GRAPH_SENDER))
    return bool(config.SMTP_HOST and config.SMTP_FROM)


def send_mail(to: list[str], cc: list[str], subject: str, body: str,
              attachment: bytes | None = None, filename: str | None = None,
              reply_to: str | None = None, sender: str | None = None,
              attachments: list[tuple[bytes, str, str]] | None = None) -> None:
    """attachments: [(내용, 파일명, MIME 형식)] — attachment/filename(PDF 하나)과 함께 써도 됨."""
    files = ([(attachment, filename or "attachment.pdf", "application/pdf")] if attachment else []) + list(attachments or [])
    if config.MAIL_OUTBOX:
        import pathlib
        box = pathlib.Path(config.MAIL_OUTBOX)
        box.mkdir(parents=True, exist_ok=True)
        n = len(list(box.glob("*.json"))) + 1
        (box / f"{n:04d}.json").write_text(json.dumps({
            "to": to, "cc": cc, "subject": subject, "body": body, "reply_to": reply_to, "sender": sender,
            "files": [{"name": f[1], "type": f[2], "size": len(f[0]), "head": f[0][:4].hex(), "sheets": _sheets(f[0], f[1])} for f in files]},
            ensure_ascii=False), encoding="utf-8")
        return
    if not smtp_configured():
        if _use_graph():
            raise RuntimeError("Microsoft 365 설정이 없습니다. backend\\.env 의 GRAPH_* 항목을 입력하세요.")
        raise RuntimeError("메일 서버(SMTP) 설정이 없습니다. backend\\.env 의 SMTP_* 항목을 입력하세요.")
    if _use_graph():
        _send_graph(to, cc, subject, body, files, reply_to, sender or config.GRAPH_SENDER)
    else:
        _send_smtp(to, cc, subject, body, files, reply_to)


# ---------- SMTP ----------
def _send_smtp(to, cc, subject, body, files, reply_to=None) -> None:
    msg = EmailMessage()
    msg["From"] = config.SMTP_FROM
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    if reply_to:
        msg["Reply-To"] = reply_to
    msg["Subject"] = subject
    msg.set_content(body)
    for content, name, mime in files:
        main, sub = mime.split("/", 1)
        msg.add_attachment(content, maintype=main, subtype=sub, filename=name)

    if config.SMTP_SECURITY == "ssl":
        server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=20)
    else:
        server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20)
        if config.SMTP_SECURITY == "starttls":
            server.starttls()
    with server:
        if config.SMTP_USER:
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.send_message(msg)


# ---------- Microsoft Graph (Microsoft 365) ----------
_token: dict = {"value": None, "expires": 0.0}


def _http_json(url: str, data: bytes, headers: dict) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"error": {"message": raw.decode("utf-8", "replace")[:300]}}


def _err_text(payload: dict) -> str:
    err = payload.get("error")
    if isinstance(err, dict):  # Graph 오류
        return f"{err.get('code', '')} {err.get('message', '')}".strip()
    desc = payload.get("error_description") or ""  # 로그인(토큰) 오류
    return f"{err or ''} {desc.splitlines()[0] if desc else ''}".strip()


def _graph_token() -> str:
    if _token["value"] and time.time() < _token["expires"] - 120:
        return _token["value"]
    url = f"https://login.microsoftonline.com/{config.GRAPH_TENANT_ID}/oauth2/v2.0/token"
    form = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": config.GRAPH_CLIENT_ID,
        "client_secret": config.GRAPH_CLIENT_SECRET,
        "scope": "https://graph.microsoft.com/.default",
    }).encode()
    status, payload = _http_json(url, form, {"Content-Type": "application/x-www-form-urlencoded"})
    if status != 200 or "access_token" not in payload:
        raise RuntimeError(f"Microsoft 365 로그인 실패 ({status}): {_err_text(payload)}")
    _token["value"] = payload["access_token"]
    _token["expires"] = time.time() + int(payload.get("expires_in", 3600))
    return _token["value"]


def _send_graph(to, cc, subject, body, files, reply_to=None, sender=None) -> None:
    message = {
        "subject": subject,
        "body": {"contentType": "Text", "content": body},
        "toRecipients": [{"emailAddress": {"address": a}} for a in to],
        "ccRecipients": [{"emailAddress": {"address": a}} for a in cc],
    }
    if reply_to:
        message["replyTo"] = [{"emailAddress": {"address": reply_to}}]
    if files:
        message["attachments"] = [{
            "@odata.type": "#microsoft.graph.fileAttachment",
            "name": name,
            "contentType": mime,
            "contentBytes": base64.b64encode(content).decode(),
        } for content, name, mime in files]
    data = json.dumps({"message": message, "saveToSentItems": config.GRAPH_SAVE_TO_SENT}).encode()
    url = f"https://graph.microsoft.com/v1.0/users/{urllib.parse.quote(sender or '')}/sendMail"

    def post():
        return _http_json(url, data, {"Authorization": f"Bearer {_graph_token()}",
                                      "Content-Type": "application/json"})

    status, payload = post()
    if status == 401:  # 토큰 만료 등 → 한 번만 새로 받아 재시도
        _token["value"] = None
        status, payload = post()
    if status != 202:
        hint = ""
        if status == 403:
            hint = " (앱에 Mail.Send 애플리케이션 권한·관리자 동의가 있는지, 보내는 사서함이 허용되어 있는지 확인)"
        elif status == 404:
            hint = f" ({sender} 사서함이 Microsoft 365에 없습니다. 사용자·권한의 이메일이 Microsoft 365 로그인 주소와 같은지 확인)"
        raise RuntimeError(f"Microsoft 365 메일 발송 실패 ({status}): {_err_text(payload)}{hint}")
