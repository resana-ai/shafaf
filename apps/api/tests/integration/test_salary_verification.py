"""Verify a synthetic contribution through the ASGI API and in-memory platform only."""

from datetime import timedelta

import pytest
from sqlalchemy import select
from starlette.datastructures import UploadFile

from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.models.contributions import SalarySubmission, SubmissionVerification
from shafaf_api.platform import CoreError

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture
async def contribution(client, ok, key, as_user, world):
    as_user("usr_sara")
    body = {
        "role_id": world["roles"]["frontend-developer"],
        "company_id": world["companies"]["Acme"],
        "location": "city:shiraz",
        "experience_band": "3-5",
        "employment_type": "full_time",
        "pay_period": "monthly",
        "period": "1405-08",
        "base_net": {"amount": 420_000_000, "currency": "IRR"},
        "entered_unit": "toman",
    }
    created = ok(await client.post("/v1/salary-submissions", json=body, headers=key()), 202)
    url = f"/v1/salary-submissions/{created['id']}"
    card = ok(await client.get(url))
    assert card["period"] == body["period"]
    assert card["links"]["verify"] == url + "/verifications"
    return url, card


async def test_domain_checked_before_challenge_and_only_domain_saved_after_confirmation(
    client, ok, contribution, sessionmaker, platform
):
    url, card = contribution
    endpoint = card["links"]["verify"]

    async def start(email: str | None):
        return await client.post(endpoint, json={"method": "work_email", "email": email})

    for invalid in ("without-domain", "contributor@unrelated.example", None):
        assert (await start(invalid)).status_code == 422
    assert not platform.sent_codes
    address = "contributor@design.acme.example"
    pending = ok(await start(address), 201)
    assert pending["result"] == "pending"
    assert pending["email_domain"] == "design.acme.example"
    assert address not in str(pending)
    assert len(platform.sent_codes) == 1
    assert ok(await client.get(url))["version"] == card["version"]
    verify = f"{endpoint}/{pending['id']}/confirm"
    # FakePlatform's fixed example code with Persian numerals.
    body = {"code": "۱۲۳۴۵۶"}
    assert ok(await client.post(verify, json=body))["result"] == "verified"
    assert (await client.post(verify, json=body)).status_code == 422
    visible = ok(await client.get(url))
    assert visible["verification"] == "work_email"
    assert visible["version"] == card["version"] + 1
    async with system_session(sessionmaker) as db:
        stored = await db.get(SubmissionVerification, pending["id"])
        assert stored.email_domain == "design.acme.example"
        assert stored.otp_id is None
        assert stored.result == "verified"
        row = await db.get(SalarySubmission, card["id"])
        assert address not in str(vars(stored))
        assert address not in str(vars(row))


async def test_expired_confirmation_leaves_contribution_unchanged(client, ok, contribution):
    url, card = contribution
    endpoint = card["links"]["verify"]
    pending = ok(
        await client.post(endpoint, json={"method": "work_email", "email": "review@acme.example"}),
        201,
    )
    clock.travel(timedelta(days=1))
    verify = f"{endpoint}/{pending['id']}/confirm"
    assert (await client.post(verify, json={"code": "123456"})).status_code == 422
    assert ok(await client.get(url)) == card


async def test_starting_a_verification_serializes_against_removal_of_the_same_contribution(
    contribution, client, sessionmaker, monkeypatch, platform, ok
):
    url, card = contribution
    ordinary = platform.send_otp

    async def observe(**fields: str):
        # A concurrent delete must wait for this check. Ordinary reads must remain available.
        async with system_session(sessionmaker) as db:
            assert await db.get(SalarySubmission, card["id"]) is not None
            ready = (
                select(SalarySubmission)
                .where(SalarySubmission.id == card["id"])
                .with_for_update(skip_locked=True)
            )
            assert await db.scalar(ready) is None
        return await ordinary(**fields)

    monkeypatch.setattr(platform, "send_otp", observe)
    started = ok(
        await client.post(
            card["links"]["verify"], json={"method": "work_email", "email": "team@acme.example"}
        ),
        201,
    )
    assert started["result"] == "pending"
    ok(await client.request("DELETE", "/v1/me/contributions", json={"confirm": "DELETE"}))
    assert (await client.get(url)).status_code == 404
    async with system_session(sessionmaker) as db:
        assert await db.get(SubmissionVerification, started["id"]) is None


async def test_document_comparison_returns_field_names_and_deletes_synthetic_text(
    client, ok, contribution, sessionmaker, platform, monkeypatch
):
    original_close = UploadFile.close
    closed = []

    async def track_close(upload: UploadFile) -> None:
        await original_close(upload)
        closed.append(upload.file.closed)

    monkeypatch.setattr(UploadFile, "close", track_close)
    url, card = contribution
    verify = card["links"]["verify"]

    async def send(text: str, kind: str = "text/plain", method: str = "payslip"):
        return await client.post(
            verify, files={"file": ("sample.txt", text.encode(), kind)}, data={"method": method}
        )

    assert (await send("sample", "application/octet-stream")).status_code == 422
    assert (await send("sample", method="work_email")).status_code == 422
    assert closed == [True, True]
    assert not platform.deleted_files
    unreadable = ok(await send(" "), 201)
    assert unreadable["mismatch_fields"] == ["unreadable"]
    wrong = ok(await send("Unrelated · 1405/07 · 10,000,000"), 201)
    assert wrong["mismatch_fields"] == ["period", "amount", "employer"]
    assert wrong["result"] == "failed"
    assert "Unrelated" not in str(wrong)
    assert ok(await client.get(url)) == card
    sample = "Acme آبان ماه ۱۴۰۵ · ۴۲٬۰۰۰٬۰۰۰ · disposable fixture"
    result = ok(await send(sample), 201)
    assert result["mismatch_fields"] == []
    assert result["result"] == "verified"
    assert result["verification"] == "payslip"
    assert result["retained"] is False
    assert closed == [True] * 5
    assert len(set(platform.deleted_files)) == 3
    assert not platform.documents
    saved = ok(await client.get(url))
    assert saved["verification"] == "payslip"
    assert saved["version"] == card["version"] + 1
    async with system_session(sessionmaker) as db:
        row = await db.get(SubmissionVerification, result["id"])
        assert row.result == "verified"
        assert "disposable fixture" not in str(vars(row))


async def test_parser_outage_requests_cleanup_and_does_not_mark_verified(
    contribution, client, ok, platform, monkeypatch
):
    url, card = contribution

    async def unavailable(file_id):
        assert file_id in platform.documents
        raise CoreError(503, {"code": "unavailable"})

    monkeypatch.setattr(platform, "parse_document", unavailable)
    result = ok(
        await client.post(
            card["links"]["verify"],
            files={"file": ("example.txt", b"Acme", "text/plain")},
            data={"method": "payslip"},
        ),
        201,
    )
    assert result["result"] == "failed"
    assert result["mismatch_fields"] == ["unreadable"]
    assert list(platform.documents) == platform.deleted_files
    assert len(platform.deleted_files) == 1
    assert ok(await client.get(url)) == card
