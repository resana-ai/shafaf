"""Pseudonyms, the encrypted link to a person, and the give-to-get access state.

This is the only module that opens ``contributor_links`` (a ``link`` scoped session, a key of its
own) and the only one that turns a pseudonym back into a user id, for exactly four reasons:
telling an author about a decision on their text, a data-subject request, the two-person ``ops``
access path, and the author exercising their own rights (who is recomputed from the token, not
looked up). An architecture test keeps it that way.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.db import scoped
from shafaf_api.errors import Problem
from shafaf_api.models.contributions import (
    ContributorLink,
    SalarySubmission,
    SubmissionVerification,
    UnlockGrant,
)
from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.services.seasons import jalali_year_of
from shafaf_api.settings import Settings
from shafaf_common.crypto import LinkVault, contributor_hash

log = structlog.get_logger()

ALL_PURPOSES = ("salary", "review", "interview", "vote", "report", "access", "suggestion")


@dataclass(frozen=True, slots=True)
class Access:
    level: str  # full | public
    unlock_until: datetime | None
    first_job_available: bool = True

    @property
    def full(self) -> bool:
        return self.level == "full"


class Contributors:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._vault = LinkVault(settings.link_bytes)

    def hash(self, user_id: str, purpose: str) -> str:
        return contributor_hash(self._settings.contributor_bytes, purpose, user_id)

    async def ensure_link(self, session: AsyncSession, user_id: str, purpose: str) -> str:
        """The pseudonym for a purpose, with its encrypted link stored (once)."""
        pseudonym = self.hash(user_id, purpose)
        async with scoped(session, "link"):
            await session.execute(
                insert(ContributorLink)
                .values(
                    contributor_hash=pseudonym,
                    purpose=purpose,
                    user_id_enc=self._vault.seal(pseudonym, user_id),
                    created_at=clock.now(),
                    tenant_id="public",
                )
                .on_conflict_do_nothing()
            )
        return pseudonym

    # --- give to get ----------------------------------------------------------------------------
    async def access(self, session: AsyncSession, user_id: str | None) -> Access:
        if user_id is None:
            return Access("public", None)
        grant = await session.get(UnlockGrant, self.hash(user_id, "access"))
        first_job = grant is None or grant.first_job_year != jalali_year_of(clock.now())
        if grant is not None and grant.unlock_until > clock.now():
            return Access("full", grant.unlock_until, first_job)
        return Access("public", grant.unlock_until if grant else None, first_job)

    async def unlock(
        self,
        session: AsyncSession,
        user_id: str,
        *,
        source: str,
        basis_id: str,
        days: int | None = None,
    ) -> UnlockGrant:
        """A valid contribution opens (or extends) the full data for 12 months, from today."""
        pseudonym = await self.ensure_link(session, user_id, "access")
        now = clock.now()
        window = timedelta(days=days or self._settings.unlock_days)
        grant = await session.get(UnlockGrant, pseudonym, with_for_update=True)
        item = {"id": basis_id, "kind": source, "at": now.isoformat()}
        if grant is None:
            grant = UnlockGrant(
                contributor_hash=pseudonym, unlock_until=now + window, source=source, basis=[item]
            )
            session.add(grant)
        else:
            grant.basis = [*grant.basis, item]
            grant.unlock_until = max(grant.unlock_until, now + window)
            grant.source = source
        await session.flush()
        return grant

    async def first_job(self, session: AsyncSession, user_id: str) -> UnlockGrant:
        """30 days of full access for someone with no job yet, once a Jalali year."""
        pseudonym = await self.ensure_link(session, user_id, "access")
        year = jalali_year_of(clock.now())
        grant = await session.get(UnlockGrant, pseudonym, with_for_update=True)
        if grant is not None and grant.first_job_year == year:
            raise Problem(
                409, "contribution-limit-reached", "The first-job access was used this year"
            )
        grant = await self.unlock(
            session,
            user_id,
            source="first_job",
            basis_id=f"first_job:{year}",
            days=self._settings.first_job_days,
        )
        grant.first_job_year = year
        return grant

    async def release(self, session: AsyncSession, access_hash: str, basis_id: str) -> None:
        """A contribution was rejected or deleted: the access it paid for goes with it."""
        grant = await session.get(UnlockGrant, access_hash, with_for_update=True)
        if grant is None:
            return
        grant.basis = [item for item in grant.basis if item.get("id") != basis_id]
        window = timedelta(days=self._settings.unlock_days)
        first = timedelta(days=self._settings.first_job_days)
        ends = [
            datetime.fromisoformat(item["at"]) + (first if item["kind"] == "first_job" else window)
            for item in grant.basis
        ]
        grant.unlock_until = max(ends) if ends else clock.now()

    async def release_by_hash(
        self, session: AsyncSession, purpose_hash: str, purpose: str, basis_id: str
    ) -> None:
        """Rejection arrives without a user id: find the access pseudonym through the link vault."""
        async with scoped(session, "link"):
            link = await session.get(ContributorLink, purpose_hash)
            user_id = self._vault.open(purpose_hash, link.user_id_enc) if link else None
        if user_id is not None:
            await self.release(session, self.hash(user_id, "access"), basis_id)

    # --- author notifications -------------------------------------------------------------------
    async def user_of(self, session: AsyncSession, pseudonym: str) -> str | None:
        async with scoped(session, "link"):
            link = await session.get(ContributorLink, pseudonym)
            return self._vault.open(pseudonym, link.user_id_enc) if link else None

    async def notify_author(
        self,
        session: AsyncSession,
        platform: Platform,
        pseudonym: str,
        *,
        kind: str,
        title: dict[str, str],
        body: dict[str, str] | None = None,
        link: str | None = None,
    ) -> bool:
        """Tell the author of a text something happened to it. Never includes the text or a figure."""
        user_id = await self.user_of(session, pseudonym)
        if user_id is None:
            return False
        try:
            await platform.notify(user_ids=[user_id], kind=kind, title=title, body=body, link=link)
        except CoreUnavailable, CoreError:
            log.warning("author_notification_failed", kind=kind)
            return False
        return True

    # --- data-subject requests ------------------------------------------------------------------
    async def erase(
        self, session: AsyncSession, user_id: str
    ) -> tuple[dict[str, int], list[tuple[str, str, str]]]:
        """DSR / account deletion: the link first (so the pseudonym can no longer be resolved), then
        everything under every purpose pseudonym. Salary submissions are deleted; a review or an
        interview keeps an empty shell (so an employer reply can say "review deleted") and, when it
        was published, is reported back so the caller emits ``shafaf.review.removed``. Published
        aggregates stay (they are anonymous) and are recomputed without this person at the next batch.

        Returns the counts and the published items ``(kind, id, company_id)`` that were removed.
        """
        from shafaf_api.models.content import InterviewExperience, Review, ReviewVote
        from shafaf_api.models.employer import UserSettings
        from shafaf_api.models.moderation import ContentReport

        hashes = {purpose: self.hash(user_id, purpose) for purpose in ALL_PURPOSES}
        counts: dict[str, int] = {}
        removed: list[tuple[str, str, str]] = []
        async with scoped(session, "link"):
            result: Any = await session.execute(
                delete(ContributorLink).where(ContributorLink.contributor_hash.in_(hashes.values()))
            )
            counts["links"] = result.rowcount or 0
        deleted: Any = await session.execute(
            delete(SalarySubmission).where(SalarySubmission.contributor_hash == hashes["salary"])
        )
        counts["salaries"] = deleted.rowcount or 0
        # Verification history can include a work domain even after the report is gone.
        # Delete after the submissions so a check holding its row lock finishes first.
        await session.execute(
            delete(SubmissionVerification).where(
                SubmissionVerification.contributor_hash == hashes["salary"]
            )
        )
        texts: tuple[tuple[str, Any, str, str], ...] = (
            ("reviews", Review, "review", "company_review"),
            ("interviews", InterviewExperience, "interview", "interview_experience"),
        )
        for name, model, purpose, kind in texts:
            rows = (
                await session.scalars(
                    select(model).where(model.contributor_hash == hashes[purpose])
                )
            ).all()
            counts[name] = len(rows)
            for row in rows:
                if row.status == "published":
                    removed.append((kind, row.id, row.company_id))
                row.status = "withdrawn"
                row.contributor_hash = "erased"
                row.search_text = ""
                for column in ("pros", "cons", "advice", "description"):
                    if hasattr(row, column):
                        setattr(row, column, "" if column in {"pros", "cons"} else None)
                if hasattr(row, "questions"):
                    row.questions = []
        votes: Any = await session.execute(
            delete(ReviewVote).where(ReviewVote.voter_hash == hashes["vote"])
        )
        counts["votes"] = votes.rowcount or 0
        reports = (
            await session.scalars(
                select(ContentReport).where(ContentReport.reporter_hash == hashes["report"])
            )
        ).all()
        for report in reports:
            report.reporter_hash = None  # the case stays, without its reporter
        counts["reports"] = len(reports)
        grants: Any = await session.execute(
            delete(UnlockGrant).where(UnlockGrant.contributor_hash == hashes["access"])
        )
        counts["grants"] = grants.rowcount or 0
        settings: Any = await session.execute(
            delete(UserSettings).where(UserSettings.user_id == user_id)
        )
        counts["settings"] = settings.rowcount or 0
        return counts, removed
