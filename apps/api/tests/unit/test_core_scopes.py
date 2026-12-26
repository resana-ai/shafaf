"""Shafaf's manifest asks Core v2 for the scopes Shafaf's calls need, and only those.

Core checks a scope on every Platform API route (``platform/core/src/resana_core/scopes.py``: 403
``insufficient_scope`` without it, and a route missing from the table is refused). The API calls Core with
its ``shafaf`` service token, which asks for ``platform``: every core scope the client lists in
``deploy/resana/product.yaml``. These tests read each call in ``CoreClient``, look its route up in Core's own
table and hold the manifest to it (the pattern of Fori's ``test_core_scopes.py``).
"""

import ast
import importlib.util
import re
from functools import cache
from pathlib import Path
from types import ModuleType

import yaml

REPO = Path(__file__).resolve().parents[4]
CLIENT = REPO / "packages" / "py-common" / "src" / "shafaf_common" / "platform.py"
MANIFEST = REPO / "deploy" / "resana" / "product.yaml"
CORE_SCOPES = REPO / "platform" / "core" / "src" / "resana_core" / "scopes.py"


@cache
def core_scopes() -> ModuleType:
    """Core's scope table, loaded from the vendored source (it needs nothing but the stdlib)."""
    spec = importlib.util.spec_from_file_location("vendored_core_scopes", CORE_SCOPES)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _template(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(part.value) if isinstance(part, ast.Constant) else "{}" for part in node.values
        )
    return None


def shafaf_calls() -> list[tuple[str, str]]:
    """Every ``self.request(method, path, ...)`` in ``CoreClient``: (method, path with ``{}``)."""
    calls: list[tuple[str, str]] = []
    for node in ast.walk(ast.parse(CLIENT.read_text())):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "request"
            and len(node.args) >= 2
        ):
            method, path = node.args[0], node.args[1]
            if not (
                isinstance(method, ast.Constant)
                and isinstance(method.value, str)
                and method.value.isupper()
            ):
                continue  # the generic ``request`` wrapper itself
            template = _template(path)
            assert template is not None, f"line {node.lineno}: a literal or f-string path"
            calls.append((str(method.value), template))
    return calls


def route_of(method: str, path: str) -> tuple[str, tuple[str, ...]] | None:
    """The route of Core's table that serves ``path``, and its scopes: the most literal match."""
    scopes = core_scopes()
    probe = path.split("?")[0].replace("{}", "x")
    matches = []
    for (table_method, route), needed in scopes.ROUTE_SCOPES.items():
        pattern = re.sub(r"\{\w+:path\}", ".+", route.removeprefix(scopes.PREFIX))
        pattern = re.sub(r"\{\w+\}", "[^/]+", pattern)
        if table_method == method and re.fullmatch(pattern, probe):
            matches.append((route, needed))
    return min(matches, key=lambda m: m[0].count("{")) if matches else None


def client_scopes(client_id: str) -> list[str]:
    manifest = yaml.safe_load(MANIFEST.read_text())
    (client,) = [c for c in manifest["oidc_clients"] if c["client_id"] == client_id]
    return [str(s) for s in client["scopes"]]


# calls the API makes outside the client (registration is off by default: the manifest registers the product)
OPTIONAL = {("PUT", "/products/{}")}


def test_every_platform_call_is_a_route_core_knows() -> None:
    calls = shafaf_calls()
    assert len(calls) > 15
    unknown = [call for call in calls if route_of(*call) is None]
    assert not unknown, f"Core refuses routes missing from its table: {unknown}"


def test_shafaf_holds_the_scope_of_every_call() -> None:
    scopes = core_scopes()
    held = scopes.held(scopes.defaults(client_scopes("shafaf")))
    short = {
        f"{method} {path}": route[1]
        for method, path in shafaf_calls()
        if (method, path) not in OPTIONAL
        and (route := route_of(method, path))
        and not set(route[1]) <= held
    }
    assert not short, f"shafaf would get 403 insufficient_scope: {short}"


def test_shafaf_lists_no_core_scope_it_does_not_use() -> None:
    scopes = core_scopes()
    needed = {
        s
        for call in shafaf_calls()
        if call not in OPTIONAL and (route := route_of(*call))
        for s in route[1]
    }
    listed = scopes.listed(client_scopes("shafaf"))
    unused = [s for s in listed if not scopes.implied(s) & needed]
    assert not unused, f"listed but never called: {unused}"
    broader = [
        s
        for s in listed
        if s.endswith(":write") and s not in needed and s.replace(":write", ":read") in needed
    ]
    assert not broader, f"a :read is enough for {broader}"


def test_the_web_client_never_gets_staff_scopes_by_default() -> None:
    scopes = core_scopes()
    listed = client_scopes("shafaf-web")
    assert "core.admin" not in scopes.defaults(listed)
