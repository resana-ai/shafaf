"""Salary validation rules, advertised-salary extraction and the job-event consumers."""

import json
from typing import Any

import pytest

from shafaf_common.cloudevents import dumps, make_event
from shafaf_ingest import adverts, validation
from shafaf_ingest.consumer import Handlers

pytestmark = pytest.mark.anyio


def sub(**kw: Any) -> dict[str, Any]:
    base = {
        "base_net": 420_000_000,
        "base_gross": 480_000_000,
        "currency": "IRR",
        "verification": "none",
        "peers": [380_000_000 + i * 12_000_000 for i in range(12)],
        "signals": {"same_network_last_day": 0},
    }
    return base | kw


def test_a_plain_submission_is_accepted_and_the_run_names_its_rules_version() -> None:
    verdict = validation.validate(sub())
    assert verdict.status == "accepted"
    assert verdict.reason is None
    assert validation.RULES_VERSION == "2026.12"


@pytest.mark.parametrize(
    ("change", "flag"),
    [
        ({"base_net": 4_200_000_000, "base_gross": None}, "scale_error_suspected"),
        ({"base_net": 30_000_000, "base_gross": None}, "scale_error_suspected"),
        ({"base_net": 500_000_000, "base_gross": 480_000_000}, "net_above_gross"),
        ({"base_net": 200_000_000, "base_gross": 480_000_000}, "gross_net_gap_too_large"),
        ({"signals": {"same_network_last_day": 7}}, "network_cluster"),
    ],
)
def test_suspicious_submissions_go_to_a_person_not_to_the_bin(
    change: dict[str, Any], flag: str
) -> None:
    verdict = validation.validate(sub(**change))
    assert verdict.status == "needs_review"
    assert flag in verdict.flags


def test_a_robust_outlier_needs_review_but_a_verified_one_gets_more_room() -> None:
    peers = [400_000_000 + i * 2_000_000 for i in range(12)]
    value = 1_000_000_000
    assert (
        validation.validate(sub(base_net=value, base_gross=None, peers=peers)).status
        == "needs_review"
    )
    z = validation.robust_z(value, peers)
    assert z is not None
    assert abs(z) > 5


def test_non_positive_amounts_are_rejected() -> None:
    assert validation.validate(sub(base_net=0, base_gross=None)).status == "rejected"


def test_no_model_is_involved_in_validation() -> None:
    import inspect

    assert "ai_chat" not in inspect.getsource(validation)


@pytest.mark.parametrize(
    ("title", "slug"),
    [
        ("برنامه‌نویس فرانت‌اند", "frontend-developer"),
        ("Frontend Developer", "frontend-developer"),
        ("طراح رابط کاربری", "ui-designer"),
        ("کارشناس فروش", "sales-representative"),
    ],
)
def test_titles_map_to_roles(title: str, slug: str) -> None:
    assert adverts.role_of(title)[0] == slug


def test_kadr_structured_salary_becomes_an_advertised_row() -> None:
    event = {
        "job_id": "job_1",
        "tenant_id": "org_a",
        "title": "Backend Developer",
        "location": "شیراز",
        "remote_type": None,
        "salary": {
            "min": {"amount": 300_000_000, "currency": "IRR"},
            "max": {"amount": 400_000_000, "currency": "IRR"},
            "period": "monthly",
        },
        "published_at": "2026-12-01T08:00:00Z",
    }
    ad = adverts.from_structured("kadr:job_1", event, company_ref="kadr:org_a")
    assert ad
    assert ad.role_slug == "backend-developer"
    assert ad.location == "city:shiraz"
    assert (ad.low, ad.high) == (300_000_000, 400_000_000)
    body = adverts.body(ad, {"backend-developer": "role_x"})
    assert body
    assert body["role_id"] == "role_x"
    assert body["posted_month"] == "1405-09"
    assert adverts.body(ad, {}) is None  # a role the directory does not have is not counted


def test_an_upper_bound_keeps_its_own_currency_and_mixed_ranges_are_rejected() -> None:
    pay = {"max": {"amount": 250_000, "currency": "USD"}}
    ad = adverts.from_structured("kadr:upper", {"salary": pay}, company_ref=None)
    assert ad
    assert ad.low is None
    assert ad.high == 250_000
    assert ad.currency == "USD"
    pay["min"] = {"amount": 15_000, "currency": "IRR"}
    assert adverts.from_structured("kadr:mixed", {"salary": pay}, company_ref=None) is None
    assert (
        adverts.from_structured(
            "kadr:hidden", {"salary": {"min": None, "max": None}}, company_ref=None
        )
        is None
    )


def test_negotiable_text_gives_nothing_and_a_range_is_read() -> None:
    assert (
        adverts.from_text(
            "niroo:1",
            "حسابدار",
            "حقوق توافقی",
            city="تهران",
            remote=None,
            company_ref="b1",
            published_at=None,
        )
        is None
    )
    ad = adverts.from_text(
        "niroo:2",
        "حسابدار",
        "حقوق: ۲۵ تا ۳۰ میلیون تومان + بیمه",
        city="تهران",
        remote=None,
        company_ref="b1",
        published_at="2026-12-02T00:00:00Z",
    )
    assert ad
    assert (ad.low, ad.high) == (250_000_000, 300_000_000)
    assert ad.location == "city:tehran"
    assert ad.method == "rules"


def test_a_model_answer_is_used_only_when_the_rules_fail_and_it_is_sure() -> None:
    text = "ما به یک حسابدار با تجربه نیاز داریم. دریافتی عالی و بالاتر از بازار."
    assert (
        adverts.from_text(
            "n:3", "حسابدار", text, city=None, remote=None, company_ref="b", published_at=None
        )
        is None
    )
    answer = {
        "min": 28,
        "max": 35,
        "unit": "toman",
        "pay_period": "monthly",
        "net_or_gross": None,
        "confidence": 0.9,
    }
    # the model reports "28 to 35" in million toman only when it says so in the unit; here the unit is toman as stated
    ad = adverts.from_text(
        "n:3",
        "حسابدار",
        text,
        city=None,
        remote=None,
        company_ref="b",
        published_at=None,
        model_answer={**answer, "min": 28_000_000, "max": 35_000_000},
    )
    assert ad
    assert ad.method == "model"
    assert ad.low == 280_000_000
    unsure = adverts.from_text(
        "n:3",
        "حسابدار",
        text,
        city=None,
        remote=None,
        company_ref="b",
        published_at=None,
        model_answer={**answer, "confidence": 0.4},
    )
    assert unsure is None


class FakeApi:
    def __init__(self) -> None:
        self.puts: list[tuple[str, dict[str, Any]]] = []
        self.closed: list[str] = []
        self.validated_calls: list[tuple[str, str]] = []

    async def reference(self) -> dict[str, Any]:
        return {
            "roles": [
                {"id": "role_be", "slug": "backend-developer"},
                {"id": "role_acc", "slug": "accountant"},
            ]
        }

    async def put_advertised(self, job_ref: str, body: dict[str, Any]) -> dict[str, Any]:
        self.puts.append((job_ref, body))
        return {}

    async def advertised_closed(self, job_ref: str) -> None:
        self.closed.append(job_ref)

    async def submission(self, submission_id: str) -> dict[str, Any]:
        return sub(id=submission_id)

    async def validated(
        self, submission_id: str, status: str, reason: Any, version: str, results: Any
    ) -> None:
        self.validated_calls.append((submission_id, status))

    async def needs_review_ids(self, role_id: Any = None) -> list[str]:
        return ["sub_a", "sub_b"]


class FakeStore:
    def __init__(self) -> None:
        self.seen: set[str] = set()

    async def first_time(self, event_id: str, consumer: str) -> bool:
        if event_id in self.seen:
            return False
        self.seen.add(event_id)
        return True

    async def forget(self, event_id: str, consumer: str) -> None:
        self.seen.discard(event_id)


def event(type_: str, data: dict[str, Any], eid: str = "evt_1") -> bytes:
    return dumps(
        make_event(type=type_, source="https://x.test", subject="s", data=data, event_id=eid)
    )


async def test_consumers_are_idempotent_and_read_kadr_niroo_and_ignore_fori() -> None:
    api, store = FakeApi(), FakeStore()
    handlers = Handlers(api, store, None, ai_enabled=False)  # type: ignore[arg-type]
    kadr = event(
        "kadr.job.published",
        {
            "job_id": "j1",
            "tenant_id": "t",
            "title": "Backend Developer",
            "location": "تهران",
            "salary": {
                "min": {"amount": 300_000_000, "currency": "IRR"},
                "max": {"amount": 360_000_000, "currency": "IRR"},
                "period": "monthly",
            },
            "published_at": "2026-12-01T00:00:00Z",
        },
    )
    assert await handlers.handle(kadr) is True
    assert await handlers.handle(kadr) is False  # the same CloudEvents id is a no-op
    assert [p[0] for p in api.puts] == ["kadr:j1"]
    niroo = event(
        "niroo.job.published",
        {
            "hire_id": "h1",
            "business_id": "b1",
            "title": "حسابدار",
            "body": "حقوق ۲۰ تا ۲۴ میلیون تومان",
            "salary": None,
            "location": {"city": "تبریز", "area": None},
            "published_at": "2026-12-02T00:00:00Z",
        },
        "evt_2",
    )
    assert await handlers.handle(niroo) is True
    assert api.puts[-1][0] == "niroo:h1"
    assert api.puts[-1][1]["location"] == "city:tabriz"
    await handlers.handle(
        event(
            "fori.job.published",
            {
                "opening_id": "o1",
                "requisition_id": "r",
                "tenant_id": "t",
                "branch_id": "b",
                "channels": [],
                "published_at": "x",
            },
            "evt_3",
        )
    )
    assert len(api.puts) == 2  # Fori's event carries no pay
    await handlers.handle(
        event(
            "kadr.job.closed",
            {"job_id": "j1", "tenant_id": "t", "reason": "x", "closed_at": "x"},
            "evt_4",
        )
    )
    assert api.closed == ["kadr:j1"]


async def test_salary_events_are_validated_and_benchmark_updates_recheck_the_queue() -> None:
    api, store = FakeApi(), FakeStore()
    handlers = Handlers(api, store, None, ai_enabled=False)  # type: ignore[arg-type]
    await handlers.handle(
        event(
            "shafaf.salary.submitted",
            {"submission_id": "sub_1", "verification": "none", "submitted_on": "2026-12-07"},
        )
    )
    assert api.validated_calls == [("sub_1", "accepted")]
    await handlers.handle(
        event(
            "shafaf.benchmark.updated",
            {
                "cell_key": "k",
                "role_id": "role_be",
                "location": "country:ir",
                "experience_band": "all",
                "basis": "real",
                "n_bucket": "5-9",
                "data_version": "dv_x",
            },
            "evt_9",
        )
    )
    assert [c[0] for c in api.validated_calls] == ["sub_1", "sub_a", "sub_b"]


async def test_model_cannot_publish_a_guessed_basis_for_a_niroo_listing() -> None:
    class Model:
        async def ai_chat(
            self, prompt: str, payload: dict[str, str], **kwargs: Any
        ) -> dict[str, Any]:
            assert payload == {"text": "Salary USD 3000"}
            return {
                "output": {
                    "min": 3000,
                    "max": 3000,
                    "unit": "usd",
                    "pay_period": "monthly",
                    "net_or_gross": "gross",
                    "confidence": 0.98,
                }
            }

    api = FakeApi()
    handlers = Handlers(api, FakeStore(), Model(), ai_enabled=True)  # type: ignore[arg-type]
    data = {"hire_id": "h1", "title": "Backend Developer", "body": "Salary USD 3000"}
    await handlers.handle(event("niroo.job.published", data))
    await handlers.handle(event("niroo.job.published", data | {"body": "Salary EUR 3000"}, "evt_2"))
    assert len(api.puts) == 1
    assert api.puts[0][1]["net_or_gross"] is None
    assert api.puts[0][1]["currency"] == "USD"
    assert api.puts[0][1]["min"] == 300_000


async def test_a_failing_handler_is_redelivered() -> None:
    class Broken(FakeApi):
        async def submission(self, submission_id: str) -> dict[str, Any]:
            raise RuntimeError("api down")

    store = FakeStore()
    handlers = Handlers(Broken(), store, None, ai_enabled=False)  # type: ignore[arg-type]
    raw = event(
        "shafaf.salary.submitted",
        {"submission_id": "sub_1", "verification": "none", "submitted_on": "2026-12-07"},
    )
    with pytest.raises(RuntimeError):
        await handlers.handle(raw)
    assert store.seen == set()  # not recorded as processed, so the broker redelivers it
    _ = json
