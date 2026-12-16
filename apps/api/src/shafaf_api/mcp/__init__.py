"""MCP server of this product, mounted at ``/mcp`` (Streamable HTTP, stateless JSON).

Core's MCP gateway publishes the tools as ``shafaf.<tool>`` and enforces each tool's authority class
(README §5). Tools authenticate exactly like REST (same token, same scope) and answer
``pending_approval`` / ``requires_human`` per the contract instead of acting on their own.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import SimpleNamespace
from typing import Any, cast

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError as SdkToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.types import ASGIApp

from shafaf_api import __version__
from shafaf_api.db import SessionMaker
from shafaf_api.errors import Problem
from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.security import Principal, principal_from_claims
from shafaf_api.security import decode_token as decode_token  # the registry reads it from here
from shafaf_api.settings import Settings


class Authority(StrEnum):
    READ = "read"
    WRITE = "write"
    OUTWARD = "outward"
    CRITICAL = "critical"


@dataclass
class ToolDeps:
    sessionmaker: SessionMaker
    platform: Platform
    settings: Settings
    app: Any = None  # the API itself: actions call its routes in this process


class ToolError(SdkToolError):
    """Shown to the agent as a tool error; carries the RFC 9457 slug for machines."""

    def __init__(self, slug: str, message: str, **extra: Any) -> None:
        detail = "; ".join(f"{k}={v}" for k, v in extra.items())
        super().__init__(f"{slug}: {message}" + (f" ({detail})" if detail else ""))
        self.slug = slug
        self.extra = extra


async def authorize(
    ctx: Context, tool_deps: ToolDeps, *, scope: str, on_behalf_of: bool = False
) -> Principal:
    """Same checks as the REST endpoint the tool mirrors: valid token and scope; contributions need a user."""
    request = ctx.request_context.request
    if request is None:
        raise ToolError("unauthenticated", "Authentication required")
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise ToolError("unauthenticated", "Authentication required")
    token = auth[7:]
    try:
        principal = principal_from_claims(
            await decode_token(token), token, request.headers.get("x-resana-org")
        )
    except Problem as exc:
        raise ToolError(exc.slug, exc.title) from exc
    if scope not in principal.scopes:
        raise ToolError("insufficient-scope", f"Missing scope {scope}")
    if on_behalf_of and principal.kind == "service":
        raise ToolError("not-on-behalf-of", "Only the user's own token may do this")
    return principal


async def count_call(tool_deps: ToolDeps, principal: Principal) -> None:
    """The tools' own rate limit, per person and agent. A mounted server has its own ``app`` on the
    request, so the counter comes from the API that the tools belong to."""
    from shafaf_api.ratelimit import check

    if getattr(getattr(tool_deps.app, "state", None), "limiter", None) is not None:
        request = cast(Request, SimpleNamespace(app=tool_deps.app))
        await check(request, None, "mcp", f"{principal.agent or 'person'}:{principal.sub}")


def arguments_of(ctx: Any) -> dict[str, Any]:
    """The tool's arguments exactly as they arrived, before any default of ours. Core compares them
    with what the person approved, so nothing may be added, left out or put in another form."""
    params = ctx.request_context.params or {}
    return dict(params.get("arguments") or {})


async def gate(
    tool_deps: ToolDeps,
    principal: Principal,
    *,
    authority: Authority,
    action: str,
    summary: str,
    arguments: dict[str, Any],
    key: str,
    subject_only: bool = False,
) -> dict[str, Any] | None:
    """Return the contract response instead of acting, or ``None`` when the tool may proceed.

    - ``critical``: never executed from MCP → ``{"status": "requires_human", ...}``.
    - ``outward`` by an agent outside its autonomy limits → ``{"status": "pending_approval",
      "approval_id": …}`` and nothing happens until a person approves in Core.

    ``arguments`` (see ``arguments_of``) goes unchanged into both the policy question and the
    approval: a pass is used only for the content a person approved. Names and other words for the
    person go in ``summary``. The approval carries no run id: Core leaves the pass only without one.
    """
    if authority is Authority.CRITICAL:
        return {"status": "requires_human"}
    if principal.exchanged:
        return None  # Core's gateway already ran its policy and, for an outward tool, a person's approval
    if authority is Authority.OUTWARD and principal.agent is not None:
        platform = tool_deps.platform
        try:
            decision = (
                await platform.policy_check(
                    agent=principal.agent,
                    on_behalf_of=principal.sub,
                    action=action,
                    action_class=authority.value,
                    org_id=principal.org_id,
                    run_id=principal.run_id,
                    arguments=arguments,
                )
            ).get("decision", "approval")
            if decision == "deny":
                raise ToolError("forbidden", "Not allowed by the autonomy policy")
            if decision == "approval":
                approval = await platform.request_approval(
                    agent=principal.agent,
                    on_behalf_of=principal.sub,
                    action=action,
                    action_class=authority.value,
                    summary=summary,
                    payload=arguments,
                    org_id=principal.org_id,
                    key=key,
                    subject_only=subject_only,
                )
                return {"status": "pending_approval", "approval_id": approval["id"]}
        except (CoreUnavailable, CoreError) as exc:
            raise ToolError(
                "upstream-unavailable", "Resana Core is unavailable; nothing was submitted"
            ) from exc
    return None


def build_mcp(settings: Settings, tool_deps: ToolDeps) -> tuple[MCPServer[Any], ASGIApp]:
    from shafaf_api.mcp.once import OnceServer
    from shafaf_api.mcp.tools import CATALOG, register

    server = OnceServer(
        "shafaf",
        version=__version__,
        instructions=(
            "shafaf tools: salary benchmarks, company insights, net salary calculation and anonymous salary "
            "submission. Respect the authority class of every tool; never guess the unit of an amount."
        ),
    )
    server.deps = tool_deps
    server.changing = frozenset(
        name for name, (authority, _) in CATALOG.items() if authority is not Authority.READ
    )
    register(server, tool_deps)
    app = server.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=settings.mcp_allowed_hosts),
    )
    return server, app
