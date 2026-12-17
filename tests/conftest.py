"""Shared fixtures. Unit tests need no Docker, database, network or LLM provider."""

from __future__ import annotations

import pytest

from denial_agent.synthetic.dataset import Dataset
from denial_agent.synthetic.generator import generate_dataset

# PLAN.md §2 Phase 1 acceptance criteria 1.2 / 1.3 are stated for this seed and size.
ACCEPTANCE_SEED = 42
ACCEPTANCE_SIZE = "large"


@pytest.fixture(scope="session")
def large_dataset() -> Dataset:
    """The 10k-claim acceptance dataset, generated in memory once per session (~4 s)."""
    return generate_dataset(ACCEPTANCE_SEED, ACCEPTANCE_SIZE)
