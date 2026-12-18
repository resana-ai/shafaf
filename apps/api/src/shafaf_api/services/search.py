"""Search behind an adapter (ADR 0001): PostgreSQL full text and trigrams by default, OpenSearch by
configuration (``SHAFAF_SEARCH_BACKEND=opensearch``).

Every text is normalised before it is indexed or queried (Arabic ي/ك to ی/ک, digits, ZWNJ), and
company names also carry their compact and Finglish keys, so «دیجی نو», «دیجی‌نو» and "diginow"
find the same page.
"""

from typing import Any, Protocol

import httpx
from sqlalchemy import Select, case, false, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api.models.content import Review
from shafaf_api.models.public import Company
from shafaf_common.persian import compact_key, finglish_keys, normalize_text, search_key


def company_search_text(
    name_fa: str, name_en: str | None, aliases: list[str], domain: str | None
) -> str:
    parts = [name_fa, name_en or "", *aliases, domain or ""]
    keys: list[str] = []
    for part in parts:
        if not part:
            continue
        keys.append(search_key(part))
        keys.append(compact_key(part))
        keys.extend(sorted(finglish_keys(part)))
    return " ".join(dict.fromkeys(k for k in keys if k))


def content_search_text(*texts: str | None) -> str:
    return " ".join(search_key(t) for t in texts if t)


class SearchAdapter(Protocol):
    async def ranked_companies(
        self, session: AsyncSession, query: str, stmt: Select[Company]
    ) -> Select[Company]:
        """Apply search without a result window so counts and filters see every company."""

    async def companies(self, session: AsyncSession, query: str, limit: int) -> list[str]:
        """Company ids, best first."""

    async def review_ids(self, session: AsyncSession, company_id: str, query: str) -> list[str]:
        """Published review ids of a company whose text matches."""

    async def index_company(self, company: Company) -> None: ...


class PostgresSearch:
    async def ranked_companies(
        self, session: AsyncSession, query: str, stmt: Select[Company]
    ) -> Select[Company]:
        needle = search_key(query)
        if len(needle) < 2:
            return stmt.where(false())
        keys = {needle, compact_key(query), *finglish_keys(query)}
        similarity = func.greatest(*[func.similarity(Company.search_text, k) for k in keys])
        conditions = [Company.search_text.ilike(f"%{k}%") for k in keys if len(k) >= 2]
        return stmt.where(or_(*conditions, similarity > 0.35)).order_by(
            similarity.desc(), Company.name_fa, Company.id
        )

    async def companies(self, session: AsyncSession, query: str, limit: int) -> list[str]:
        stmt = await self.ranked_companies(
            session, query, select(Company).where(Company.status == "active")
        )
        return list((await session.scalars(stmt.with_only_columns(Company.id).limit(limit))).all())

    async def review_ids(self, session: AsyncSession, company_id: str, query: str) -> list[str]:
        tsquery = " & ".join(w for w in search_key(query).split() if len(w) >= 2)
        if not tsquery:
            return []
        stmt = select(Review.id).where(
            Review.company_id == company_id,
            Review.status == "published",
            func.to_tsvector(text("'simple'"), Review.search_text).op("@@")(
                func.to_tsquery(text("'simple'"), tsquery.replace("'", " "))
            ),
        )
        return list((await session.scalars(stmt)).all())

    async def index_company(self, company: Company) -> None:
        return None  # the search text lives on the row; nothing to push


class OpenSearchSearch(PostgresSearch):
    """Companies and reviews in OpenSearch; reads fall back to PostgreSQL when it does not answer."""

    def __init__(self, url: str, client: httpx.AsyncClient | None = None) -> None:
        self._url = url.rstrip("/")
        self._http = client or httpx.AsyncClient(timeout=3)

    async def index_company(self, company: Company) -> None:
        document = {
            "name_fa": company.name_fa,
            "name_en": company.name_en,
            "aliases": company.aliases,
            "domain": company.website_domain,
            "search_text": company.search_text,
            "slug": company.slug,
        }
        try:
            await self._http.put(f"{self._url}/shafaf-companies/_doc/{company.id}", json=document)
        except httpx.HTTPError:
            return None

    async def ranked_companies(
        self, session: AsyncSession, query: str, stmt: Select[Company]
    ) -> Select[Company]:
        # If the local index cannot return the whole ordering, paginate against
        # PostgreSQL. A filter could otherwise exclude the first 500 hits.
        window = 500
        ids = await self.companies(session, query, window)
        if len(ids) >= window:
            return await super().ranked_companies(session, query, stmt)
        if not ids:
            return stmt.where(false())
        rank = case({company_id: i for i, company_id in enumerate(ids)}, value=Company.id)
        return stmt.where(Company.id.in_(ids)).order_by(rank, Company.id)

    async def companies(self, session: AsyncSession, query: str, limit: int) -> list[str]:
        body: dict[str, Any] = {
            "size": limit,
            "_source": False,
            "query": {
                "multi_match": {
                    "query": normalize_text(query),
                    "fields": ["name_fa^3", "name_en^3", "aliases^2", "search_text"],
                    "fuzziness": "AUTO",
                }
            },
        }
        try:
            response = await self._http.post(f"{self._url}/shafaf-companies/_search", json=body)
            response.raise_for_status()
            return [hit["_id"] for hit in response.json()["hits"]["hits"]]
        except httpx.HTTPError, KeyError, ValueError:
            stmt = await super().ranked_companies(
                session, query, select(Company).where(Company.status == "active")
            )
            return list(
                (await session.scalars(stmt.with_only_columns(Company.id).limit(limit))).all()
            )


def build_search(backend: str, opensearch_url: str | None) -> SearchAdapter:
    if backend == "opensearch" and opensearch_url:
        return OpenSearchSearch(opensearch_url)
    return PostgresSearch()
