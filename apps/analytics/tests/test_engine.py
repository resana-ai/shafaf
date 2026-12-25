"""The anonymity guarantees, tested by trying to break them (spec §11 acceptance, §10 rules)."""

import json
import random
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from shafaf_analytics.engine import Fact, Reference, State, build, moved_share
from shafaf_common.anonymity import ROUND_STEP

ROLE = "role_fe"
REF = Reference(
    price_index={f"1405-{m:02d}": 100.0 + m for m in range(1, 10)}
    | {f"1404-{m:02d}": 80.0 + m for m in range(1, 13)},
    role_slugs={ROLE: "frontend-developer", "role_be": "backend-developer"},
)


def fact(
    i: int,
    *,
    role: str = ROLE,
    location: str = "city:shiraz",
    band: str = "3-5",
    company: str | None = None,
    net: int | None = None,
    period: str = "1405-08",
    size: str = "50-199",
    currency: str = "IRR",
    industry: str = "software",
) -> Fact:
    return Fact(
        id=f"sub_{i:05d}",
        contributor=f"c{i:05d}",
        role_id=role,
        location=location,
        experience_band=band,
        period=period,
        currency=currency,
        base_net=net if net is not None else 400_000_000 + i * 7_000_000,
        base_gross=None,
        company_id=company if company is not None else f"cmp_{i % 7}",
        industry=industry,
        size_band=size,
        verification="none",
    )


def published(
    result: Any,
    *,
    location: str = "city:shiraz",
    band: str = "3-5",
    basis: str = "nominal",
    pay: str = "net",
    tail: str = "all",
) -> dict[str, Any] | None:
    key = f"frontend-developer|{location}|{band}|{tail}"
    for cell in result.cells:
        if (
            cell["cell_key"] == key
            and cell["basis"] == basis
            and cell["pay"] == pay
            and cell["series"] == "reported"
        ):
            return cell  # type: ignore[no-any-return]
    return None


def canonical(cells: list[dict[str, Any]]) -> str:
    return json.dumps(
        sorted(cells, key=lambda c: (c["cell_key"], c["series"], c["basis"], c["pay"])),
        sort_keys=True,
    )


def test_four_contributors_publish_nothing_and_five_with_three_companies_publish_a_median() -> None:
    four = build([fact(i) for i in range(4)], REF, State())
    assert published(four) is None
    assert not [c for c in four.cells if c["location"] == "country:ir"]
    five = build([fact(i) for i in range(5)], REF, State())
    cell = published(five)
    assert cell is not None
    assert cell["n_bucket"] == "5-9"
    assert cell["p25"] is None
    assert cell["p75"] is None
    assert cell["p50"] % ROUND_STEP["IRR"] == 0


def test_five_contributors_in_two_companies_are_not_enough() -> None:
    facts = [fact(i, company=f"cmp_{i % 2}") for i in range(8)]
    assert published(build(facts, REF, State())) is None
    assert published(build([*facts, fact(9, company="cmp_9")], REF, State())) is not None


def test_quartiles_need_ten_contributors() -> None:
    nine = published(build([fact(i) for i in range(9)], REF, State()))
    ten = published(build([fact(i) for i in range(10)], REF, State()))
    assert nine is not None
    assert nine["p25"] is None
    assert ten is not None
    assert ten["p25"] is not None
    assert ten["p75"] is not None
    assert ten["n_bucket"] == "10-24"


def test_a_cell_below_the_threshold_leaves_its_parents_published() -> None:
    facts = [fact(i, location="city:isfahan") for i in range(3)] + [
        fact(i + 10, location="city:isfahan-najafabad") for i in range(3)
    ]
    result = build(facts, REF, State())
    assert published(result, location="city:isfahan") is None
    assert (
        published(result, location="province:isfahan") is not None
    )  # six people together may speak
    assert published(result, location="country:ir") is not None


def test_adding_fewer_than_three_contributors_changes_nothing_published() -> None:
    """The differencing test: one or two new people do not change any published figure, byte for byte."""
    base = [fact(i) for i in range(6)]
    first = build(base, REF, State())
    for extra in (1, 2):
        again = build(
            [*base, *[fact(100 + j, net=900_000_000) for j in range(extra)]], REF, first.state
        )
        assert canonical(again.cells) == canonical(first.cells)
    third = build([*base, *[fact(100 + j, net=900_000_000) for j in range(3)]], REF, first.state)
    assert canonical(third.cells) != canonical(first.cells)


def test_removing_fewer_than_three_contributors_changes_nothing_published_either() -> None:
    base = [fact(i) for i in range(9)]
    first = build(base, REF, State())
    after_deletion = build(base[2:], REF, first.state)  # two people deleted their data
    assert canonical(after_deletion.cells) == canonical(first.cells)


def test_a_cell_that_falls_below_the_threshold_stops_being_published() -> None:
    first = build([fact(i) for i in range(6)], REF, State())
    smaller = build([fact(i) for i in range(4)], REF, first.state)
    assert published(first) is not None
    assert published(smaller) is None
    assert smaller.dropped > 0


def test_no_individual_figure_pseudonym_or_count_is_in_a_cell() -> None:
    facts = [fact(i) for i in range(12)]
    result = build(facts, REF, State())
    dump = json.dumps(result.cells)
    for item in facts:
        assert item.contributor not in dump
        assert item.id not in dump
    for cell in result.cells:
        assert set(cell) <= {
            "cell_key",
            "series",
            "basis",
            "pay",
            "currency",
            "level",
            "role_id",
            "location",
            "experience_band",
            "company_id",
            "industry",
            "size_band",
            "p25",
            "p50",
            "p75",
            "n_bucket",
            "companies_bucket",
            "confidence",
            "cpi_base_month",
            "trend",
            "histogram",
        }
        assert cell["n_bucket"] in {"5-9", "10-24", "25-49", "50-99", "100-249", "250+"}
        for point in cell["trend"]:
            assert set(point) == {"year", "season", "p50", "n_bucket"}
    exact_amounts = {f.base_net for f in facts}
    assert not exact_amounts & {
        c[k] for c in result.cells for k in ("p25", "p50", "p75") if c[k] is not None
    }


def test_company_cells_need_five_people_and_a_company_of_fifty_or_more() -> None:
    small_company = [fact(i, company="cmp_small", size="10-19") for i in range(8)]
    assert not [
        c for c in build(small_company, REF, State()).cells if c["company_id"] == "cmp_small"
    ]
    big = [fact(i, company="cmp_big", size="50-199") for i in range(5)]
    cells = [c for c in build(big, REF, State()).cells if c["company_id"] == "cmp_big"]
    assert cells
    assert all(c["level"] == "company" for c in cells)
    few = [fact(i, company="cmp_big", size="50-199") for i in range(4)]
    assert not [c for c in build(few, REF, State()).cells if c["company_id"] == "cmp_big"]


def test_real_series_adjusts_with_the_price_index_and_names_its_base_month() -> None:
    facts = [fact(i, period="1405-01") for i in range(6)]
    result = build(facts, REF, State())
    nominal, real = published(result, basis="nominal"), published(result, basis="real")
    assert nominal
    assert real
    assert real["cpi_base_month"] == "1405-09"
    assert nominal["cpi_base_month"] is None
    assert real["p50"] > nominal["p50"]  # prices rose since 1405-01


def test_when_only_the_inflation_base_moves_a_held_cell_is_rescaled_by_one_public_factor() -> None:
    facts = [fact(i, period="1405-01") for i in range(6)]
    first = build(facts, REF, State())
    later = Reference(price_index={**REF.price_index, "1405-10": 115.0}, role_slugs=REF.role_slugs)
    again = build(facts, later, first.state)
    before, after = published(first, basis="real"), published(again, basis="real")
    assert before
    assert after
    assert after["cpi_base_month"] == "1405-10"
    assert abs(after["p50"] / before["p50"] - 115.0 / 109.0) < 0.02
    assert published(first, basis="nominal") == published(again, basis="nominal")


def test_advertised_pay_is_a_separate_labelled_series_under_the_same_thresholds() -> None:
    ads = [
        {
            "job_ref": f"kadr:{i}",
            "role_id": ROLE,
            "location": "city:shiraz",
            "min": 300_000_000,
            "max": 400_000_000 + i * 10_000_000,
            "currency": "IRR",
            "pay_period": "monthly",
            "company_ref": f"co{i}",
        }
        for i in range(5)
    ]
    result = build([], REF, State(), advertised=ads)
    cells = [c for c in result.cells if c["series"] == "advertised"]
    assert cells
    assert all(c["cell_key"].endswith("|advertised") for c in cells)
    assert not [
        c for c in build([], REF, State(), advertised=ads[:4]).cells if c["series"] == "advertised"
    ]
    # ads of one company count once
    same = [{**a, "company_ref": "one"} for a in ads]
    assert not [
        c for c in build([], REF, State(), advertised=same).cells if c["series"] == "advertised"
    ]


def test_foreign_currency_is_its_own_series() -> None:
    usd = [
        fact(
            i,
            location="remote_international",
            currency="USD",
            net=300_000 + i * 20_000,
            company=f"cmp_{i}",
        )
        for i in range(6)
    ]
    result = build(usd, REF, State())
    cells = [c for c in result.cells if c["currency"] == "USD"]
    assert cells
    assert all(c["cell_key"].endswith("|USD") for c in cells)
    assert not [c for c in result.cells if c["currency"] == "IRR"]


def test_the_quality_gate_measures_how_many_cells_moved() -> None:
    before = [
        {"cell_key": f"k{i}", "pay": "net", "basis": "real", "series": "reported", "p50": 100}
        for i in range(100)
    ]
    after = [dict(c, p50=150 if i < 10 else 101) for i, c in enumerate(before)]
    share, compared = moved_share(before, after)
    assert compared == 100
    assert abs(share - 0.10) < 1e-9


def test_output_is_deterministic_whatever_the_order_of_facts() -> None:
    facts = [
        fact(i, location=random.Random(i).choice(["city:shiraz", "city:tehran"])) for i in range(40)
    ]
    shuffled = list(facts)
    random.Random(7).shuffle(shuffled)
    assert canonical(build(facts, REF, State()).cells) == canonical(
        build(shuffled, REF, State()).cells
    )


@given(
    st.lists(
        st.tuples(
            st.sampled_from(["city:shiraz", "city:tehran", "city:tabriz", "remote_domestic"]),
            st.sampled_from(["0-1", "3-5", "8-12"]),
            st.integers(150_000_000, 900_000_000),
            st.integers(0, 9),
        ),
        min_size=0,
        max_size=60,
    )
)
@settings(max_examples=60, deadline=None)
def test_property_every_published_cell_is_backed_by_enough_distinct_people(
    rows: list[tuple[str, str, int, int]],
) -> None:
    facts = [
        fact(i, location=loc, band=band, net=net, company=f"cmp_{co}")
        for i, (loc, band, net, co) in enumerate(rows)
    ]
    result = build(facts, REF, State())
    for key, entry in result.state.cells.items():
        if "company:" in key:
            assert len(entry["members"]) >= 5
        else:
            assert len(entry["members"]) >= 5
    for cell in result.cells:
        if cell["p25"] is not None:
            assert cell["n_bucket"] != "5-9"
        for amount in (cell["p25"], cell["p50"], cell["p75"]):
            assert (
                amount is None
                or amount % ROUND_STEP["IRR"] == 0
                or amount >= 100 * ROUND_STEP["IRR"]
            )
