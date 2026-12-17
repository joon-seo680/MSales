import os
from pathlib import Path

from dotenv import load_dotenv

from .storage import root as _storage_root

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
ROOT_DIR = BASE_DIR.parent  # 저장소 맨 위

load_dotenv(BASE_DIR / ".env")

# 시간대는 여기서 바꾸지 않는다: 저장은 UTC, 업무 날짜는 한국 날짜 — 모두 clock.py 로 (서버 TZ 가 무엇이든 같게)

DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{(ROOT_DIR / 'data' / 'msales.db').as_posix()}"
# PostgreSQL 등: 서버 시작 때 Alembic 으로 스키마를 최신으로 올림 (서버를 여러 대 띄우면 0 으로 두고 배포 때 한 번만 실행)
DB_AUTO_MIGRATE = os.getenv("DB_AUTO_MIGRATE", "1") == "1"
# 1 이면 DATABASE_URL 이 ERP(mmfg-erp)의 DB: 표 구조는 건드리지 않고 msales_ 로 시작하는 표만 더해 쓴다 (erp_link.py)
ERP_LINK = os.getenv("ERP_LINK", "0") == "1"
# 첨부파일 보관 폴더 (기본: DB 파일 옆 files/). DB 와 함께 백업하세요.
_db_dir = (Path(DATABASE_URL.removeprefix("sqlite:///")).parent if DATABASE_URL.startswith("sqlite:///")
           else ROOT_DIR / "data")
# FILES_BACKEND=s3 이면 S3 버킷(S3_BUCKET, 접두어 S3_PREFIX)에 보관 — 서버를 다시 만들어도 파일이 남음 (AWS 자격증명은 boto3 기본 방식)
FILES_BACKEND = os.getenv("FILES_BACKEND", "local").lower()
FILES_DIR = _storage_root(FILES_BACKEND, os.getenv("FILES_DIR") or str(_db_dir / "files"),
                          os.getenv("S3_BUCKET", ""), os.getenv("S3_PREFIX", "files"))
SECRET_KEY = os.getenv("SECRET_KEY", "")
# 로그인 실패 제한: 같은 아이디로 연속 N번 틀리면 M분 동안 로그인 막음
LOGIN_MAX_FAILS = int(os.getenv("LOGIN_MAX_FAILS", "5"))
LOGIN_LOCK_MINUTES = int(os.getenv("LOGIN_LOCK_MINUTES", "10"))
# API 문서(/docs) 공개 여부 — 운영에서는 끔 (개발할 때만 1)
ENABLE_API_DOCS = os.getenv("ENABLE_API_DOCS", "0") == "1"


def check_secret_key() -> None:
    """로그인 토큰 서명 키가 없거나 짧으면 서버를 띄우지 않음 (기본값이면 누구나 토큰을 위조할 수 있음)."""
    if not SECRET_KEY or SECRET_KEY == "change-me" or len(SECRET_KEY) < 32:
        raise RuntimeError("SECRET_KEY 가 없거나 너무 짧습니다 (32자 이상). backend/.env 에 넣거나 tools/make_env.py 로 만드세요.")
TOKEN_EXPIRE_HOURS = int(os.getenv("TOKEN_EXPIRE_HOURS", "12"))
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_INITIAL_PASSWORD = os.getenv("ADMIN_INITIAL_PASSWORD", "")

# M.SALES: 견적 품목 할인율이 이 값(%) 이상이면 발송·수주 전에 관리자 승인 (0 이면 승인 안 받음)
SALES_DISCOUNT_APPROVAL_PCT = float(os.getenv("SALES_DISCOUNT_APPROVAL_PCT", "10") or 0)
# M.SALES 휴면 거래처: 마지막 거래(판매 출고·수주)가 이 개월 수보다 오래되면 휴면
SALES_DORMANT_MONTHS = int(os.getenv("SALES_DORMANT_MONTHS", "6") or 6)
# 메일 속 바로가기 주소. 비우면 링크 없이
APP_BASE_URL = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
# 견적서·수출 서류에 들어가는 회사 정보
COMPANY_NAME = os.getenv("COMPANY_NAME", "(주)회사명")
COMPANY_ADDRESS = os.getenv("COMPANY_ADDRESS", "")
COMPANY_TEL = os.getenv("COMPANY_TEL", "")
COMPANY_CEO = os.getenv("COMPANY_CEO", "")
COMPANY_FAX = os.getenv("COMPANY_FAX", "")
COMPANY_BIZ_NO = os.getenv("COMPANY_BIZ_NO", "")
# 수출 서류(Commercial Invoice·Packing List)의 Shipper/Exporter (영문, 주소는 줄바꿈은 | 로)
COMPANY_NAME_EN = os.getenv("COMPANY_NAME_EN", "MOVON CORPORATION")
COMPANY_ADDRESS_EN = os.getenv("COMPANY_ADDRESS_EN", "403, Seongwon Tower, 514, Seolleung-ro,|Gangnam-gu, Seoul, 06162, Korea")
COMPANY_SHORT = os.getenv("COMPANY_SHORT", "MOVON")  # 수출 서류 파일 이름 앞부분
# PDF 글꼴을 찾는 폴더 (앞에서부터). 글꼴 파일은 저장소에 넣지 않는다 — Windows 는 PC 글꼴, 서버는 Dockerfile 이 설치한 글꼴
FONT_DIRS = [Path(p) for p in (*os.getenv("PDF_FONT_DIRS", "").split(os.pathsep), *(
    [os.path.join(os.environ["WINDIR"], "Fonts")] if os.getenv("WINDIR") else []), "/usr/share/fonts") if p]
PDF_FONT_PATH = os.getenv("PDF_FONT_PATH", "")  # 기본 한글 글꼴 파일을 직접 지정할 때

# 이메일 발송 (SMTP). SMTP_HOST 가 비어 있으면 이메일 발송 대신 '수동 발송처리'만 가능.
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER)
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "starttls")  # starttls | ssl | none

# 테스트 전용: 값이 있으면 메일을 보내지 않고 이 폴더에 JSON 으로 남김
MAIL_OUTBOX = os.getenv("MAIL_OUTBOX", "").strip()

# 메일 발송 방식: smtp | graph (Microsoft 365 - Microsoft Graph API, 보안 기본값을 켠 채로 사용)
MAIL_METHOD = os.getenv("MAIL_METHOD", "smtp").strip().lower()
GRAPH_TENANT_ID = os.getenv("GRAPH_TENANT_ID", "").strip()
GRAPH_CLIENT_ID = os.getenv("GRAPH_CLIENT_ID", "").strip()
GRAPH_CLIENT_SECRET = os.getenv("GRAPH_CLIENT_SECRET", "").strip()
GRAPH_SENDER = os.getenv("GRAPH_SENDER", "").strip()  # 보내는 사서함, 예: purchase@movon.co.kr
# 1 이면 로그인한 사용자의 메일 주소(사용자·권한에 등록한 이메일)로 발송. GRAPH_SENDER 는 쓰지 않음
GRAPH_SEND_AS_USER = os.getenv("GRAPH_SEND_AS_USER", "0").strip().lower() in ("1", "true", "yes")
GRAPH_SAVE_TO_SENT = os.getenv("GRAPH_SAVE_TO_SENT", "1").strip().lower() not in ("0", "false", "no")

# 빌드된 프론트엔드(React) 위치. 존재하면 FastAPI가 같은 포트에서 화면까지 제공한다.
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
