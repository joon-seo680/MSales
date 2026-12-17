"""PDF 공통: 한글 글꼴과, 그 글꼴에 없는 글자(터키어·한자·이모지)를 다른 글꼴로 그리는 함수.

main 의 app/pdf.py (feature/MSales/kyw) 에서 글꼴 부분만 옮긴 것. 글꼴 경로는 config.FONT_DIRS 에서 파일 이름으로 찾는다.
"""
import unicodedata
from functools import lru_cache
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from . import config


@lru_cache(maxsize=1)
def _font_files() -> dict[str, Path]:
    """글꼴 폴더 안의 파일 이름(소문자) → 경로."""
    out: dict[str, Path] = {}
    for d in config.FONT_DIRS:
        if d.is_dir():
            for f in d.rglob("*.tt[fc]"):
                out.setdefault(f.name.lower(), f)
    return out


def _find(*names: str) -> Path | None:
    return next((_font_files()[n] for n in names if n in _font_files()), None)


FONT = "Helvetica"
_base = Path(config.PDF_FONT_PATH) if config.PDF_FONT_PATH else _find("gulim.ttc", "malgun.ttf", "nanumgothic.ttf")
if _base and _base.exists():
    pdfmetrics.registerFont(TTFont("Base", str(_base), subfontIndex=0))
    FONT = "Base"

# 기본 글꼴에 없는 글자: 앞에서부터 그 글자가 있는 글꼴로. 서버(Linux)는 Dockerfile 이 설치한 글꼴
_FALLBACK_FONTS = [
    ("FbLatin", ["arial.ttf", "dejavusans.ttf"]),  # 라틴 확장·키릴·그리스
    ("FbJa", ["msgothic.ttc"]),  # 일본 한자·가나 (Windows)
    ("FbCjk", ["msyh.ttc", "droidsansfallbackfull.ttf"]),  # 한중일 한자
    ("FbSym", ["seguisym.ttf", "symbola_hint.ttf", "symbola.ttf"]),  # 기호·이모지 (흑백)
]


def _cover(name: str) -> frozenset:
    f = pdfmetrics.getFont(name)
    cmap = getattr(getattr(f, "face", None), "charToGlyph", None)
    return frozenset(cmap) if cmap is not None else frozenset(range(32, 256))  # Helvetica 등 기본 글꼴


@lru_cache(maxsize=1)
def _chain() -> tuple:
    """(글꼴 이름, 그 글꼴이 가진 글자) 목록: 기본 글꼴 → 대신 쓸 글꼴. 있는 파일만."""
    out = [(FONT, _cover(FONT))]
    for name, paths in _FALLBACK_FONTS:
        path = _find(*paths)
        if path:
            try:
                pdfmetrics.registerFont(TTFont(name, str(path), subfontIndex=0))
                out.append((name, _cover(name)))
            except Exception:  # noqa: BLE001 — 읽을 수 없는 글꼴(PostScript 윤곽 등)은 건너뜀
                pass
    return tuple(out)


def warm_up() -> None:
    """대신 쓸 글꼴을 미리 읽어 둠 (서버를 켤 때). 안 하면 켠 뒤 처음 여는 PDF 만 느리다."""
    _chain()


def _font_of(ch: str) -> str | None:
    o = ord(ch)
    return next((n for n, cs in _chain() if o in cs), None)


def runs(s, font: str | None = None) -> list[tuple[str, str]]:
    """글자를 그릴 수 있는 글꼴별로 나눔: [(글꼴, 글자들), ...]. 기본 글꼴에 다 있으면 한 덩어리."""
    s = "" if s is None else str(s)
    base = font or FONT
    cover = _cover(base) if font else _chain()[0][1]
    if all(ord(ch) in cover for ch in s):
        return [(base, s)] if s else []
    out: list[list] = []

    def add(f, ch):
        if out and out[-1][0] == f:
            out[-1][1] += ch
        else:
            out.append([f, ch])

    for ch in s:
        if 0x80 <= ord(ch) <= 0x9F:  # Windows-1252 따옴표 등이 제어 문자로 잘못 들어온 것 → 원래 글자로
            try:
                ch = bytes([ord(ch)]).decode("cp1252")
            except UnicodeDecodeError:
                continue
        if ord(ch) in cover:
            add(base, ch)
        elif unicodedata.category(ch) == "Cf" or 0xFE00 <= ord(ch) <= 0xFE0F:  # 보이지 않는 글자(방향 표시·이모지 꾸밈)는 뺌
            continue
        elif f := _font_of(ch):
            add(f, ch)
        else:
            alt = unicodedata.normalize("NFKC", ch)  # 어느 글꼴에도 없으면 호환 글자로 (㌂ → アンペア)
            if alt != ch and all(ord(a) in cover or _font_of(a) for a in alt):
                for a in alt:
                    add(base if ord(a) in cover else _font_of(a), a)
            else:
                add(base, ch)  # 정말 없는 글자 (빈 네모)
    return [(f, x) for f, x in out]


def text_width(s, size: float, font: str | None = None) -> float:
    return sum(pdfmetrics.stringWidth(x, f, size) for f, x in runs(s, font))


def text_out(t, s, size: float, font: str | None = None) -> None:
    """beginText() 로 만든 글 상자에 글꼴을 바꿔 가며 이어 씀."""
    for f, x in runs(s, font):
        t.setFont(f, size)
        t.textOut(x)


def draw_string(c, x: float, y: float, s, size: float, align: str = "left", font: str | None = None) -> None:
    """c.drawString / drawRightString / drawCentredString 대신 (없는 글자는 다른 글꼴로)."""
    w = text_width(s, size, font)
    x = x - w if align == "right" else x - w / 2 if align == "center" else x
    t = c.beginText(x, y)
    text_out(t, s, size, font)
    c.drawText(t)


def para_markup(s) -> str:
    """Paragraph 용 글: & < > 를 바꾸고, 기본 글꼴에 없는 글자는 <font face> 로 감쌈. 줄바꿈은 <br/>."""
    esc = lambda x: x.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")  # noqa: E731
    return "".join(esc(x) if f == FONT else f'<font face="{f}">{esc(x)}</font>' for f, x in runs(s))
