"""The manifest Core v2 loads is generated from the code and must not drift from it."""

import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[4]


def test_the_checked_in_manifest_is_what_the_code_renders() -> None:
    result = subprocess.run(  # noqa: S603 - our own script, no input from outside
        [sys.executable, str(REPO / "scripts" / "export_manifest.py"), "--check"],
        check=False,
        cwd=REPO,
    )
    assert result.returncode == 0, "run: uv run python scripts/export_manifest.py"


def test_manifest_declares_every_mcp_tool_with_a_class_and_every_scope_is_namespaced() -> None:
    from shafaf_api.mcp.tools import AGENT_SCOPES, CATALOG
    from shafaf_api.security import ASSISTANT_SCOPES

    manifest = yaml.safe_load((REPO / "deploy" / "resana" / "product.yaml").read_text())
    assert set(manifest["tools"]) == set(CATALOG)
    assert manifest["tools"]["submit_salary"] == "outward"
    assert all(s["name"].startswith("shafaf.") for s in manifest["scopes"])
    staff = {s["name"] for s in manifest["scopes"] if s.get("staff_only")}
    assert staff == {"shafaf.moderation:write", "shafaf.reference:write"}
    agent = {s["name"] for s in manifest["scopes"] if s.get("agent")}
    assert (
        {s["name"] for s in manifest["scopes"] if s.get("outside") is False}
        == ASSISTANT_SCOPES
        <= agent
    )
    assert agent == AGENT_SCOPES  # no more than the user allowed: see WAITING in mcp/actions.py
    # a thin event never names its payload: only identifiers are published, and salary submissions never leave the product
    assert "shafaf.salary.submitted" not in manifest["webhook_events"]
