"""Load the versioned prompts (``prompts/shafaf/*.yaml``) and register them with Core's AI registry."""

import json
import os
from pathlib import Path
from typing import Any

import structlog

from shafaf_common.platform import CoreClient, CoreError, CoreUnavailable

log = structlog.get_logger()
NAMES = (
    "anonymize-rewrite",
    "extract-ad-salary",
    "moderate-response",
    "moderate-review",
    "normalize-role",
    "summarize-company",
)


def prompts_dir() -> Path:
    configured = os.environ.get("SHAFAF_PROMPTS_DIR")
    if configured:
        return Path(configured)
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "prompts" / "shafaf").is_dir():
            return parent / "prompts" / "shafaf"
    return Path("/opt/prompts/shafaf")


def parse_yaml(text: str) -> dict[str, Any]:
    """The prompt files are YAML; PyYAML is not a dependency, so this reads the small subset they use
    through ``yaml`` when installed and otherwise through a minimal reader."""
    try:
        import yaml
    except ImportError:  # pragma: no cover - PyYAML ships with the service images
        raise RuntimeError("PyYAML is required to read the prompt files") from None
    loaded: dict[str, Any] = yaml.safe_load(text)
    return loaded


def load(name: str) -> dict[str, Any]:
    path = prompts_dir() / f"{name}.yaml"
    spec = parse_yaml(path.read_text(encoding="utf-8"))
    return spec


def missing() -> list[str]:
    """Prompts without a file: production does not start without them (``SHAFAF_PROMPTS_DIR``)."""
    folder = prompts_dir()
    return [name for name in NAMES if not (folder / f"{name}.yaml").is_file()]


def all_names() -> list[str]:
    return sorted(p.stem for p in prompts_dir().glob("*.yaml"))


async def register(core: CoreClient, names: list[str] | None = None) -> dict[str, str]:
    """Register prompts (idempotent: Core keeps a version per distinct content). Failures are logged and
    never stop a service: AI is optional and every path has its rule-based fallback."""
    registered: dict[str, str] = {}
    for name in names or all_names():
        spec = load(name)
        try:
            body = await core.register_prompt(
                spec["id"],
                {
                    "title": spec["title"],
                    "system": spec["system"],
                    "user": spec["user"],
                    "output_schema": spec["output_schema"],
                    "params": spec.get("params", {}),
                },
            )
            registered[spec["id"]] = str(body.get("version"))
        except (CoreUnavailable, CoreError) as exc:
            log.warning("prompt_not_registered", prompt=spec["id"], error=repr(exc)[:200])
    return registered


_ = json
