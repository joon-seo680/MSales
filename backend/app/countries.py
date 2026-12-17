"""국가 이름을 하나로 맞춘다: US·USA·United States → 미국.

거래처(kyw 의 이관 변환표)와 같은 한국어 이름을 쓴다. 표에 없는 값(오타·알 수 없는 글자)은 적힌 그대로 둔다.
"""
import re
import unicodedata

# 저장하는 이름: 같은 나라를 가리키는 다른 표기 (대소문자·악센트·마침표는 무시). 첫 번째가 영문 대표 이름
NAMES = {
    "한국": "South Korea, Korea, Republic of Korea, Repulbic of Korea, Korea Republic of, Republic of Korea 대한민국, KR, 대한민국, Seoul, 서울, 창원, 충청남도",
    "미국": "United States, US, USA, United State, United States of America, America",
    "일본": "Japan, JP", "중국": "China, CN", "대만": "Taiwan, R.O.C Taiwan, 台灣, TW", "홍콩": "Hong Kong, China Hong Kong, HK",
    "영국": "United Kingdom, UK, United Kingdon, Great Britain, GB, England", "호주": "Australia, AU", "뉴질랜드": "New Zealand, NZ",
    "캐나다": "Canada", "멕시코": "Mexico, MX", "인도": "India", "싱가폴": "Singapore, Singapor, 싱가포르, SG", "태국": "Thailand",
    "베트남": "Vietnam, Viet Nam, VN", "말레이시아": "Malaysia", "인도네시아": "Indonesia", "필리핀": "Philippines", "몽골": "Mongolia, Mongolian",
    "스리랑카": "Sri Lanka", "파키스탄": "Pakistan", "방글라데시": "Bangladesh", "카자흐스탄": "Kazakhstan", "키르기스스탄": "Kyrgyzstan, Kyrgystan",
    "아제르바이잔": "Azerbaijan, Republic of Azerbaijan", "아르메니아": "Armenia", "파푸아뉴기니": "Papua New Guinea, Papa New Guinea",
    "독일": "Germany, Deutschland", "프랑스": "France", "이탈리아": "Italy, Italia", "스페인": "Spain, España", "포르투갈": "Portugal, 포르투칼",
    "네덜란드": "Netherlands, The Netherlands, Holland", "벨기에": "Belgium", "스위스": "Switzerland", "오스트리아": "Austria", "아일랜드": "Ireland",
    "덴마크": "Denmark", "스웨덴": "Sweden", "노르웨이": "Norway", "핀란드": "Finland", "아이슬란드": "Iceland", "폴란드": "Poland, Polska",
    "체코": "Czech Republic, Czechia, Česká republika", "슬로바키아": "Slovakia", "슬로베니아": "Slovenia", "헝가리": "Hungary", "루마니아": "Romania",
    "불가리아": "Bulgaria", "그리스": "Greece", "몰타": "Malta", "몰도바": "Moldova", "우크라이나": "Ukraine, Украина", "벨라루스": "Belarus",
    "러시아": "Russia, Russian Federation, Rusia, RU, россия", "리투아니아": "Lithuania", "라트비아": "Latvia, Latvija", "알바니아": "Albania",
    "보스니아 헤르체고비나": "Bosnia and Herzegovina", "터키": "Turkey, Türkiye, 튀르키예",
    "아랍에미레이트": "United Arab Emirates, UAE, 아랍에미리트, United Arab Emirates الإمارات العربية", "사우디아라비아": "Saudi Arabia, KSA, KSA (Saudi Arabia), Saudi Araiba",
    "이스라엘": "Israel, IL, Израиль", "카타르": "Qatar", "쿠웨이트": "Kuwait", "오만": "Oman, Sultanate of Oman", "바레인": "Bahrain", "요르단": "Jordan",
    "레바논": "Lebanon", "이란": "Iran", "이라크": "Iraq", "팔레스타인": "Palestine, Palestinian Territory",
    "브라질": "Brazil, Brasil", "아르헨티나": "Argentina", "칠레": "Chile", "페루": "Peru", "콜롬비아": "Colombia", "에콰도르": "Ecuador", "우루과이": "Uruguay",
    "볼리비아": "Bolivia", "과테말라": "Guatemala", "온두라스": "Honduras", "코스타리카": "Costa Rica", "파나마": "Panama", "푸에르토리코": "Puerto Rico", "퀴라소": "Curacao",
    "남아프리카공화국": "South Africa", "케냐": "Kenya", "나이지리아": "Nigeria", "가나": "Ghana", "우간다": "Uganda", "잠비아": "Zambia", "에티오피아": "Ethiopia",
    "이집트": "Egypt", "모로코": "Morocco", "튀니지": "Tunisia", "세네갈": "Senegal", "기니": "Guinea", "카메룬": "Cameroon", "모잠비크": "Mozambique, Moçambique",
    "모리타니": "Mauritania, Mauritanie", "모리셔스": "Mauritius", "코트디부아르": "Ivory Coast, Ivory Cost, Côte d’Ivoire, Cote d'Ivoire",
    "콩고민주공화국": "DR Congo, RDCongo", "콩고공화국": "Congo - Brazzaville, Republic of the Congo", "오세아니아": "Oceania",
}


def _key(v: str) -> str:
    v = "".join(ch for ch in unicodedata.normalize("NFKD", v) if not unicodedata.combining(ch))
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", v).casefold())


_BY_KEY = {_key(a): ko for ko, names in NAMES.items() for a in [ko, *names.split(", ")]}


def normalize(v: str | None) -> str | None:
    v = (v or "").strip()
    return _BY_KEY.get(_key(v), v) or None


def terms(v: str | None) -> str | None:
    """검색용 다른 표기 (미국 → 'United States, US, USA …'). 표에 없으면 None."""
    return NAMES.get(v or "")
