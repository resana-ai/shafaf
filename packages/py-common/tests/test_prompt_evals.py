"""The rules that answer when no model does, on the same examples a model would be judged by (``prompts/evals``)."""

import json
from pathlib import Path
from typing import Any

import pytest

from shafaf_common import adsalary, pii, taxonomy

EVALS = Path(__file__).resolve().parents[3] / "prompts" / "evals"


def rows(name: str) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in (EVALS / f"{name}.jsonl").read_text("utf-8").splitlines()
        if line
    ]


@pytest.mark.parametrize("row", rows("extract-ad-salary"), ids=lambda row: row["text"][:40])
def test_salary_of_an_ad(row: dict[str, Any]) -> None:
    found = adsalary.extract(row["text"])
    said = {key: found.as_dict()[key] for key in row["expected"] or ()} if found else None
    assert said == row["expected"]


@pytest.mark.parametrize("row", rows("normalize-role"), ids=lambda row: row["text"])
def test_role_of_a_title(row: dict[str, Any]) -> None:
    role = taxonomy.best_role(row["text"])
    assert (role.slug if role else "") == row["expected"]


@pytest.mark.parametrize("row", rows("anonymize-rewrite"), ids=lambda row: row["text"][:40])
def test_personal_data_in_a_review(row: dict[str, Any]) -> None:
    assert [span.kind for span in pii.detect(row["text"])] == row["expected"]
