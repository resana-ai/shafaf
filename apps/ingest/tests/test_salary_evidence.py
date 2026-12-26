"""The source ad determines which qualifiers can be persisted, even with a model answer."""

import pytest

from shafaf_ingest import adverts


def extract(text: str, unit: str, low: int, high: int) -> adverts.Ad | None:
    return adverts.from_text(
        "niroo:example",
        "Backend Developer",
        text,
        city=None,
        remote=None,
        company_ref=None,
        published_at="2026-12-20T10:00:00Z",
        model_answer={
            "min": low,
            "max": high,
            "unit": unit,
            "pay_period": "monthly",
            "net_or_gross": "gross",
            "confidence": 0.99,
        },
    )


@pytest.mark.parametrize(
    ("text", "unit", "low", "high", "method", "basis", "currency", "factor"),
    [
        (
            "حقوق ماهانه ۲۰ تا ۲۴ میلیون تومان",
            "toman",
            20_000_000,
            24_000_000,
            "rules",
            None,
            "IRR",
            10,
        ),
        (
            "حقوق خالص ۲۰ تا ۲۴ میلیون تومان",
            "toman",
            20_000_000,
            24_000_000,
            "rules",
            "net",
            "IRR",
            10,
        ),
        (
            "حقوق ناخالص ۲۴۰۰۰۰۰۰۰ ریال",
            "rial",
            240_000_000,
            240_000_000,
            "rules",
            "gross",
            "IRR",
            1,
        ),
        ("حقوق ۲۰ تا ۲۴ م. تومان", "toman", 20_000_000, 24_000_000, "model", None, "IRR", 10),
        ("حقوق خالص ۲۰ تا ۲۴ م. تومان", "toman", 20_000_000, 24_000_000, "model", "net", "IRR", 10),
        (
            "حقوق نا‌خالص ریال ۲۰۰۰۰۰۰۰۰",
            "rial",
            200_000_000,
            200_000_000,
            "model",
            "gross",
            "IRR",
            1,
        ),
        ("Salary NET 3000 to 4000 USD", "usd", 3000, 4000, "rules", "net", "USD", 100),
        ("Gross salary USD 3000", "usd", 3000, 3000, "model", "gross", "USD", 100),
        ("Salary USD 3000 net", "usd", 3000, 3000, "model", "net", "USD", 100),
        (".NET salary USD 3000 plus internet", "usd", 3000, 3000, "model", None, "USD", 100),
        ("Salary USD 3000 net or gross", "usd", 3000, 3000, "model", None, "USD", 100),
        ("Salary USD 3000 not gross", "usd", 3000, 3000, "model", None, "USD", 100),
    ],
)
def test_advertised_salary_body(
    text: str,
    unit: str,
    low: int,
    high: int,
    method: str,
    basis: str | None,
    currency: str,
    factor: int,
) -> None:
    ad = extract(text, unit, low, high)
    assert ad is not None
    assert ad.method == method
    payload = adverts.body(ad, {"backend-developer": "role_be"})
    assert payload is not None
    assert payload["net_or_gross"] == basis
    assert payload["currency"] == currency
    assert (payload["min"], payload["max"]) == (low * factor, high * factor)


@pytest.mark.parametrize(
    ("text", "unit"),
    [
        ("Salary 3000 EUR", "eur"),
        ("Salary 3000 EUR", "usd"),
        ("حقوق ۳۰۰۰ یورو", "usd"),
        ("Salary USD 3000", "rial"),
        ("Salary 3000 USD or 2000 EUR", "usd"),
        ("حقوق ریال ۲۴۰۰۰۰۰۰۰", "toman"),
    ],
)
def test_unsupported_or_contradictory_currency_is_not_persisted(text: str, unit: str) -> None:
    assert extract(text, unit, 3000, 3000) is None
