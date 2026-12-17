"""Generated rows satisfy the ORM's primary-key and foreign-key constraints without a database.

Composite (tenant_id, x) foreign keys mean these checks also prove that no row points at
another tenant's record.
"""

from __future__ import annotations

from collections import Counter

import pytest
from sqlalchemy import ForeignKeyConstraint, Table

from denial_agent.persistence.models import Base
from denial_agent.synthetic.dataset import Dataset

pytestmark = pytest.mark.unit

POPULATED_EXPECTATION = {"core.claims", "core.denial_records", "eval_truth.claim_labels"}


def _key(row: dict[str, object], columns: list[str]) -> tuple[object, ...]:
    return tuple(row.get(c) for c in columns)


def _fk_cases() -> list[tuple[Table, ForeignKeyConstraint]]:
    return [
        (table, fk)
        for table in Base.metadata.sorted_tables
        for fk in sorted(table.foreign_key_constraints, key=lambda f: list(f.column_keys))
    ]


def test_dataset_populates_known_tables_only(large_dataset: Dataset) -> None:
    assert set(large_dataset.tables) <= set(Base.metadata.tables)
    assert set(large_dataset.tables) >= POPULATED_EXPECTATION


@pytest.mark.parametrize("table", Base.metadata.sorted_tables, ids=lambda t: t.fullname)
def test_primary_keys_are_unique_and_present(large_dataset: Dataset, table: Table) -> None:
    rows = large_dataset.rows(table.fullname)
    # Identity / autoincrement keys (e.g. BIGINT event ids) are assigned by PostgreSQL on load.
    db_assigned = table.autoincrement_column
    pk = [c.name for c in table.primary_key.columns if c is not db_assigned]
    if not pk:
        assert all(db_assigned is not None and db_assigned.name not in row for row in rows)
        return
    keys = [_key(row, pk) for row in rows]

    assert all(None not in key for key in keys)
    duplicates = [key for key, n in Counter(keys).items() if n > 1]
    assert duplicates == []


@pytest.mark.parametrize(
    ("table", "fk"),
    _fk_cases(),
    ids=lambda v: v.fullname if isinstance(v, Table) else ",".join(v.column_keys),
)
def test_foreign_keys_resolve(
    large_dataset: Dataset, table: Table, fk: ForeignKeyConstraint
) -> None:
    child_cols = [element.parent.name for element in fk.elements]
    parent_cols = [element.column.name for element in fk.elements]
    parent_keys = {_key(row, parent_cols) for row in large_dataset.rows(fk.referred_table.fullname)}

    # MATCH SIMPLE semantics: a key with any NULL component is not checked.
    dangling = {
        key
        for row in large_dataset.rows(table.fullname)
        if None not in (key := _key(row, child_cols)) and key not in parent_keys
    }

    assert not dangling, f"{len(dangling)} dangling, e.g. {next(iter(dangling))}"


def test_labels_reference_existing_claims(large_dataset: Dataset) -> None:
    # eval_truth.claim_labels has no FK into core (schemas are isolated), so check it here.
    claims = {(row["id"], row["claim_number"]) for row in large_dataset.rows("core.claims")}
    labels = {
        (row["claim_id"], row["claim_number"])
        for row in large_dataset.rows("eval_truth.claim_labels")
    }

    assert labels <= claims


def test_denial_tenant_matches_claim_tenant(large_dataset: Dataset) -> None:
    claim_tenant = {row["id"]: row["tenant_id"] for row in large_dataset.rows("core.claims")}

    mismatched = [
        row["id"]
        for row in large_dataset.rows("core.denial_records")
        if claim_tenant[row["claim_id"]] != row["tenant_id"]
    ]

    assert mismatched == []
