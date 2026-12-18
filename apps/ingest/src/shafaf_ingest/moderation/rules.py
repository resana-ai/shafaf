"""Rule-based content checks: the fallback that always works, and the first pass when a model also answers.

The lexicons are small on purpose and live in this one file for trust & safety to maintain; they are a
floor, never the whole judgement. Nothing here produces "approve": rules can only find reasons to look.
"""

import re
from dataclasses import dataclass, field

from shafaf_common import pii
from shafaf_common.persian import normalize_text, search_key

# words are compared without half-spaces: «بی‌شرف» and «بیشرف» are the same entry
INSULTS = frozenset(
    "احمق عوضی کثافت بیشرف حرامزاده حروم‌زاده لجن الاغ کودن بیسواد پفیوز ابله نفهم دیوث".replace(
        "‌", ""
    ).split()
)
HATE_MARKERS = frozenset(["نژادپرست", "نژادپرستانه", "تحقیرآمیز"])
CRIMES = frozenset(
    "اختلاس رشوه رشوه‌خوار کلاهبردار کلاهبرداری دزد دزدی سرقت پولشویی قاچاق قاچاقچی تجاوز آزارجنسی ارتشاء ربا جاسوس".replace(
        "‌", ""
    ).split()
)
CONFLICT_PHRASES = (
    "من مدیر این شرکت",
    "من صاحب شرکت",
    "مدیرعامل هستم",
    "من مدیرعامل",
    "ما در شرکت",
    "استخدام می‌کنیم",
    "ما استخدام",
    "رزومه بفرستید",
    "i am the ceo",
    "i own this company",
)
THREAT_PHRASES = (
    "پیگرد قانونی",
    "شکایت می‌کنیم",
    "شکایت خواهیم کرد",
    "از شما شکایت",
    "اقدام قضایی",
    "جرم رایانه‌ای",
    "افترا",
    "تهدید می",
)
IDENTITY_GUESS = (
    "می‌دانیم کی",
    "می‌دانیم چه کسی",
    "نویسنده‌ی این",
    "نویسنده این",
    "کارمند سابق ما که",
    "همان کسی که",
    "شناسایی کردیم",
    "هویت شما",
)
PROMO = re.compile(
    r"(?:t\.me|wa\.me|instagram\.com|ble\.ir|eitaa\.com)/\S+|کانال\s+تلگرام|تخفیف\s+ویژه|ثبت‌?نام\s+کنید",
    re.I,
)
REPEAT_CHAR = re.compile(r"(.)\1{11,}")
TOKEN = re.compile(r"[\w؀-ۿ]+")


@dataclass
class RuleResult:
    categories: set[str] = field(default_factory=set)
    spans: list[dict[str, object]] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    certain_spam: bool = False

    @property
    def risk(self) -> str:
        if self.categories & {
            "personal_data",
            "criminal_allegation",
            "hate",
            "identity_guess",
        } or any(s.get("severity") == "block" for s in self.spans):
            return "high"
        if self.categories:
            return "medium"
        return "low"


def tokens(text: str) -> list[str]:
    return TOKEN.findall(search_key(text))


def compact_tokens(text: str) -> list[str]:
    """Words with half-spaces removed, for lexicon lookups."""
    return TOKEN.findall(normalize_text(text).replace("\u200c", "").casefold())


def evaluate(
    texts: dict[str, str], *, company_size: str | None = None, kind: str = "review"
) -> RuleResult:
    """Run every rule over each section of the text; spans carry the section and offsets into it."""
    result = RuleResult()
    small = company_size in {None, "1-9", "10-19"}
    for section, text in texts.items():
        if not text:
            continue
        words = tokens(text)
        compact = compact_tokens(text)
        folded = " ".join(words)
        for span in pii.detect(text):
            result.spans.append({"section": section, **span.as_dict()})
            if span.kind != "url":  # a link is something to look at, not personal data
                result.categories.add("personal_data")
            result.reasons.append(f"{span.kind}")
        if any(w in INSULTS for w in compact):
            result.categories.add("insult")
            result.reasons.append("insult_word")
        if any(w in HATE_MARKERS for w in compact):
            result.categories.add("hate")
        crimes = [w for w in compact if w in CRIMES]
        if crimes:
            named = any(s["kind"] == "name" and s["section"] == section for s in result.spans)
            result.categories.add("criminal_allegation" if named else "defamation")
            result.reasons.append(
                "criminal_allegation_about_a_person" if named else "criminal_word_about_the_company"
            )
        if any(p in folded for p in map(lambda p: search_key(p), CONFLICT_PHRASES)):
            result.categories.add("conflict_of_interest")
        if kind == "response":
            if any(search_key(p) in folded for p in THREAT_PHRASES):
                result.categories.add("threat")
                result.reasons.append("legal_threat")
            if any(search_key(p) in folded for p in IDENTITY_GUESS):
                result.categories.add("identity_guess")
                result.reasons.append("guesses_the_author")
        if small and re.search(
            r"(?:تنها|تک|فقط\s+یک)\s+(?:طراح|برنامه|نفر|کارمند|مدیر)|تیم\s+(?:۲|۳|2|3)\s+نفر",
            normalize_text(text),
        ):
            result.categories.add("identifying_detail")
        if (
            PROMO.search(text)
            or REPEAT_CHAR.search(text)
            or (
                len(words) >= 8
                and max(words.count(w) for w in set(words)) >= max(8, len(words) // 2)
            )
        ):
            result.categories.add("spam")
            result.certain_spam = bool(PROMO.search(text) or REPEAT_CHAR.search(text))
        letters = sum(c.isalpha() for c in text)
        if len(text) >= 30 and letters / max(len(text), 1) < 0.35:
            result.categories.add("spam")
    return result


def shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    words = tokens(text)
    return {tuple(words[i : i + n]) for i in range(max(0, len(words) - n + 1))}


def similarity(a: str, b: str) -> float:
    """Jaccard similarity of word 3-shingles: near 1 for copied text, near 0 for unrelated text."""
    left, right = shingles(a), shingles(b)
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)
