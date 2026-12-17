"""PLAN 1.2 / 1.3: dataset scale, per-scenario denial coverage and ground-truth placement."""

from __future__ import annotations

import re
from collections import Counter

import pytest

from denial_agent.domain.enums import EvalSplit, Scenario
from denial_agent.persistence.models import Base
from denial_agent.synthetic.dataset import Dataset

pytestmark = pytest.mark.unit

MIN_DENIED_PER_SCENARIO = 40  # PLAN.md 1.3
DENIAL_SCENARIOS = [s for s in Scenario if s is not Scenario.APPROVED]


def _labels(ds: Dataset) -> list[dict[str, object]]:
    return ds.rows("eval_truth.claim_labels")


def _denied_claim_ids(ds: Dataset) -> set[object]:
    return {row["claim_id"] for row in ds.rows("core.denial_records")}


def test_dataset_scale_meets_acceptance(large_dataset: Dataset) -> None:
    counts = large_dataset.counts()

    assert counts["core.claims"] >= 10_000
    assert counts["core.payers"] >= 5
    assert counts["auth.tenants"] >= 3


def test_every_claim_has_exactly_one_label(large_dataset: Dataset) -> None:
    claim_ids = [row["id"] for row in large_dataset.rows("core.claims")]
    label_ids = [row["claim_id"] for row in _labels(large_dataset)]

    assert len(label_ids) == len(set(label_ids))
    assert set(label_ids) == set(claim_ids)


def test_every_scenario_is_generated(large_dataset: Dataset) -> None:
    present = {str(row["scenario"]) for row in _labels(large_dataset)}

    assert present == {s.value for s in Scenario}


@pytest.mark.parametrize("scenario", DENIAL_SCENARIOS, ids=lambda s: s.value)
def test_denial_scenario_has_enough_denied_claims(
    large_dataset: Dataset, scenario: Scenario
) -> None:
    denied = _denied_claim_ids(large_dataset)
    count = sum(
        1
        for row in _labels(large_dataset)
        if row["scenario"] == scenario.value and row["claim_id"] in denied
    )

    assert count >= MIN_DENIED_PER_SCENARIO


def test_approved_claims_have_no_denials(large_dataset: Dataset) -> None:
    denied = _denied_claim_ids(large_dataset)
    approved = {
        row["claim_id"]
        for row in _labels(large_dataset)
        if row["scenario"] == Scenario.APPROVED.value
    }

    assert approved
    assert not approved & denied


def test_dev_and_heldout_splits_cover_every_scenario(large_dataset: Dataset) -> None:
    by_split: dict[str, Counter[str]] = {}
    for row in _labels(large_dataset):
        by_split.setdefault(str(row["split"]), Counter())[str(row["scenario"])] += 1

    assert set(by_split) == {s.value for s in EvalSplit}
    for split in (EvalSplit.DEV, EvalSplit.HELDOUT):
        missing = {s.value for s in Scenario} - set(by_split[split.value])
        assert not missing, f"{split.value} split lacks {sorted(missing)}"


def test_ground_truth_columns_exist_only_in_eval_truth_schema() -> None:
    leaky = re.compile(r"scenario|expected_|^split")
    offenders = [
        f"{table.fullname}.{column.name}"
        for table in Base.metadata.sorted_tables
        if table.schema != "eval_truth"
        for column in table.columns
        if leaky.search(column.name)
    ]

    assert offenders == []
