"""Persian text normalisation for storage, search, de-duplication and the moderation rules.

Arabic letter forms (ي ك ة), Persian/Arabic digits, diacritics and the many zero-width and space
variants people paste from chat apps collapse to one canonical form, so «برنامه‌نويس» and
«برنامه‌نویس» match. :func:`finglish_keys` adds a consonant skeleton so that "barname nevis" finds
«برنامه‌نویس» too.
"""

import re
import unicodedata

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_TO_PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_LETTERS = str.maketrans(
    {"ي": "ی", "ى": "ی", "ك": "ک", "ۀ": "ه", "ة": "ه", "ؤ": "و", "إ": "ا", "أ": "ا", "ئ": "ی"}
)
_DIACRITICS = re.compile(r"[ً-ٰٟۖ-ۭ]")
_ZW = re.compile(r"[​‍⁠﻿]")
_ZWNJ_RUNS = re.compile(r"(\s*‌\s*)+")
_SPACES = re.compile(r"\s+")
_THOUSANDS = re.compile(r"(?<=\d)[,٬،'](?=\d{3}\b)")


def to_latin_digits(text: str) -> str:
    return text.translate(_DIGITS)


def to_persian_digits(text: str) -> str:
    return text.translate(_TO_PERSIAN)


def normalize_text(text: str) -> str:
    """Canonical Persian: unified letters, Latin digits, one ZWNJ, single spaces, no diacritics."""
    text = unicodedata.normalize("NFC", text)
    text = text.translate(_LETTERS).translate(_DIGITS)
    text = _DIACRITICS.sub("", text)
    text = _ZW.sub("", text)
    text = _ZWNJ_RUNS.sub("‌", text)
    return _SPACES.sub(" ", text).strip()


def search_key(text: str) -> str:
    """Looser key for fuzzy matching: normalised, lower-cased, ZWNJ treated as a space."""
    return _SPACES.sub(" ", normalize_text(text).replace("‌", " ")).casefold().strip()


def compact_key(text: str) -> str:
    """:func:`search_key` without any space at all: «برنامه نویس» == «برنامه‌نویس» == «برنامهنویس»."""
    return search_key(text).replace(" ", "")


def parse_amount(text: str) -> int | None:
    """An amount typed with Persian, Arabic or Latin digits and any thousands separator."""
    cleaned = _THOUSANDS.sub("", to_latin_digits(text)).replace(" ", "")
    cleaned = re.sub(r"[^\d.]", "", cleaned)
    if not cleaned or cleaned.count(".") > 1:
        return None
    try:
        return round(float(cleaned))
    except ValueError:
        return None


# --- Finglish: a consonant skeleton shared by Persian and Latin spellings -------------------------

_FA_SKELETON = {
    "ب": "b",
    "پ": "p",
    "ت": "t",
    "ط": "t",
    "ث": "s",
    "س": "s",
    "ص": "s",
    "ج": "j",
    "چ": "C",
    "ح": "h",
    "ه": "h",
    "خ": "X",
    "د": "d",
    "ذ": "z",
    "ز": "z",
    "ض": "z",
    "ظ": "z",
    "ر": "r",
    "ژ": "J",
    "ش": "S",
    "ع": "",
    "ء": "",
    "غ": "k",
    "ق": "k",
    "ف": "f",
    "ک": "k",
    "گ": "k",
    "ل": "l",
    "م": "m",
    "ن": "n",
    "و": "v",
    "ی": "",
    "ا": "",
    "آ": "",
}
_LATIN_DIGRAPHS = (("kh", "X"), ("sh", "S"), ("ch", "C"), ("zh", "J"), ("gh", "k"), ("ph", "f"))
_LATIN_SKELETON = str.maketrans(
    {
        "b": "b",
        "p": "p",
        "t": "t",
        "s": "s",
        "j": "j",
        "h": "h",
        "d": "d",
        "z": "z",
        "r": "r",
        "f": "f",
        "k": "k",
        "g": "k",
        "q": "k",
        "l": "l",
        "m": "m",
        "n": "n",
        "v": "v",
        "w": "v",
        "x": "X",
        "c": "s",
    }
)


def _is_persian(text: str) -> bool:
    return any("؀" <= ch <= "ۿ" for ch in text)


def finglish_keys(text: str) -> frozenset[str]:
    """Consonant skeletons of a title. Persian و is a consonant in «نویس» and a vowel in «کوشا»,
    so a Persian text yields two skeletons; a Latin text one. Both sides drop vowels and spaces."""
    base = search_key(text)
    if _is_persian(base):
        keys: set[str] = set()
        for vav in ("v", ""):
            out = []
            words = base.split()
            for word in words:
                letters = []
                for index, ch in enumerate(word):
                    final = index == len(word) - 1
                    if ch == "ه" and final and index > 0:
                        continue  # a final «ه» is the vowel -e: «برنامه» = barname
                    mapped = _FA_SKELETON.get(ch)
                    if mapped is None:
                        mapped = ch if ch.isascii() and ch.isalnum() else ""
                        mapped = mapped.lower().translate(_LATIN_SKELETON) if mapped else ""
                    letters.append(vav if mapped == "v" else mapped)
                out.append("".join(letters))
            keys.add("".join(out))
        return frozenset(k for k in keys if k)
    latin = re.sub(r"[^a-z0-9 ]", "", base.lower())
    for pair, symbol in _LATIN_DIGRAPHS:
        latin = latin.replace(pair, symbol)
    skeleton = "".join(
        ch.translate(_LATIN_SKELETON) if ch.islower() else ch for ch in latin if ch not in "aeiouy "
    )
    return frozenset({skeleton}) if skeleton else frozenset()
