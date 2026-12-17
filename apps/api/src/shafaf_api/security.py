"""Sign in with Resana: OIDC bearer tokens, scopes, the active organisation and internal callers.

- Tokens are verified against Core's JWKS (RS256/ES256, issuer, audience).
- ``X-Resana-Org`` selects the active organisation; membership comes from Core's authorisation
  (``/authz/check``), the employer role (``owner``/``editor``) from ``EmployerAccount``.
- Agent tokens carry an ``act`` claim (RFC 8693). They may contribute *for the user they act for*
  but a service token (client credentials) never may: ``shafaf.contributions:write`` is
  on-behalf-of only (spec §6).
- Moderators are members of the Resana staff organisation (``SHAFAF_OPS_ORG_ID``); decisions that
  need two people are enforced where the decision is taken, not here.
- ``/internal/v1`` accepts only this product's own service client (mTLS in the cluster).
"""

import hmac
import os
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from functools import cache
from typing import Annotated, Any

import anyio
import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from shafaf_api.errors import Problem
from shafaf_api.platform import CoreError, CoreUnavailable, Platform, get_platform
from shafaf_api.settings import get_settings

bearer = HTTPBearer(auto_error=False, description="Access token from Sign in with Resana")


@dataclass(frozen=True, slots=True)
class Principal:
    sub: str
    scopes: frozenset[str]
    org_id: str | None
    token: str = field(repr=False, default="")
    name: str | None = None
    agent: str | None = None  # set when an agent acts on behalf of `sub`
    kind: str = "user"  # user | service | agent
    client_id: str | None = None
    run_id: str | None = None  # Recorded with the tool action.
    exchanged: bool = False  # Core applied its policy and approval checks before exchange.
    assistant: bool = False  # the agent is Resana's own, not an outside app's

    @property
    def is_agent(self) -> bool:
        return self.agent is not None

    @property
    def is_human(self) -> bool:
        return self.kind == "user" and self.agent is None

    @property
    def subject(self) -> str:
        return f"user:{self.sub}"


@cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(str(get_settings().oidc_jwks_url), cache_keys=True, lifespan=300)


async def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        key = await anyio.to_thread.run_sync(_jwks().get_signing_key_from_jwt, token)
        claims: dict[str, Any] = jwt.decode(
            token,
            key.key,
            algorithms=["RS256", "ES256"],
            audience=[settings.oidc_audience, *settings.oidc_extra_audiences],
            issuer=str(settings.oidc_issuer).rstrip("/"),
            options={"require": ["exp", "iat", "sub"]},
        )
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise Problem(401, "invalid-token", "Invalid or expired token") from exc
    return claims


# What the owner of this Resana opened to its own assistant alone (Core's manifest: ``outside:
# false``). It works through a tool of ``mcp/`` and that tool's gate; an agent that calls the API
# itself does not hold these scopes.
ASSISTANT_SCOPES = frozenset(
    {
        "shafaf.contributions:read",
        "shafaf.employer:read",
        "shafaf.employer:write",
    }
)
CORE = "resana-core"


def _is_ours(claims: dict[str, Any]) -> bool:
    """Whether Resana's own assistant is acting. Core's exchange keeps the client that asked first in
    ``azp``: Core itself for a run, or its chat. An outside app or an API key has its own there."""
    listed = os.environ.get("CORE_ASSISTANT_CLIENTS", "resana-copilot").replace(" ", "").split(",")
    act = claims.get("act")
    by_core = isinstance(act, dict) and act.get("sub") == CORE and not act.get("act")
    ours = {CORE, *listed} - {""}
    return by_core and claims.get("token_type") == "exchanged" and claims.get("azp") in ours


def without_tools(principal: Principal) -> Principal:
    """The caller of a route itself: an agent keeps no scope that is for tools only."""
    if not principal.is_agent:
        return principal
    return replace(principal, scopes=principal.scopes - ASSISTANT_SCOPES)


def principal_from_claims(claims: dict[str, Any], token: str, org_id: str | None) -> Principal:
    # A delegation is scoped by Core, even when this person belongs to several workspaces.
    if (
        claims.get("token_type") == "exchanged"
        and org_id is not None
        and org_id != claims.get("org_id")
    ):
        raise Problem(403, "org-mismatch", "Delegation is not valid for this organization")
    scope = claims.get("scope", "")
    scopes = frozenset(scope.split() if isinstance(scope, str) else scope)
    act = claims.get("act")
    # Core's MCP actor contains sub="resana-core", run and agent.
    agent = (act.get("agent") or act.get("sub")) if isinstance(act, dict) else None
    org_id = org_id or claims.get("org_id")
    service = claims.get("token_type") == "service" or claims.get("resana_actor") == "service"
    kind = "agent" if agent else "service" if service else "user"
    return Principal(
        sub=str(claims["sub"]),
        scopes=scopes,
        org_id=org_id,
        token=token,
        name=claims.get("name"),
        agent=agent,
        kind=kind,
        client_id=claims.get("client_id") or claims.get("azp"),
        run_id=act.get("run") if isinstance(act, dict) else None,
        exchanged=claims.get("token_type") == "exchanged",
        assistant=agent is not None and _is_ours(claims),
    )


# Set by mcp/registry.py around the one route behind a tool, after the tool's approval gate let it
# pass, so that the token is not checked twice. A route for people only still refuses an agent.
CLEARED: ContextVar[Principal | None] = ContextVar("shafaf_cleared", default=None)


async def optional_principal(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    x_resana_org: Annotated[
        str | None, Header(description="Active organisation id (org_…)")
    ] = None,
) -> Principal | None:
    """The caller when a valid token is sent, ``None`` for an anonymous visitor."""
    if creds is None:
        return None
    cleared = CLEARED.get()
    if cleared is not None and cleared.token == creds.credentials:
        return cleared  # the token was checked a moment ago, in the tool that calls this route
    claims = await decode_token(creds.credentials)
    return without_tools(principal_from_claims(claims, creds.credentials, x_resana_org))


async def current_principal(
    principal: Annotated[Principal | None, Depends(optional_principal)],
) -> Principal:
    if principal is None:
        raise Problem(401, "unauthenticated", "Authentication required")
    return principal


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]
MaybePrincipal = Annotated[Principal | None, Depends(optional_principal)]


def require_scope(scope: str) -> Callable[..., Awaitable[Principal]]:
    async def dependency(principal: CurrentPrincipal) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        return principal

    return dependency


def require_user(scope: str) -> Callable[..., Awaitable[Principal]]:
    """A person (or an agent acting for one): never a client-credentials service token."""

    async def dependency(principal: CurrentPrincipal) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if principal.kind == "service":
            raise Problem(403, "not-on-behalf-of", "Only the user's own token may do this")
        return principal

    return dependency


def require_human(scope: str) -> Callable[..., Awaitable[Principal]]:
    """A person acting for themselves: not an agent, not a service."""

    async def dependency(principal: CurrentPrincipal) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if not principal.is_human:
            raise Problem(
                403, "human-action-required", "A person must do this", requires_human=True
            )
        return principal

    return dependency


async def is_member(platform: Platform, principal: Principal, org_id: str) -> bool:
    try:
        return await platform.authz_check(
            subject=principal.subject, relation="member", object=f"org:{org_id}", org_id=org_id
        )
    except (CoreUnavailable, CoreError) as exc:
        raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc


def require_org(scope: str) -> Callable[..., Awaitable[Principal]]:
    """Scope + a person who is a member of the organisation in ``X-Resana-Org``."""

    async def dependency(
        principal: CurrentPrincipal, platform: Annotated[Platform, Depends(get_platform)]
    ) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if principal.kind == "service":
            raise Problem(403, "not-on-behalf-of", "Only the user's own token may do this")
        if principal.org_id is None:
            raise Problem(400, "org-required", "Organization header required")
        if not await is_member(platform, principal, principal.org_id):
            raise Problem(403, "forbidden", "Not allowed")
        return principal

    return dependency


async def is_moderator(platform: Platform, principal: Principal) -> bool:
    settings = get_settings()
    if principal.sub in settings.ops_user_ids:
        return True
    if settings.ops_org_id is None:
        return False
    try:
        return await platform.authz_check(
            subject=principal.subject,
            relation="member",
            object=f"org:{settings.ops_org_id}",
            org_id=settings.ops_org_id,
        )
    except CoreUnavailable, CoreError:
        return False


def require_ops(scope: str) -> Callable[..., Awaitable[Principal]]:
    """Internal staff: a scope only staff clients get, a person (never an agent), and membership
    of the staff organisation. Decisions that need a second person check ``sub`` where taken."""

    async def dependency(
        principal: CurrentPrincipal, platform: Annotated[Platform, Depends(get_platform)]
    ) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if not principal.is_human:
            raise Problem(
                403, "human-action-required", "A person must do this", requires_human=True
            )
        if not await is_moderator(platform, principal):
            raise Problem(403, "forbidden", "Not allowed")
        return principal

    return dependency


async def internal_caller(request: Request) -> str:
    """A Shafaf service using mTLS in the cluster or a service token elsewhere."""
    settings = get_settings()
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise Problem(401, "unauthenticated", "Authentication required")
    token = header[7:]
    if settings.internal_token is not None and hmac.compare_digest(
        token, settings.internal_token.get_secret_value()
    ):
        return "internal-token"
    principal = principal_from_claims(await decode_token(token), token, None)
    if principal.kind == "service" and principal.client_id in settings.internal_client_ids:
        return principal.client_id or "service"
    raise Problem(403, "forbidden", "Internal API: shafaf services only")


Internal = Annotated[str, Depends(internal_caller)]
