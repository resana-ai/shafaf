"""An amount in a tool is toman; what cannot be meant is refused with what to send."""

import pytest

from shafaf_api.mcp import ToolError
from shafaf_api.mcp.money import converted, plausible, rials, spoken, words

WAGE = 150_000_000  # rials a month


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        (25_000_000, 250_000_000),
        ("25000000", 250_000_000),
        ("۲۵٬۰۰۰٬۰۰۰", 250_000_000),
        ("٢٥٠٠٠٠٠٠", 250_000_000),
        ("۲۵ میلیون تومان", 250_000_000),
        ("۲۵ میلیون و ۳۰۰ هزار تومان", 253_000_000),
        ("۲۵٫۳ میلیون", 253_000_000),
        ("25 million toman", 250_000_000),
        ("۲۵۰٬۰۰۰٬۰۰۰ ریال", 250_000_000),
    ],
)
def test_toman_as_people_say_it_becomes_rials(sent: int | str, expected: int) -> None:
    assert rials(sent, "net_toman") == expected


@pytest.mark.parametrize(
    "sent", [25, "25", "۲۵", "۲۵ تا ۳۵ میلیون تومان", "توافقی", -25_000_000, "", "25 35", 10**13]
)
def test_what_is_not_one_plausible_amount_is_refused_with_what_to_send(sent: int | str) -> None:
    with pytest.raises(ToolError, match="25000000 for 25 million toman"):
        rials(sent, "net_toman")


def test_rials_sent_as_toman_are_asked_about_and_a_confirmed_high_pay_passes() -> None:
    slip = rials(250_000_000, "net_toman")  # 25 million toman, in rials
    with pytest.raises(ToolError, match=r"rials sent as toman.*۲۵ میلیون تومان"):
        plausible(slip, "net_toman", WAGE, confirmed=False, how="")
    plausible(slip, "net_toman", WAGE, confirmed=True, how="")
    with pytest.raises(ToolError, match="below the minimum wage"):
        plausible(rials(25_000, "net_toman"), "net_toman", WAGE, confirmed=True, how="")


def test_an_answer_says_each_amount_in_words() -> None:
    assert words(253_000_000) == "۲۵ میلیون و ۳۰۰ هزار تومان"
    assert words(12_000_000_000) == "۱ میلیارد و ۲۰۰ میلیون تومان"
    assert words(-1_230) == "منفی ۱۲۳ تومان"
    assert words(0) == "۰ تومان"
    assert words(250_000, "USD") == "۲٬۵۰۰ دلار"
    said = spoken(
        {
            "net": 250_000_000,
            "n": 3,
            "p50_range": {"min": 400_000, "max": 500_000, "currency": "USD"},
            "ok": True,
        }
    )
    assert said["net_toman"] == 25_000_000
    assert said["net_words"] == "۲۵ میلیون تومان"
    assert "n_words" not in said
    assert said["p50_range"]["max_words"] == "۵٬۰۰۰ دلار"
    assert "max_toman" not in said["p50_range"]


def test_an_exchange_is_said_in_the_currency_it_gives() -> None:
    rate = {"rate": 1_000_000.0, "pair": "USD/IRR"}
    assert converted({"amount": 2_000_000_000, **rate}, "to_irr")["words"] == "۲۰۰ میلیون تومان"
    back = converted({"amount": 2_000, **rate}, "from_irr")
    assert back["words"] == "۲٬۰۰۰ دلار"
    assert back["rate_words"] == "هر دلار ۱۰۰ هزار تومان"
    assert "toman" not in back
