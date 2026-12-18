"""``search_records``: this product's part of Resana's search over everything a company uses.

Only the public directory is searched: companies and job titles. Reviews, interview experiences and
salary reports are not kinds here, not even a person's own: nothing in a search that a company uses may
say who wrote a report, or that there is one.
"""

from typing import Any

from mcp.server.mcpserver import Context
from sqlalchemy import func, select

from shafaf_api import mcp as gateway
from shafaf_api.db import system_session
from shafaf_api.errors import Problem
from shafaf_api.listing import contains, count, fold, folded
from shafaf_api.mcp import ToolDeps, ToolError, count_call
from shafaf_api.models.public import Company, RoleRef
from shafaf_api.security import principal_from_claims

COMPANIES, ROLES = (
    "shafaf.companies:read",
    "shafaf.salaries:read",
)  # as search_companies, search_roles

# kind, scope, table, its two names, what else is searched, page
KINDS: tuple[tuple[str, str, Any, tuple[Any, Any], tuple[Any, ...], str], ...] = (
    (
        "company",
        COMPANIES,
        Company,
        (Company.name_fa, Company.name_en),
        (Company.website_domain,),
        "/companies/",
    ),
    ("role", ROLES, RoleRef, (RoleRef.title_fa, RoleRef.title_en), (), "/salaries/"),
)


async def search(ctx: Context, deps: ToolDeps, q: str, limit: int) -> dict[str, Any]:
    request = ctx.request_context.request
    auth = request.headers.get("authorization", "") if request is not None else ""
    if request is None or not auth.lower().startswith("bearer "):
        raise ToolError("unauthenticated", "Authentication required")
    token = auth[7:]
    try:
        principal = principal_from_claims(
            await gateway.decode_token(token), token, request.headers.get("x-resana-org")
        )
        await count_call(deps, principal)
    except Problem as exc:
        raise ToolError(exc.slug, exc.detail or exc.title) from exc
    english = request.headers.get("accept-language", "fa").startswith("en")
    needle = fold(q)
    ranked: list[tuple[tuple[bool, bool, int], dict[str, str]]] = []
    total = 0
    if not needle:
        return {"total": 0, "items": []}
    base = str(deps.settings.public_url).rstrip("/")
    async with system_session(deps.sessionmaker) as session:
        for kind, scope, table, names, extra, page in KINDS:
            if scope not in principal.scopes:
                continue
            texts = (*names, *extra, func.array_to_string(table.aliases, "|"))
            stmt = select(table).where(*contains(q, *texts))
            if table is Company:
                stmt = stmt.where(Company.status == "active")
            total += await count(session, stmt)
            # nearest first: the name itself, then a name that has the words together, then the rest
            whole = folded(names[0]).in_([needle]) | folded(names[1]).in_([needle])
            near = folded(*names).contains(needle, autoescape=True)
            rows = await session.execute(
                stmt.add_columns(whole, near)
                .order_by(whole.desc(), near.desc(), folded(names[0]), table.id)
                .limit(limit)
            )
            for position, (row, exact, close) in enumerate(rows):
                fa, en = (
                    (row.name_fa, row.name_en)
                    if isinstance(row, Company)
                    else (row.title_fa, row.title_en)
                )
                title, note = (en, fa) if english and en else (fa, en or "")
                item = {
                    "id": row.id,
                    "kind": kind,
                    "title": title,
                    "note": note,
                    "url": f"{base}{page}{row.slug}",
                }
                # Keep exact names first across both kinds. Interleave equally relevant
                # companies and roles so that Core's short preview can show both.
                ranked.append(((not exact, not close, position), item))
    ranked.sort(key=lambda pair: pair[0])
    return {"total": total, "items": [item for _, item in ranked[:limit]]}
