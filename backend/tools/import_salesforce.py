"""Salesforce 백업(CSV) → M.SALES 이관.

kyw 의 이관 도구(mmfg-erp origin/feature/MSales/kyw 의 tools/import_salesforce.py)를 옮긴 것이다. 규칙은 docs/07(결정)·08(칸 매핑) 그대로이고
영업부 확인이 끝났으니 여기서 바꾸지 않는다. 다른 점은 하나: main 은 한국 시각을 시간대 없이 넣지만 여기는 UTC 시각으로 넣는다 (업무 날짜는 똑같이 한국 날짜).
- 한 번의 트랜잭션: 중간에 오류가 나면 아무것도 안 들어감
- 기본은 **시험 실행**(넣어 보고 되돌림). 실제로 넣으려면 --apply
- 옮긴 행마다 salesforce_imports 에 기록 → 같은 SF ID 는 다시 넣지 않음 (여러 번 실행해도 중복 없음)
- 확인 목록(국가 불명 거래처·광고로 보이는 리드·잘린 글자)은 --report 폴더에 CSV 로 (개인정보 포함: git·공유 폴더에 두지 않는다)

실행 (backend 폴더에서):
  python -X utf8 tools/import_salesforce.py --src <백업 폴더>            # 시험 실행
  python -X utf8 tools/import_salesforce.py --src <백업 폴더> --apply    # 실제로 넣기
  DB 는 app.config 의 DATABASE_URL (환경변수 또는 backend/.env). 운영 ERP DB 에는 쓰지 않는다 (그쪽은 main 의 도구로).
"""
import argparse
import collections
import csv
import html
import json
import re
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from sqlalchemy import select  # noqa: E402

from app.clock import kst_day_start, now_utc, to_kst  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.countries import normalize  # noqa: E402
from app.deps import SALES_OWNER_ROLES  # noqa: E402
from app.models import (  # noqa: E402
    Customer, Material, SalesAccount, SalesActivity, SalesContact, SalesforceImport, SalesLead, SalesOpportunity,
    SalesOpportunityLine, SalesQuote, SalesQuoteLine, User,
)

csv.field_size_limit(2**31 - 1)
NULL_ID = "000000000000000AAA"
EXPIRE_BEFORE = date(2025, 1, 1)  # 4-c: 이 날 이전 마감인 진행 중 기회는 실주
INTERNAL_ACCOUNTS = {"모본주식회사", "MOVON-브랜딩(D2C)", "MOVON D2C 준비작업"}  # 3-c
TEST_ACCOUNTS = {"test"}  # 시험용 거래처 (이름이 정확히 같은 것만). 딸린 연락처·영업기회도 사내 거래처처럼 제외
SPAM_LEAD_COMPANIES = {"google", "Free AI API"}  # 7
# 시험용 리드 (형준 2026-12-16: 화면에 test 자료가 없어야 함). 회사·이름이 시험용이거나 웹 양식 시험 봇 메일.
# 'DEKRA Testing …' 같은 실제 회사와, 내용에 '테스트 문의'를 적은 고객은 걸리지 않게 낱말로만 본다
TEST_WORD = re.compile(r"\btest(\b|man\b|user\b|company\b)|테스트", re.I)
TEST_MAIL = re.compile(r"@(formtests?\.|do-not-respond\.me$|cutemails\.online$)", re.I)


def is_test_lead(r) -> bool:
    return bool(TEST_WORD.search(f"{r.get('Company') or ''} | {r.get('FirstName') or ''} {r.get('LastName') or ''}")
                or TEST_MAIL.search((r.get("Email") or "").strip()) or (r.get("Description") or "").strip().lower() == "test")


def lead_country(r) -> str | None:
    return (normalize((r.get("Country") or "").strip() or r.get("Country__c")) or "")[:100] or None


KOREA = {"한국", "대한민국", "south korea", "korea", "repulbic of korea", "republic of korea", "kr"}
HANGUL = re.compile(r"[가-힣]")
KR_PHONE = re.compile(r"^\s*(\+?82[\s-]*)?\(?0?1[016789]|^\s*(\+?82[\s-]*)?\(?0[2-6]\d?\)?[\s.-]*\d{3,4}[\s.-]*\d{4}")
# Word 글머리표가 Wingdings·Symbol 글꼴의 사용자 영역 글자(U+F0xx)로 들어와 있음 → 같은 모양의 표준 기호로.
# 아이콘 글꼴(Segoe MDL2 등)의 나머지 사용자 영역 글자는 정해진 모양이 없어 뺌 (raw 에도 바꾼 값이 남음)
WINGDINGS = {0xF06C: "●", 0xF06E: "■", 0xF075: "◆", 0xF077: "◆", 0xF09E: "·", 0xF09F: "•", 0xF0A7: "▪", 0xF0B2: "◇",
             0xF0B7: "•", 0xF0D8: "➢", 0xF0DF: "←", 0xF0E0: "→", 0xF0E8: "➔", 0xF0F3: "⇔", 0xF0FC: "✔"}
PUA = re.compile("[\ue000-\uf8ff]")
# Windows-1252 따옴표·줄임표(’ “ ” – …)가 제어 문자(U+0080~009F)로 잘못 들어온 것 → 원래 글자로
C1 = re.compile("[\x80-\x9f]")


def _cp1252(m):
    try:
        return bytes([ord(m.group())]).decode("cp1252")
    except UnicodeDecodeError:
        return ""

SV_NAME = re.compile(r"shipping|\bvat\b|\bnre\b|extra\s*charge|\bcredit\b", re.I)  # 2-b

# 국가 표기 정리 (3-a): ERP 화면이 한국어라 한글 국가명으로 맞춤
COUNTRY = {
    "usa": "미국", "united states": "미국", "us": "미국", "japan": "일본", "china": "중국", "australia": "호주",
    "united kingdom": "영국", "united kingdon": "영국", "uk": "영국", "turkey": "터키", "türkiye": "터키",
    "uae": "아랍에미레이트", "india": "인도", "canada": "캐나다", "mexico": "멕시코", "taiwan": "대만",
    "spain": "스페인", "españa": "스페인", "singapore": "싱가폴", "singapor": "싱가폴", "thailand": "태국",
    "south africa": "남아프리카공화국", "russia": "러시아", "france": "프랑스", "peru": "페루", "perú": "페루",
    "italy": "이탈리아", "brazil": "브라질", "brasil": "브라질", "germany": "독일", "colombia": "콜롬비아",
    "chile": "칠레", "malaysia": "말레이시아", "hong kong": "홍콩", "saudi arabia": "사우디아라비아",
    "ksa (saudi arabia)": "사우디아라비아", "indonesia": "인도네시아", "sweden": "스웨덴", "poland": "폴란드",
    "israel": "이스라엘", "switzerland": "스위스", "netherlands": "네덜란드", "mongolia": "몽골", "latvija": "라트비아",
    "ukraine": "우크라이나", "guatemala": "과테말라", "czech republic": "체코", "austria": "오스트리아",
    "sri lanka": "스리랑카", "slovakia": "슬로바키아", "ecuador": "에콰도르", "oman": "오만", "sultanate of oman": "오만",
    "hungary": "헝가리", "portugal": "포르투갈", "포르투칼": "포르투갈", "bosnia and herzegovina": "보스니아 헤르체고비나",
    "belgium": "벨기에", "bulgaria": "불가리아", "armenia": "아르메니아", "ivory cost": "코트디부아르",
    "côte d’ivoire": "코트디부아르", "côte d'ivoire": "코트디부아르", "mauritius": "모리셔스", "bangladesh": "방글라데시",
    "uganda": "우간다", "moçambique": "모잠비크", "mozambique": "모잠비크", "guinea": "기니", "tunisia": "튀니지",
    "kenya": "케냐", "rdcongo": "콩고민주공화국", "pakistan": "파키스탄", "nigeria": "나이지리아", "panama": "파나마",
    "zambia": "잠비아", "ireland": "아일랜드", "mauritanie": "모리타니", "vietnam": "베트남", "qatar": "카타르",
    "norway": "노르웨이", "oceania": "오세아니아", "cameroon": "카메룬", "morocco": "모로코", "curacao": "퀴라소",
    "싱가포르": "싱가폴",
}

OPP_STAGE = {"신규": "prospecting", "견적": "quote", "협상": "negotiation", "수주 성공": "won", "출하완료": "won",
             "수주 실패": "lost", "업무이관(대리점 등)": "lost"}
OPEN_STAGES = {"prospecting", "proposal", "quote", "negotiation"}


# ---------- 공용 ----------
def sid(v):
    v = (v or "").strip()
    return None if not v or v == NULL_ID else v


def s(v, n=None):
    v = (v or "").strip()
    if not v:
        return None
    return v[:n] if n else v


def utc(v):
    """SF 시각(UTC) → 시간대가 붙은 UTC 시각 (저장용). 한국 날짜가 필요하면 kst_date()."""
    v = (v or "").strip()
    if not v:
        return None
    dt = datetime.strptime(v[:19], "%Y-%m-%d %H:%M:%S") if len(v) >= 19 else datetime.strptime(v[:10], "%Y-%m-%d")
    return dt.replace(tzinfo=timezone.utc)


def kst_date(dt):
    return to_kst(dt).date()


def day(v):
    v = (v or "").strip()
    return datetime.strptime(v[:10], "%Y-%m-%d").date() if v else None


def num(v, default=None):
    v = (v or "").strip()
    return Decimal(v) if v else default


def norm_name(n):
    n = (n or "").lower()
    n = re.sub(r"\(주\)|㈜|주식회사|\(유\)|유한회사", "", n)
    n = re.sub(r"\b(co|ltd|limited|inc|incorporated|corp|corporation|llc|gmbh)\b\.?", "", n)
    return re.sub(r"[\s.,()\-_/&'\"]+", "", n)


def person_name(first, last, middle=""):
    first, last, middle = (first or "").strip(), (last or "").strip(), (middle or "").strip()
    if first and first == last:
        return last
    if HANGUL.search(first + last):
        return f"{last}{first}"
    return " ".join(x for x in (first, middle, last) if x) or "(이름 없음)"


def html_text(h):
    h = re.sub(r"(?is)<(script|style|head)[^>]*>.*?</\1>", "", h or "")
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", h)
    h = html.unescape(re.sub(r"<[^>]+>", "", h))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\xa0]+", " ", h)).strip()


def lines(*pairs):
    return "\n".join(f"{k}: {v}" for k, v in pairs if (v or "").strip()) or None


class Importer:
    def __init__(self, db, src: Path, report: Path):
        self.db, self.src, self.report = db, src, report
        self.done = {r.sf_id: r for r in db.scalars(select(SalesforceImport))}  # 이미 이관된 SF ID
        self.count = collections.Counter()
        self.review = collections.defaultdict(list)
        self.new_excluded = []
        self.users = {}  # SF user id → (erp user id | None, 이름)

    def read(self, name):
        with open(self.src / f"{name}.csv", encoding="utf-8-sig", newline="") as f:
            # PostgreSQL 글자 칸은 NUL(0x00)을 못 받음 (SF 설명 칸 일부에 섞여 있음)
            return [{k: C1.sub(_cp1252, PUA.sub(lambda m: WINGDINGS.get(ord(m.group()), ""), (v or "").replace("\x00", "")))
                     for k, v in r.items()}
                    for r in csv.DictReader(f)]

    def log(self, obj, row, table, erp_id, result, reason=None):
        self.count[(obj, result)] += 1
        owner = self.users.get(row.get("OwnerId"), (None, None))[1]
        raw = {k: v for k, v in row.items() if (v or "").strip() and v != NULL_ID}
        rec = SalesforceImport(sf_object=obj, sf_id=row["Id"], erp_table=table, erp_id=erp_id, result=result,
                               reason=(reason or None) and reason[:300], sf_owner_name=owner and owner[:100],
                               raw=json.dumps(raw, ensure_ascii=False))
        self.db.add(rec)
        self.done[row["Id"]] = rec
        if result == "excluded":
            self.new_excluded.append(rec)

    def cut(self, obj, sf_id, field, v, n):
        v = (v or "").strip()
        if len(v) > n:
            self.review["잘림"].append({"객체": obj, "SF ID": sf_id, "칸": field, "길이": len(v), "원문": v})
            return v[:n]
        return v or None

    def check_line(self, obj, sf_id, head_no, prod, qty, price):
        # 화면은 수량 0 초과·단가 0 이상만 받음 → 그대로 넣고 확인 목록에 (화면에서 고치기 전까지 저장 안 됨)
        if qty <= 0 or price < 0:
            self.review["수량·단가_확인"].append({"객체": obj, "SF ID": sf_id, "견적·영업기회": head_no,
                                               "제품": self.prod_names.get(prod, prod) if prod else "", "수량": qty, "단가": price})

    def owner(self, sf_user):
        return self.users.get(sf_user, (None, None))[0]

    def prior(self, sf_id):
        r = self.done.get(sf_id)
        if r is not None:
            self.count[("(이미 이관)", r.result)] += 1
        return r

    # ---------- 1. 담당자 ----------
    def load_users(self):
        # M.SALES 담당자는 역할이 영업인 사용 중 계정만 (deps.SALES_OWNER_ROLES). 관리자 등은 연결 안 하고 비워 둠
        erp = self.db.scalars(select(User).where(User.role.in_(SALES_OWNER_ROLES), User.is_active.is_(True))).all()
        by_mail = {(u.email or "").lower(): u.id for u in erp if u.email}
        by_name = {re.sub(r"\s+", "", u.name).lower(): u.id for u in erp}
        for r in self.read("User"):
            name = person_name(r["FirstName"], r["LastName"])
            uid = None
            if r["IsActive"] == "1" and r["UserType"] == "Standard" and r["Email"].lower().endswith("@movon.co.kr"):
                uid = by_mail.get(r["Email"].lower())
                for cand in (name, r.get("KoreanName__c"), f"{r['FirstName']}{r['LastName']}", r["Alias"]):
                    if uid is None and cand:
                        uid = by_name.get(re.sub(r"\s+", "", cand).lower())
                self.count[("담당자", "연결" if uid else "ERP 사용자 없음")] += 1
            self.users[r["Id"]] = (uid, name)

    # ---------- 2. 제품 → 자재 ----------
    def products(self):
        prods = {r["Id"]: r for r in self.read("Product2")}
        self.pbe = {r["Id"]: r["Product2Id"] for r in self.read("PricebookEntry")}
        self.oli = self.read("OpportunityLineItem")
        self.qli = self.read("QuoteLineItem")
        used = collections.Counter()
        for r in self.oli:
            used[self.pbe.get(r["PricebookEntryId"])] += 1
        for r in self.qli:
            used[sid(r["Product2Id"]) or self.pbe.get(r["PricebookEntryId"])] += 1
        existing = {m.code.upper(): m for m in self.db.scalars(select(Material).where(Material.code.is_not(None)))}
        groups = collections.defaultdict(list)  # 코드(없으면 제품 ID) → 제품들
        for p in prods.values():
            if not used[p["Id"]]:
                if not self.prior(p["Id"]):
                    self.log("Product2", p, None, None, "excluded", "견적·기회에 안 쓰임 (2-c)")
                continue
            code = s(p["ProductCode"])
            groups[code.upper() if code else p["Id"]].append(p)
        self.material = {}  # SF 제품 ID → (material id, 자재 이름)
        for key, ps in groups.items():
            ps.sort(key=lambda p: -used[p["Id"]])
            head = ps[0]
            pr = self.prior(head["Id"])
            if pr:
                m = self.db.get(Material, pr.erp_id)
            else:
                code = s(head["ProductCode"], 30)
                m = existing.get(code.upper()) if code else None
                if m is not None:
                    self.log("Product2", head, "materials", m.id, "merged", f"운영 자재 코드 {m.code} 와 매칭")
                else:
                    sv = head["Family"] == "Service" or SV_NAME.search(head["Name"])
                    name = self.cut("Product2", head["Id"], "Name", head["Name"], 200)
                    spec = s(head["Description__c"], 200)
                    note = lines(("Salesforce 종류", head["Type__c"]), ("버전", head["Version__c"]),
                                 ("설명", head["ProductDescription__c"] or head["Description"]))
                    m = Material(code=code, name=name, spec=spec, category=s(head["Family"], 100),
                                 material_type="SV" if sv else "FG", unit="EA", note=note,
                                 is_active=any(p["IsActive"] == "1" for p in ps),
                                 dup_key=re.sub(r"\s+", "", f"{name}|{spec or ''}").lower())
                    self.db.add(m)
                    self.db.flush()
                    self.log("Product2", head, "materials", m.id, "imported", "용역(SV)" if sv else None)
            for p in ps:
                self.material[p["Id"]] = (m.id, m.name, m.spec)
                if p is not head and not self.prior(p["Id"]):
                    self.log("Product2", p, "materials", m.id, "merged", f"같은 코드 → {m.name} (2-c)")

    def line_note(self, prod_id, *texts, obj="", sf_id=""):
        mid, mname, spec = self.material[prod_id]
        same = lambda a, b: re.sub(r"\s+", "", a or "").lower() == re.sub(r"\s+", "", b or "").lower()
        parts = []
        for t in texts:  # 제품 설명(규격)과 같은 글은 화면에 이미 보이므로 빼고, 같은 글 두 번도 빼기
            t = (t or "").strip()
            if t and not same(t, spec) and not same(t, mname) and not any(same(t, x) for x in parts):
                parts.append(t)
        orig = self.prod_names.get(prod_id)
        if orig and orig != mname:
            parts.insert(0, f"[{orig}]")
        return mid, self.cut(obj, sf_id, "품목 비고", " / ".join(parts), 200)

    # ---------- 3. 거래처 ----------
    def accounts(self):
        accs = self.read("Account")
        self.contacts_rows = self.read("Contact")
        self.opps_rows = self.read("Opportunity")
        self.tasks = self.read("Task")
        self.events = self.read("Event")
        rel = collections.Counter()
        for rows, k in ((self.contacts_rows, "AccountId"), (self.opps_rows, "AccountId"), (self.tasks, "AccountId"),
                        (self.events, "AccountId")):
            for r in rows:
                rel[sid(r[k])] += 1
        won = {r["AccountId"] for r in self.opps_rows if OPP_STAGE.get(r["StageName"]) == "won" and r["StageName"] != "업무이관(대리점 등)"}
        cur_count = collections.defaultdict(collections.Counter)
        for r in self.opps_rows:
            cur_count[r["AccountId"]][r["CurrencyIsoCode"]] += 1

        self.internal = {a["Id"] for a in accs if a["Name"].strip() in INTERNAL_ACCOUNTS | TEST_ACCOUNTS}
        self.test_acc = {a["Id"] for a in accs if a["Name"].strip() in TEST_ACCOUNTS}
        groups = collections.defaultdict(list)
        for a in accs:
            if a["Id"] in self.internal:
                if not self.prior(a["Id"]):
                    self.log("Account", a, None, None, "excluded", "시험용 거래처" if a["Id"] in self.test_acc else "사내 거래처 (3-c)")
                continue
            groups[norm_name(a["Name"]) or a["Id"]].append(a)

        cust = self.db.scalars(select(Customer)).all()
        by_biz = {re.sub(r"\D", "", c.biz_no): c for c in cust if c.biz_no and not c.is_foreign}
        by_norm = {}
        for c in cust:
            by_norm.setdefault(norm_name(c.name), c)
        self.customer = {}  # SF account id → customer id
        self.cust_foreign = {}
        for key, group in groups.items():
            group.sort(key=lambda a: (-rel[a["Id"]], a["CreatedDate"]))
            head = group[0]
            pr = self.prior(head["Id"])
            if pr:
                c = self.db.get(Customer, pr.erp_id) if pr.erp_id else None
                if c is None:  # 이관 뒤 화면에서 지운 계정 (연결된 자료가 없던 것)
                    continue
            else:
                c = self._customer(head, group, by_biz, by_norm, won, cur_count)
            for a in group:
                self.customer[a["Id"]] = c.id
                if a is not head and not self.prior(a["Id"]):
                    self.log("Account", a, "customers", c.id, "merged", f"같은 이름 → {c.name} (3-a)")
            self.cust_foreign[c.id] = c.is_foreign

    def _customer(self, head, group, by_biz, by_norm, won, cur_count):
        country_raw = next((x for a in group for x in (a["Country__c"].strip(), a["BillingCountry"].strip()) if x), "")
        phone = next((a["Phone"] for a in group if a["Phone"].strip()), "")
        if country_raw:
            foreign = country_raw.lower() not in KOREA
        else:
            foreign = not (HANGUL.search(head["Name"]) or KR_PHONE.search(phone))
            if foreign:
                self.review["국가불명_거래처(해외로 넣음)"].append(
                    {"SF ID": head["Id"], "이름": head["Name"], "전화": phone, "웹사이트": head["Website"],
                     "주소": " ".join(x for x in (head["BillingStreet"], head["BillingCity"], head["BillingState"]) if x)})
        biz_digits = re.sub(r"\D", "", next((a["BusinessRegistrationNumber__c"] for a in group if a["BusinessRegistrationNumber__c"].strip()), ""))
        c = None
        if not foreign and len(biz_digits) == 10:
            c = by_biz.get(biz_digits)
        c = c or by_norm.get(norm_name(head["Name"]))
        desc_extra = []
        if c is not None:
            self.log("Account", head, "customers", c.id, "merged", f"운영 고객 {c.name} 과 매칭 (3-d)")
        else:
            biz_no = f"{biz_digits[:3]}-{biz_digits[3:5]}-{biz_digits[5:]}" if not foreign and len(biz_digits) == 10 else None
            raw_biz = next((a["BusinessRegistrationNumber__c"].strip() for a in group if a["BusinessRegistrationNumber__c"].strip()), "")
            if raw_biz and not biz_no:
                desc_extra.append(("사업자번호(원문)", raw_biz))
            cur = "KRW"
            if foreign:
                cc = collections.Counter()
                for a in group:
                    cc.update(cur_count[a["Id"]])
                cur = next((k for k, _ in cc.most_common() if k in ("USD", "EUR", "JPY", "CNY")), "USD")
            addr = " ".join(x.strip() for x in (head["BillingStreet"], head["BillingCity"], head["BillingState"], head["BillingPostalCode"]) if x.strip()) \
                or " ".join(x.strip() for x in (head["ShippingStreet"], head["ShippingCity"], head["ShippingState"], head["ShippingPostalCode"]) if x.strip())
            country = None
            if foreign and country_raw:
                country = COUNTRY.get(country_raw.lower(), country_raw)
            c = Customer(name=self.cut("Account", head["Id"], "Name", head["Name"], 200), is_foreign=bool(foreign), biz_no=biz_no,
                         ceo=s(head["NameOfRepresentative__c"], 100), biz_type=s(head["BusinessType__c"], 100),
                         biz_item=s(head["BusinessItem__c"], 100), address=s(addr, 500), country=country,
                         phone=s(phone, 50), currency=cur, created_at=utc(head["CreatedDate"]))
            self.db.add(c)
            self.db.flush()
            by_norm[norm_name(c.name)] = c
            self.log("Account", head, "customers", c.id, "imported")
        if self.db.get(SalesAccount, c.id) is None:
            others = [a["Name"] for a in group[1:] if a["Name"] != head["Name"]]
            desc = "\n".join(x for x in (
                s(head["Description"]),
                lines(("약칭", head["AbbreviatedName__c"]), ("사업부", head["Division__c"]), ("경로", head["AccountSource"]),
                      *desc_extra, ("Salesforce 에서 합친 이름", ", ".join(others)))) if x) or None
            self.db.add(SalesAccount(customer_id=c.id, owner_id=self.owner(head["OwnerId"]),
                                     account_type="customer" if any(a["Id"] in won for a in group) else "prospect",
                                     industry=s(head["Industry"], 100), website=s(head["Website"], 200), description=desc,
                                     updated_at=utc(head["LastModifiedDate"])))
        return c

    # ---------- 연락처 ----------
    def contacts(self):
        self.contact = {}
        self.contact_cust = {}
        for r in self.contacts_rows:
            acc = sid(r["AccountId"])
            pr = self.prior(r["Id"])
            if pr:
                if pr.erp_id:
                    self.contact[r["Id"]] = pr.erp_id
                    self.contact_cust[r["Id"]] = self.customer.get(acc)
                continue
            if acc in self.internal:
                self.log("Contact", r, None, None, "excluded", "시험용 거래처" if acc in self.test_acc else "사내 거래처 (3-c)")
                continue
            if acc not in self.customer:
                self.log("Contact", r, None, None, "excluded", "거래처 없음 (7-A)")
                continue
            note = lines(("호칭", r["Salutation"]), ("접미", r["Suffix"]), ("팩스", r["Fax"]), ("SNS", r["SNSID__c"]),
                         ("경로", r["LeadSource"]),
                         ("주소", " ".join(x for x in (r["MailingStreet"], r["MailingCity"], r["MailingState"], r["MailingPostalCode"], r["MailingCountry"]) if x.strip())),
                         ("설명", r["Description"]))
            c = SalesContact(customer_id=self.customer[acc], name=person_name(r["FirstName"], r["LastName"], r["MiddleName"])[:100],
                             title=s(r["Title"], 100), phone=s(r["Phone"], 50), mobile=s(r["MobilePhone"], 50),
                             email=s(r["Email"], 200), note=note, owner_id=self.owner(r["OwnerId"]),
                             created_at=utc(r["CreatedDate"]))
            self.db.add(c)
            self.db.flush()
            self.contact[r["Id"]] = c.id
            self.contact_cust[r["Id"]] = c.customer_id
            self.log("Contact", r, "sales_contacts", c.id, "imported")

    # ---------- 4. 영업기회 ----------
    def opportunities(self):
        self.opp = {}  # SF id → (erp id, stage, lost_reason, closed_at, customer id)
        lines_by = collections.defaultdict(list)
        for r in self.oli:
            lines_by[r["OpportunityId"]].append(r)
        for r in self.opps_rows:
            acc = sid(r["AccountId"])
            stage = OPP_STAGE.get(r["StageName"], "prospecting")
            reason = None
            close = day(r["CloseDate"])
            closed_at = utc(r["LastStageChangeDate"]) or (kst_day_start(close) if close else None)
            if r["StageName"] == "업무이관(대리점 등)":
                reason = "업무이관(대리점)"
            elif stage == "lost":
                reason = " / ".join(x.strip() for x in (r["Loss_Type__c"], r["Loss_Reason__c"]) if x.strip()) or "수주 실패"
            elif stage in OPEN_STAGES and close and close < EXPIRE_BEFORE:
                stage, reason = "lost", "기간 경과(Salesforce 이관)"
                closed_at = kst_day_start(close)
            if stage in OPEN_STAGES:
                closed_at = None
            pr = self.prior(r["Id"])
            if pr:
                if pr.erp_id:
                    self.opp[r["Id"]] = (pr.erp_id, stage, reason, closed_at, self.customer.get(acc))
                continue
            if acc in self.internal or acc not in self.customer:
                self.log("Opportunity", r, None, None, "excluded", "시험용 거래처" if acc in self.test_acc else "사내 거래처 (3-c)" if acc in self.internal else "거래처 없음")
                continue
            prob = 100 if stage == "won" else 0 if stage == "lost" else int(float(r["Probability"] or 0))
            desc = "\n".join(x for x in (s(r["Description"]), lines(("고객 구분", r["Type__c"]))) if x) or None
            o = SalesOpportunity(name=self.cut("Opportunity", r["Id"], "Name", r["Name"], 200), customer_id=self.customer[acc],
                                 contact_id=self.contact.get(sid(r["ContactId"])), stage=stage, amount=num(r["Amount"], Decimal(0)),
                                 currency=r["CurrencyIsoCode"] or "KRW", probability=prob, close_date=close or day(r["CreatedDate"]),
                                 source=s(r["LeadSource"], 50), description=desc, lost_reason=reason and reason[:300],
                                 owner_id=self.owner(r["OwnerId"]), closed_at=closed_at, created_at=utc(r["CreatedDate"]),
                                 updated_at=utc(r["LastModifiedDate"]))
            self.db.add(o)
            self.db.flush()
            for i, li in enumerate(sorted(lines_by[r["Id"]], key=lambda x: (int(x["SortOrder"] or 0), x["CreatedDate"])), 1):
                prod = self.pbe.get(li["PricebookEntryId"])
                qty = num(li["Quantity"], Decimal(0))
                price = num(li["UnitPrice"], Decimal(0))
                if num(li["Discount"]) and qty:
                    price = (num(li["TotalPrice"], Decimal(0)) / qty).quantize(Decimal("0.000001"))
                mid, note = self.line_note(prod, li["Description"], obj="OpportunityLineItem", sf_id=li["Id"])
                self.check_line("OpportunityLineItem", li["Id"], r["Name"], prod, qty, price)
                self.db.add(SalesOpportunityLine(opportunity_id=o.id, seq=i, material_id=mid, quantity=qty, unit_price=price, note=note))
            self.opp[r["Id"]] = (o.id, stage, reason, closed_at, o.customer_id)
            self.log("Opportunity", r, "sales_opportunities", o.id, "imported", reason)

    # ---------- 5. 견적 ----------
    def quotes(self):
        synced = {r["SyncedQuoteId"] for r in self.opps_rows if sid(r["SyncedQuoteId"])}
        lines_by = collections.defaultdict(list)
        for r in self.qli:
            lines_by[r["QuoteId"]].append(r)
        for q in self.read("Quote"):
            if self.prior(q["Id"]):
                continue
            op = self.opp.get(q["OpportunityId"])
            if op is None:
                self.log("Quote", q, None, None, "excluded", "영업기회가 이관 제외")
                continue
            opp_id, stage, reason, closed_at, cust_id = op
            sent_at = decided_at = reject = None
            if stage == "won":
                if q["IsSyncing"] == "1" or q["Id"] in synced:
                    status = "accepted"
                else:
                    status, reject = "rejected", "다른 견적으로 수주"
                decided_at = closed_at
            elif stage == "lost":
                status, reject, decided_at = "rejected", reason, closed_at
            elif q["Status"] in ("제출됨", "승인됨"):
                status, sent_at = "sent", utc(q["LastModifiedDate"])
            else:
                status = "draft"
            qd = kst_date(utc(q["CreatedDate"]) or now_utc())
            valid = day(q["ExpirationDate"])
            if valid and valid < qd:
                valid = None
            qlines = sorted(lines_by[q["Id"]], key=lambda x: (int(x["SortOrder"] or 0), int(x["LineNumber"] or 0)))
            prods = [sid(li["Product2Id"]) or self.pbe.get(li["PricebookEntryId"]) for li in qlines]
            has_vat = any(re.search(r"\bvat\b", self.prod_names.get(p, ""), re.I) for p in prods)
            tax = Decimal(0) if self.cust_foreign.get(cust_id) or has_vat else Decimal(10)
            note = lines(("Price term", q["PriceTerm__c"]), ("Warranty", q["Warranty__c"]), ("Packing", q["Packing__c"]),
                         ("Remark", q["Remark__c"]))
            contact = self.contact.get(sid(q["ContactId"]))
            x = SalesQuote(quote_no=f"QT-{q['QuoteNumber']}", customer_id=cust_id, contact_id=contact, opportunity_id=opp_id,
                           title=self.cut("Quote", q["Id"], "Name", q["Name"], 200), quote_date=qd, valid_until=valid,
                           currency=q["CurrencyIsoCode"] or "KRW", tax_rate=tax, status=status,
                           delivery_terms=self.cut("Quote", q["Id"], "Delivery__c", q["Delivery__c"], 200),
                           payment_terms=self.cut("Quote", q["Id"], "PaymentTerm__c", q["PaymentTerm__c"], 200),
                           note=note, reject_reason=reject and reject[:300], owner_id=self.owner(q["OwnerId"]),
                           sent_at=sent_at, decided_at=decided_at, created_at=utc(q["CreatedDate"]),
                           updated_at=utc(q["LastModifiedDate"]))
            self.db.add(x)
            self.db.flush()
            for i, (li, prod) in enumerate(zip(qlines, prods), 1):
                mid, lnote = self.line_note(prod, li["Description"], li["Description2__c"], obj="QuoteLineItem", sf_id=li["Id"])
                qty, price = num(li["Quantity"], Decimal(0)), num(li["UnitPrice"], Decimal(0))
                self.check_line("QuoteLineItem", li["Id"], x.quote_no, prod, qty, price)
                self.db.add(SalesQuoteLine(quote_id=x.id, seq=i, material_id=mid, quantity=qty,
                                           unit_price=price, discount_pct=num(li["Discount"], Decimal(0)),
                                           note=lnote))
            self.log("Quote", q, "sales_quotes", x.id, "imported", f"{status}{' / ' + reject if reject else ''}")

    # ---------- 리드 ----------
    def leads(self):
        self.lead = {}
        for r in self.read("Lead"):
            pr = self.prior(r["Id"])
            if pr:
                if pr.erp_id:
                    self.lead[r["Id"]] = pr.erp_id
                continue
            if r["Company"].strip() in SPAM_LEAD_COMPANIES:
                self.log("Lead", r, None, None, "excluded", "스팸 웹 문의 (7-B)")
                continue
            if is_test_lead(r):
                self.log("Lead", r, None, None, "excluded", "시험용 리드")
                continue
            converted = r["IsConverted"] == "1"
            st, why = r["Status"], None
            if converted or st == "검증됨":
                status = "converted"
            elif st == "작업중":
                status = "working"
            elif st == "종결(변환X)":
                status, why = "unqualified", " / ".join(x for x in ("종결(변환X)", r["Description"].strip()[:200]) if x)
            elif st == "대리점전달":
                status, why = "unqualified", "대리점 전달"
            else:
                status = "new"
            country = (r["Country"] or r["Country__c"]).strip()
            foreign = normalize(country) != "한국" if country else not HANGUL.search(r["LastName"] + r["FirstName"] + r["Company"])
            source = {"?": None, "ì›¹": "웹"}.get(r["LeadSource"].strip(), s(r["LeadSource"], 50))
            name = person_name(r["FirstName"], r["LastName"], r["MiddleName"])
            if r["FirstName"].strip() and r["FirstName"].strip() == r["LastName"].strip():
                self.review["확인_광고성_리드"].append({"SF ID": r["Id"], "이름": name, "회사": r["Company"], "메일": r["Email"],
                                                    "상태": st, "내용": r["Description"][:300]})
            desc = "\n".join(x for x in (s(r["Description"]), lines(
                ("팀", r["Team__c"]), ("웹사이트", r["Website"]), ("국가", country),
                ("주소", " ".join(x for x in (r["Street"], r["City"], r["State"], r["PostalCode"]) if x.strip())))) if x) or None
            ld = SalesLead(name=name[:100], company=self.cut("Lead", r["Id"], "Company", r["Company"], 200) or "(회사 없음)",
                           title=s(r["Title"], 100), phone=s(r["Phone"], 50), mobile=s(r["MobilePhone"], 50), email=s(r["Email"], 200),
                           source=source, industry=s(r["Industry"], 100), is_foreign=bool(foreign), status=status, description=desc,
                           country=lead_country(r), is_unread=r["IsUnreadByOwner"] == "1",
                           unqualified_reason=why and why[:300], owner_id=self.owner(r["OwnerId"]),
                           converted_at=utc(r["ConvertedDate"]) if status == "converted" else None,
                           converted_customer_id=self.customer.get(sid(r["ConvertedAccountId"])) if status == "converted" else None,
                           converted_contact_id=self.contact.get(sid(r["ConvertedContactId"])) if status == "converted" else None,
                           converted_opportunity_id=(self.opp.get(sid(r["ConvertedOpportunityId"])) or (None,))[0] if status == "converted" else None,
                           created_at=utc(r["CreatedDate"]), updated_at=utc(r["LastModifiedDate"]))
            self.db.add(ld)
            self.db.flush()
            self.lead[r["Id"]] = ld.id
            self.log("Lead", r, "sales_leads", ld.id, "imported")

    # ---------- 6. 활동 ----------
    def _links(self, what, who, account):
        """(customer, contact, opportunity, lead, 사내?, SF 연결 있음?)"""
        cust = contact = opp = lead = None
        internal = False
        what, who, account = sid(what), sid(who), sid(account)
        has = bool(what or who or account)
        quote_opp = getattr(self, "quote_opp", {})
        if what and what.startswith("0Q0"):
            what = quote_opp.get(what)
        elif what and what in self.project_acc:  # Salesforce 프로젝트(Project__c) → 그 프로젝트의 고객
            what = self.project_acc[what]
        if what and what.startswith("001"):
            internal |= what in self.internal
            cust = self.customer.get(what)
        elif what and what.startswith("006"):
            o = self.opp.get(what)
            internal |= self.opp_acc.get(what) in self.internal
            if o:
                opp, cust = o[0], o[4]
        if who and who.startswith("003"):
            internal |= self.contact_acc.get(who) in self.internal
            contact = self.contact.get(who)
            cust = cust or self.contact_cust.get(who)
        elif who and who.startswith("00Q"):
            lead = self.lead.get(who)
        if account:
            internal |= account in self.internal
            cust = cust or self.customer.get(account)
        return cust, contact, opp, lead, internal, has

    def activities(self):
        self.opp_acc = {r["Id"]: sid(r["AccountId"]) for r in self.opps_rows}
        self.contact_acc = {r["Id"]: sid(r["AccountId"]) for r in self.contacts_rows}
        self.quote_opp = {q["Id"]: q["OpportunityId"] for q in self.read("Quote")}
        projects = self.read("Project__c") if (self.src / "Project__c.csv").is_file() else []
        self.project_acc = {p["Id"]: sid(p["Customer__c"]) for p in projects}
        project_name = {p["Id"]: p["Name"] for p in projects}
        mails = {}
        for m in self.read("EmailMessage"):
            if sid(m["ActivityId"]):
                mails[m["ActivityId"]] = m
        cv = {r["ContentDocumentId"]: (r["PathOnClient"] or r["Title"]) for r in self.read("ContentVersion") if r["IsLatest"] == "1"}
        files = collections.defaultdict(list)
        mail_ids = {m["Id"] for m in mails.values()}
        for r in self.read("ContentDocumentLink"):
            if r["LinkedEntityId"] in mail_ids and r["ContentDocumentId"] in cv:
                files[r["LinkedEntityId"]].append(cv[r["ContentDocumentId"]])

        def add(obj, r, kind, subject, body, adate, done_at, links, email_to=None, email_cc=None):
            cust, contact, opp, lead, _, _ = links
            a = SalesActivity(kind=kind, subject=self.cut(obj, r["Id"], "Subject", subject or "(제목 없음)", 200), body=body,
                              activity_date=adate, is_done=True, done_at=done_at, customer_id=cust, contact_id=contact,
                              opportunity_id=opp, lead_id=lead, email_to=email_to, email_cc=email_cc,
                              owner_id=self.owner(r["OwnerId"]), created_at=utc(r["CreatedDate"]))
            self.db.add(a)
            self.db.flush()
            self.log(obj, r, "sales_activities", a.id, "imported", kind)

        for t in self.tasks:
            if self.prior(t["Id"]):
                continue
            if (t["WhatId"] or "").startswith("0XB"):
                self.log("Task", t, None, None, "excluded", "목록 이메일 (5-b)")
                continue
            links = self._links(t["WhatId"], t["WhoId"], t["AccountId"])
            cust, contact, opp, lead, internal, has = links
            if internal:
                self.log("Task", t, None, None, "excluded", "사내 거래처 (3-c)")
                continue
            if not has:
                self.log("Task", t, None, None, "excluded", "연결 없음 (5-b)")
                continue
            if not (cust or contact or opp or lead):
                self.log("Task", t, None, None, "excluded", "연결된 자료가 이관 제외")
                continue
            subj = t["Subject"].strip()
            m = mails.get(t["Id"])
            if m or subj.startswith("이메일"):
                kind = "email"
            elif "통화" not in subj and re.search(r"방문|미팅|회의|meeting", subj, re.I):
                kind = "meeting"
            elif t["IsClosed"] != "1":
                kind = "task"
            else:
                kind = "note"
            body, to, cc = t["Description"].strip() or None, None, None
            if t["WhatId"] in project_name:
                body = "\n".join(x for x in (f"프로젝트: {project_name[t['WhatId']]}", body) if x)
            if m:
                text = m["TextBody"].strip() or html_text(m["HtmlBody"])
                head = lines(("보낸 사람", f"{m['FromName']} <{m['FromAddress']}>"), ("숨은 참조", m["BccAddress"]))
                att = files.get(m["Id"])
                body = "\n\n".join(x for x in (head, text, body if body and body not in text else None,
                                                ("첨부(파일은 이관 안 됨): " + ", ".join(att)) if att else None) if x) or None
                to = self.cut("Task", t["Id"], "email_to", m["ToAddress"], 500)
                cc = self.cut("Task", t["Id"], "email_cc", m["CcAddress"], 500)
            adate = day(t["ActivityDate"]) or kst_date(utc(t["CreatedDate"]))
            done_at = utc(t["CompletedDateTime"]) or utc(t["LastModifiedDate"])
            add("Task", t, kind, subj, body, adate, done_at, links, to, cc)

        for e in self.events:
            if self.prior(e["Id"]):
                continue
            links = self._links(e["WhatId"], e["WhoId"], e["AccountId"])
            cust, contact, opp, lead, internal, has = links
            if internal:
                self.log("Event", e, None, None, "excluded", "사내 거래처 (3-c)")
                continue
            if not (cust or contact or opp or lead):
                self.log("Event", e, None, None, "excluded", "개인 일정·연결 없음 (5-b)" if not has
                         else "고객 없는 프로젝트 일정 (5-b)" if e["WhatId"] in project_name else "연결된 자료가 이관 제외")
                continue
            start = utc(e["ActivityDateTime"])
            body = "\n\n".join(x for x in (lines(("프로젝트", project_name.get(e["WhatId"])), ("장소", e["Location"]), ("시간", start and f"{to_kst(start):%Y-%m-%d %H:%M}"),
                                                 ("길이(분)", e["DurationInMinutes"])), e["Description"].strip()) if x) or None
            add("Event", e, "meeting", e["Subject"].strip(), body, kst_date(start or utc(e["CreatedDate"])), start, links)

    def account_files(self):
        """계정에 붙어 있던 파일·노트의 목록. 백업에 파일 내용이 없어 이름·크기·날짜(노트는 앞부분)만 이관 기록에 남긴다."""
        docs = {r["ContentDocumentId"]: r for r in self.read("ContentVersion") if r["IsLatest"] == "1" and r["IsDeleted"] != "1"}
        keep = ("ContentDocumentId", "Title", "PathOnClient", "FileType", "ContentSize", "CreatedDate", "OwnerId")
        for k in self.read("ContentDocumentLink"):
            cid, d = self.customer.get(k["LinkedEntityId"]), docs.get(k["ContentDocumentId"])
            if not cid or not d or k["IsDeleted"] == "1" or self.prior(k["Id"]):
                continue
            row = {"Id": k["Id"], "LinkedEntityId": k["LinkedEntityId"], "TextPreview": html.unescape(d["TextPreview"])} | {f: d[f] for f in keep}
            self.log("ContentDocumentLink", row, "customers", cid, "imported", "목록만 (백업에 파일 내용 없음)")

    def run(self):
        self.load_users()
        self.products()
        self.prod_names = {r["Id"]: r["Name"] for r in self.read("Product2")}
        self.accounts()
        self.contacts()
        self.opportunities()
        self.quotes()
        self.leads()
        self.activities()
        self.account_files()
        self.db.flush()

    def write_report(self):
        self.report.mkdir(parents=True, exist_ok=True)
        for name, rows in self.review.items():
            with open(self.report / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description="Salesforce 백업 → M.SALES 이관")
    ap.add_argument("--src", required=True, help="Salesforce 백업 CSV 폴더 (Account.csv 등이 있는 곳)")
    ap.add_argument("--apply", action="store_true", help="실제로 넣기 (없으면 시험 실행 후 되돌림)")
    ap.add_argument("--report", help="확인 목록 CSV 를 둘 폴더 (기본: 백업 폴더 옆 sf_import_report)")
    a = ap.parse_args()
    src = Path(a.src).resolve()
    if not (src / "Account.csv").is_file():
        sys.exit(f"Account.csv 가 없습니다: {src}")
    report = Path(a.report).resolve() if a.report else src.parent / "sf_import_report"
    from sqlalchemy.engine import make_url
    from app.config import DATABASE_URL
    print(f"DB: {make_url(DATABASE_URL).render_as_string(hide_password=True)}")
    print("모드:", "실제로 넣기 (--apply)" if a.apply else "시험 실행 (넣어 보고 되돌림)")
    db = SessionLocal()
    try:
        imp = Importer(db, src, report)
        imp.run()
        print("\n결과 (객체, 결과: 건수)")
        for (obj, res), n in sorted(imp.count.items()):
            print(f"  {obj:<20} {res:<12} {n:>6}")
        reasons = collections.Counter((r.sf_object, r.reason) for r in imp.new_excluded)
        if reasons:
            print("\n제외 사유")
            for (obj, why), n in sorted(reasons.items()):
                print(f"  {obj:<20} {why:<30} {n:>6}")
        imp.write_report()
        print(f"\n확인 목록: {report}  " + ", ".join(f"{k} {len(v)}" for k, v in imp.review.items()))
        if a.apply:
            db.commit()
            print("\n저장했습니다.")
        else:
            db.rollback()
            print("\n시험 실행이라 되돌렸습니다. 넣으려면 --apply")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
