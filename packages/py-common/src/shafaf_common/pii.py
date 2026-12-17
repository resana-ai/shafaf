"""Rule-based personal-data detection for reviews, interview experiences and employer replies.

Works without any model, so the preview warning and the moderation fallback never depend on ``ai``.
Offsets refer to the *original* text: only digits and the Arabic letter forms are mapped, one
character to one character, so a span can be highlighted or masked in what the author typed.
"""

import re
from dataclasses import dataclass

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک"})

MASK = "▮▮▮"


def fold(text: str) -> str:
    """Digits and letters mapped one to one, so offsets in the result are offsets in ``text``."""
    return text.translate(_DIGITS).translate(_LETTERS)


@dataclass(frozen=True, slots=True)
class Span:
    start: int
    end: int
    kind: str  # mobile | landline | national_id | card | iban | email | url | handle | name
    severity: str  # block: must not publish as is; review: a human decides

    def as_dict(self) -> dict[str, int | str]:
        return {"start": self.start, "end": self.end, "kind": self.kind, "severity": self.severity}


_SEP = r"[\s\-./‌]?"
_MOBILE = re.compile(rf"(?<!\d)(?:\+?98{_SEP}|0098{_SEP}|0)?9(?:{_SEP}\d){{9}}(?!\d)")
_LANDLINE = re.compile(
    rf"(?<!\d)0(?:21|26|31|41|51|71|11|13|17|24|25|28|34|35|38|44|45|54|56|58|61|66|74|76|77|81|83|84|86|87){_SEP}(?:\d{_SEP}){{7}}\d(?!\d)"
)
_DIGIT_RUN = re.compile(r"(?<!\d)\d(?:[\s\-.]?\d){9,17}(?!\d)")
_IBAN = re.compile(r"(?<![A-Za-z0-9])IR[\s]?\d{2}(?:[\s]?\d{4}){5}[\s]?\d{2}(?!\d)", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_URL = re.compile(
    r"(?:https?://|www\.)\S+|\b(?:t\.me|wa\.me|instagram\.com|linkedin\.com|ble\.ir|eitaa\.com|rubika\.ir)/\S*",
    re.IGNORECASE,
)
_HANDLE = re.compile(r"(?<![\w@])@[A-Za-z][\w.]{3,31}")
_HONORIFIC = re.compile(
    r"(?<![؀-ۿ])(?:آقای|اقای|خانم|سرکار\s+خانم|جناب\s+آقای|جناب|دکتر|مهندس|استاد|حاج\s+آقا|حاج‌آقا|سید|مدیر\s+عامل|مدیرعامل|سرپرست|مدیر)"
    r"[\s‌]+([؀-ۿ]{2,}(?:[\s‌][؀-ۿ]{2,}){0,2})"
)
_LATIN_NAME = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Eng)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?")

# words that follow an honorific in ordinary sentences and are not people
_NOT_NAMES = frozenset(
    [
        "عامل",
        "مدیریت",
        "پروژه",
        "ارشد",
        "فنی",
        "فروش",
        "مالی",
        "بخش",
        "تیم",
        "بود",
        "است",
        "بودند",
        "هست",
        "نبود",
        "را",
        "که",
        "با",
        "از",
        "در",
        "به",
        "و",
        "یا",
        "اما",
        "ولی",
        "چون",
        "این",
        "آن",
        "همه",
        "هیچ",
        "خیلی",
        "کل",
        "شرکت",
        "واحد",
        "منابع",
        "انسانی",
    ]
)
_FIRST_NAMES = frozenset(
    [
        "علی",
        "محمد",
        "حسین",
        "حسن",
        "رضا",
        "مهدی",
        "امیر",
        "امین",
        "سعید",
        "سجاد",
        "مجید",
        "حمید",
        "فرهاد",
        "کامران",
        "بهرام",
        "پیمان",
        "آرش",
        "بابک",
        "نیما",
        "پویا",
        "سینا",
        "کیان",
        "سارا",
        "زهرا",
        "فاطمه",
        "مریم",
        "نگار",
        "نازنین",
        "مهسا",
        "الهام",
        "لیلا",
        "سمیرا",
        "شیما",
        "پریسا",
        "مینا",
        "نرگس",
        "آزاده",
        "ندا",
        "نسترن",
        "شقایق",
        "ستاره",
        "ایمان",
        "وحید",
        "شهرام",
        "کاوه",
        "داریوش",
        "بهنام",
        "ناصر",
        "اکبر",
        "اصغر",
        "جواد",
        "مسعود",
        "منصور",
        "هادی",
        "یاسر",
        "یوسف",
        "ابراهیم",
        "اسماعیل",
    ]
)
_NAME_PAIR = re.compile(r"(?<![؀-ۿ])([؀-ۿ]{2,})[\s‌]+([؀-ۿ]{3,})(?![؀-ۿ])")


def national_id_valid(digits: str) -> bool:
    """The Iranian national-id checksum (10 digits, not all equal)."""
    if len(digits) != 10 or not digits.isdigit() or len(set(digits)) == 1:
        return False
    total = sum(int(d) * (10 - i) for i, d in enumerate(digits[:9]))
    remainder = total % 11
    check = int(digits[9])
    return check == remainder if remainder < 2 else check == 11 - remainder


def luhn_valid(digits: str) -> bool:
    if not 13 <= len(digits) <= 19 or not digits.isdigit():
        return False
    total = 0
    for index, char in enumerate(reversed(digits)):
        digit = int(char)
        if index % 2:
            digit *= 2
            digit -= 9 if digit > 9 else 0
        total += digit
    return total % 10 == 0


def _overlaps(spans: list[Span], start: int, end: int) -> bool:
    return any(s.start < end and start < s.end for s in spans)


def detect(text: str) -> list[Span]:
    """Personal data in ``text``, sorted by position, never overlapping."""
    folded = fold(text)
    spans: list[Span] = []

    def add(start: int, end: int, kind: str, severity: str) -> None:
        if not _overlaps(spans, start, end):
            spans.append(Span(start, end, kind, severity))

    for match in _EMAIL.finditer(folded):
        add(match.start(), match.end(), "email", "block")
    for match in _IBAN.finditer(folded):
        add(match.start(), match.end(), "iban", "block")
    for match in _URL.finditer(folded):
        add(match.start(), match.end(), "url", "review")
    for match in _HANDLE.finditer(folded):
        add(match.start(), match.end(), "handle", "block")
    for match in _DIGIT_RUN.finditer(folded):
        digits = re.sub(r"\D", "", match.group())
        if len(digits) in range(13, 20) and luhn_valid(digits):
            add(match.start(), match.end(), "card", "block")
    for match in _MOBILE.finditer(folded):
        add(match.start(), match.end(), "mobile", "block")
    for match in _LANDLINE.finditer(folded):
        add(match.start(), match.end(), "landline", "block")
    for match in re.finditer(r"(?<!\d)\d(?:[\s\-.]?\d){9}(?!\d)", folded):
        digits = re.sub(r"\D", "", match.group())
        if national_id_valid(digits):
            add(match.start(), match.end(), "national_id", "block")
    for match in _HONORIFIC.finditer(text):
        kept = []
        words = list(re.finditer(r"[\u0600-\u06FF]{2,}", match.group(1)))
        # «آقای رضا احمدی» is a person; «آقای احمدی تماس…» is a surname followed by other words
        limit = 2 if words and words[0].group() in _FIRST_NAMES else 1
        for word in words[:limit]:
            if word.group() in _NOT_NAMES:
                break
            kept.append(word)
        if kept:
            add(match.start(), match.start(1) + kept[-1].end(), "name", "review")
    for match in _LATIN_NAME.finditer(text):
        add(match.start(), match.end(), "name", "review")
    for match in _NAME_PAIR.finditer(text):
        first, last = match.group(1), match.group(2)
        if first in _FIRST_NAMES and last not in _NOT_NAMES and last not in _FIRST_NAMES:
            add(match.start(), match.end(), "name", "review")
    return sorted(spans, key=lambda s: s.start)


def mask(text: str, spans: list[Span], *, kinds: set[str] | None = None, token: str = MASK) -> str:
    """The text with the chosen spans replaced (default: all of them)."""
    out, cursor = [], 0
    for span in sorted(spans, key=lambda s: s.start):
        if kinds is not None and span.kind not in kinds:
            continue
        if span.start < cursor:
            continue
        out.append(text[cursor : span.start])
        out.append(token)
        cursor = span.end
    out.append(text[cursor:])
    return "".join(out)


def has_blocking(spans: list[Span]) -> bool:
    return any(s.severity == "block" for s in spans)
