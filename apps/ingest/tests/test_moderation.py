"""Moderation: the rules, the three outcomes with and without a model, waves, and PII recall (spec §11)."""

import random
from typing import Any

import pytest

from shafaf_common import pii
from shafaf_common.platform import CoreClient, CoreUnavailable, StaticTokenProvider
from shafaf_ingest.moderation import pipeline, rules, waves

pytestmark = pytest.mark.anyio


def job(**texts: str) -> dict[str, Any]:
    return {
        "job_id": "mjb_1",
        "target_type": "review",
        "target_id": "rev_1",
        "kind": "initial",
        "company_id": "cmp_1",
        "company_size": "200-999",
        "texts": texts,
    }


class StubCore(CoreClient):
    """A Core whose AI is a function; ``None`` means no model answers (the local reality)."""

    def __init__(self, answer: dict[str, Any] | None) -> None:
        super().__init__("http://x", StaticTokenProvider("t"))
        self.answer, self.calls = answer, 0

    async def ai_chat(
        self,
        prompt_id: str,
        payload: dict[str, Any],
        *,
        locale: str = "fa",
        org_id: str | None = None,
    ) -> dict[str, Any]:
        self.calls += 1
        if self.answer is None:
            raise CoreUnavailable("no model")
        return {"output": self.answer, "prompt_version": prompt_id + "@t"}


CLEAN = {"risk_level": "low", "categories": [], "spans": [], "suggested_action": "publish"}
GOOD = job(
    pros="محیط کار آرام و همکاران حرفه‌ای؛ یادگیری زیاد در پروژه‌های واقعی داشتیم.",
    cons="حقوق با تأخیر چند روزه پرداخت می‌شد و مرخصی‌ها سخت‌گیرانه بود.",
)


async def test_without_a_model_nothing_is_published_automatically() -> None:
    core = StubCore(None)
    result = await pipeline.moderate(GOOD, core=core, ai_enabled=True, seen={})
    assert result["decision"] == "human"
    assert result["ai_used"] is False
    assert core.calls == 1


async def test_a_clean_text_is_auto_published_only_when_the_model_agrees() -> None:
    result = await pipeline.moderate(GOOD, core=StubCore(CLEAN), ai_enabled=True, seen={})
    assert result["decision"] == "auto_publish"
    assert result["ai_used"] is True
    assert result["risk_level"] == "low"
    disagrees = await pipeline.moderate(
        GOOD,
        core=StubCore({**CLEAN, "risk_level": "medium", "suggested_action": "human"}),
        ai_enabled=True,
        seen={},
    )
    assert disagrees["decision"] == "human"
    off = await pipeline.moderate(GOOD, core=StubCore(CLEAN), ai_enabled=False, seen={})
    assert off["decision"] == "human"
    assert off["ai_used"] is False


async def test_personal_data_blocks_auto_publication_even_when_the_model_is_happy() -> None:
    risky = job(
        pros="با آقای رضا احمدی تماس بگیرید ۰۹۱۲۳۴۵۶۷۸۹ تا توضیح بدهد؛ شرکت خوبی بود.",
        cons="هیچ مشکل خاصی نداشتم و محیط کار خوب بود در کل.",
    )
    result = await pipeline.moderate(risky, core=StubCore(CLEAN), ai_enabled=True, seen={})
    assert result["decision"] == "human"
    assert result["risk_level"] == "high"
    assert "personal_data" in result["categories"]
    assert {s["kind"] for s in result["spans"]} >= {"mobile", "name"}


async def test_only_certain_spam_and_exact_duplicates_are_auto_rejected() -> None:
    spam = job(
        pros="عالیییییییییییییییییییی ثبت‌نام کنید t.me/mychannel",
        cons="تخفیف ویژه برای همه کانال تلگرام ما را ببینید حتماً",
    )
    assert (await pipeline.moderate(spam, core=None, ai_enabled=False, seen={}))[
        "decision"
    ] == "auto_reject"
    digest = pipeline.text_hash(GOOD["texts"])
    again = await pipeline.moderate(GOOD, core=None, ai_enabled=False, seen={digest: "rev_0"})
    assert again["decision"] == "auto_reject"
    assert "duplicate" in again["categories"]
    assert again["similar"] == ["rev_0"]
    insulting = job(
        pros="شرکت خوبی بود و محیط کار قابل قبول داشت در مجموع.",
        cons="مدیر آنجا واقعاً احمق بود و هیچ چیز نمی‌فهمید در مورد کار.",
    )
    result = await pipeline.moderate(insulting, core=None, ai_enabled=False, seen={})
    assert result["decision"] == "human"
    assert "insult" in result["categories"]


def test_a_criminal_allegation_about_a_named_person_is_high_risk_but_about_the_company_is_defamation_for_a_human() -> (
    None
):
    named = rules.evaluate(
        {"cons": "مهندس کریمی در این شرکت اختلاس کرده و همه می‌دانند."}, company_size="200-999"
    )
    assert "criminal_allegation" in named.categories
    assert named.risk == "high"
    general = rules.evaluate(
        {"cons": "فکر می‌کنم در حسابداری اختلاس شده بود."}, company_size="200-999"
    )
    assert "defamation" in general.categories
    assert "criminal_allegation" not in general.categories


def test_a_reply_that_says_only_defamation_counts_as_a_threat() -> None:
    reply = rules.evaluate({"body": "این نوشته افترا است."}, kind="response")
    assert "threat" in reply.categories


def test_employer_replies_that_threaten_or_guess_the_author_are_caught() -> None:
    threat = rules.evaluate(
        {"body": "ما را بشناسید؛ از شما شکایت می‌کنیم و پیگرد قانونی خواهد داشت."}, kind="response"
    )
    assert "threat" in threat.categories
    guess = rules.evaluate(
        {"body": "می‌دانیم کی این نظر را نوشته و جوابش را می‌دهیم."}, kind="response"
    )
    assert "identity_guess" in guess.categories
    assert guess.risk == "high"
    polite = rules.evaluate(
        {"body": "از بازخورد شما ممنونیم؛ از مهر ۱۴۰۵ پرداخت حقوق به روز پنجم منتقل شده است."},
        kind="response",
    )
    assert polite.risk == "low"
    assert not polite.categories


def test_small_company_identifying_detail_is_flagged() -> None:
    result = rules.evaluate(
        {"cons": "من تنها طراح آن تیم ۳ نفره بودم و همه چیز دست من بود."}, company_size="10-19"
    )
    assert "identifying_detail" in result.categories


def test_a_wave_needs_volume_and_two_signals() -> None:
    reviews = [
        {
            "id": f"rev_{i}",
            "company_id": "cmp_a",
            "overall": 1,
            "net_hash": "n1" if i < 4 else f"n{i}",
            "text": "این شرکت بدترین تجربه‌ی کاری زندگی من بود و مدیریت بسیار بد بود",
        }
        for i in range(6)
    ]
    found = waves.detect(reviews)
    assert len(found) == 1
    assert found[0].company_id == "cmp_a"
    assert found[0].signals["signals_hit"] >= 2
    assert len(found[0].review_ids) == 6
    organic = [
        {
            "id": f"rev_{i}",
            "company_id": "cmp_b",
            "overall": r,
            "net_hash": f"n{i}",
            "text": f"متن مستقل شماره {i} درباره‌ی موضوع‌های کاملاً متفاوت {i * 7} و مزایا",
        }
        for i, r in enumerate([5, 2, 4, 3, 1, 5])
    ]
    assert waves.detect(organic) == []
    assert waves.detect(reviews[:4]) == []  # not enough volume


def make_pii_cases() -> list[tuple[str, str]]:
    rng = random.Random(11)
    cases: list[tuple[str, str]] = []
    digits_fa = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    for _ in range(14):
        number = "09" + "".join(rng.choice("0123456789") for _ in range(9))
        style = rng.choice(
            [
                number,
                number.translate(digits_fa),
                f"{number[:4]}-{number[4:7]}-{number[7:]}",
                f"+98{number[1:]}",
                f"{number[:4]} {number[4:]}",
            ]
        )
        cases.append((f"برای هماهنگی با من تماس بگیرید {style} ممنون", "mobile"))
    ids = ("0012345679", "1234567891", "0499370899", "0084575948", "1111111112")
    cases += [
        (f"کد ملی من {first} است", "national_id") for first in ids if pii.national_id_valid(first)
    ]
    cases += [
        (f"ایمیل {local}@gmail.com را ببینید", "email")
        for local in ("sara.m", "ali_k", "hr.team", "reza123")
    ]
    names = (
        "آقای رضا احمدی",
        "خانم سارا محمدی",
        "دکتر محمدی",
        "مهندس کریمی",
        "جناب آقای حسینی",
        "استاد رضایی",
    )
    cases += [(f"با {name} صحبت کردم و رفتار بدی داشت", "name") for name in names]
    cases.append(("شماره کارت 6037 9975 1234 5678 را برایم بفرستید", "card"))
    return cases


def test_personal_data_recall_on_the_test_set_is_at_least_95_percent() -> None:
    cases = make_pii_cases()
    hit = sum(
        1
        for text, kind in cases
        if any(
            s.kind == kind or (kind == "card" and s.kind in {"mobile", "card"})
            for s in pii.detect(text)
        )
    )
    assert hit / len(cases) >= 0.95, [
        (t, k) for t, k in cases if not any(s.kind == k for s in pii.detect(t))
    ]


@pytest.mark.parametrize(
    "text",
    [
        "شرکت خوبی بود و مدیر عامل بسیار حرفه‌ای رفتار می‌کرد",
        "در سال ۱۴۰۵ حقوق من ۲۵ میلیون تومان شد",
        "دکتر شدن در این شرکت راحت نیست",
    ],
)
def test_ordinary_sentences_do_not_raise_personal_data_false_alarms(text: str) -> None:
    assert not [s for s in pii.detect(text) if s.severity == "block"]
