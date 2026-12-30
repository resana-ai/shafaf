"""One aggregation run: load, build, gate, publish.

``nightly`` rebuilds the facts from a full export (a withdrawn contribution is simply gone) and
publishes; ``hourly`` applies the changes since the last load and publishes only if some cell moved.
A run whose median moves by more than 20% (in real terms) in more than 5% of the cells is *held*:
nothing is published, the moderators are told, and ``--force`` publishes after a person looked.
"""

import json
from datetime import timedelta
from typing import Any

import structlog

from shafaf_analytics.api import InternalApi
from shafaf_analytics.engine import Reference, State, build, moved_share
from shafaf_analytics.settings import Settings
from shafaf_analytics.store import Store
from shafaf_common.anonymity import Policy
from shafaf_common.ids import new_id

log = structlog.get_logger()
MIN_CELLS_FOR_GATE = 20  # a handful of cells moving is a method, not an incident


def policy_of(settings: Settings) -> Policy:
    return Policy().with_floors(
        min_median=settings.min_median,
        min_quartiles=settings.min_quartiles,
        min_change_to_republish=settings.min_change_to_republish,
    )


def canonical(cells: list[dict[str, Any]]) -> str:
    return json.dumps(
        sorted(cells, key=lambda c: (c["cell_key"], c["series"], c["basis"], c["pay"])),
        sort_keys=True,
        ensure_ascii=False,
    )


async def run(
    settings: Settings,
    store: Store,
    api: InternalApi,
    *,
    mode: str = "nightly",
    force: bool = False,
) -> dict[str, Any]:
    reference = await api.export_reference()
    ref = Reference(
        price_index={r["month"]: float(r["value"]) for r in reference["price_index"]},
        role_slugs={r["id"]: r["slug"] for r in reference["roles"]},
    )
    if mode == "nightly":
        facts, _ = await api.export_accepted(None)
        await store.replace_facts(facts)
    else:
        last = await store.last_load()
        changed, deleted = await api.export_accepted(
            None if last is None else last - timedelta(minutes=5)
        )
        await store.apply_changes(changed, deleted)
    all_facts = await store.facts()
    state = await store.load_state()
    ads = await api.export_advertised()
    result = build(all_facts, ref, state, policy=policy_of(settings), advertised=ads)
    previous = [
        p for key, v in state.cells.items() if key != "__advertised__" for p in v["payloads"]
    ]
    previous_ads = state.cells.get("__advertised__", {}).get("payloads", [])
    advertised_now = [c for c in result.cells if c["series"] == "advertised"]
    reported_now = [c for c in result.cells if c["series"] == "reported"]
    share, compared = moved_share(previous, reported_now, threshold=settings.hold_moved_threshold)
    version = new_id("dv")
    summary = {
        "mode": mode,
        "facts": len(all_facts),
        "cells": len(result.cells),
        "published_cells": result.published,
        "held_cells": result.held,
        "dropped": result.dropped,
        "moved_share": round(share, 3),
        "compared": compared,
    }
    if share > settings.hold_moved_share and compared >= MIN_CELLS_FOR_GATE and not force:
        await api.report_held(version, share, settings.hold_moved_share)
        run_id = await store.record_run(
            mode,
            "held",
            version=version,
            facts=len(all_facts),
            cells=len(result.cells),
            moved_share=share,
            note=f">{settings.hold_moved_share:.0%} of cells moved >{settings.hold_moved_threshold:.0%}",
        )
        log.warning("publication_held", run=run_id, moved_share=share)
        return {**summary, "status": "held", "run_id": run_id}
    unchanged = (
        canonical(reported_now) == canonical(previous)
        and canonical(advertised_now) == canonical(previous_ads)
        and bool(state.cells)
    )
    if unchanged and mode != "nightly":
        run_id = await store.record_run(
            mode, "unchanged", facts=len(all_facts), cells=len(result.cells)
        )
        return {**summary, "status": "unchanged", "run_id": run_id}
    published = await api.put_aggregates(
        version, result.cells, reason=mode, cpi_base_month=ref.base_month
    )
    result.state.cells["__advertised__"] = {
        "members": [],
        "payloads": advertised_now,
        "cpi_base_month": None,
    }
    await store.save_state(result.state, version)
    run_id = await store.record_run(
        mode,
        "published",
        version=version,
        published=result.published,
        held=result.held,
        dropped=result.dropped,
        facts=len(all_facts),
        cells=len(result.cells),
        moved_share=share,
    )
    log.info(
        "aggregates_published", version=version, **{k: v for k, v in summary.items() if k != "mode"}
    )
    return {
        **summary,
        "status": "published",
        "version": version,
        "run_id": run_id,
        "changed_cells": published.get("changed_cells"),
    }


_ = State
