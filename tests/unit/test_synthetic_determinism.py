"""PLAN 1.2: re-running the generator with the same seed yields an identical dataset checksum."""

from __future__ import annotations

from pathlib import Path

import pytest

from denial_agent.synthetic.dataset import Dataset
from denial_agent.synthetic.generator import generate_dataset

pytestmark = pytest.mark.unit


def test_same_seed_produces_identical_checksum() -> None:
    first = generate_dataset(seed=7, size="medium")
    second = generate_dataset(seed=7, size="medium")

    assert first.counts() == second.counts()
    assert first.content_sha256() == second.content_sha256()


def test_acceptance_dataset_is_reproducible(large_dataset: Dataset) -> None:
    again = generate_dataset(large_dataset.seed, large_dataset.size_name)

    assert again.content_sha256() == large_dataset.content_sha256()


def test_different_seed_produces_different_data() -> None:
    a = generate_dataset(seed=1, size="small")
    b = generate_dataset(seed=2, size="small")

    assert a.content_sha256() != b.content_sha256()


def test_unknown_size_is_rejected() -> None:
    with pytest.raises(ValueError, match="size must be one of"):
        generate_dataset(seed=1, size="huge")


def test_write_read_round_trip_preserves_checksum(tmp_path: Path) -> None:
    original = generate_dataset(seed=3, size="small")

    original.write(tmp_path)
    reloaded = Dataset.read(tmp_path)

    assert reloaded.counts() == original.counts()
    assert reloaded.content_sha256() == original.content_sha256()


def test_read_can_exclude_ground_truth(tmp_path: Path) -> None:
    generate_dataset(seed=3, size="small").write(tmp_path)

    operational_only = Dataset.read(tmp_path, include_truth=False)

    assert operational_only.tables
    assert not [t for t in operational_only.tables if t.startswith("eval_truth.")]
