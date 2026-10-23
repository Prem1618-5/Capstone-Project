"""Shared fixtures: one synthetic dataset per test session, written to a temp dir.

The synthetic generator writes every source in its native format, so these
fixtures exercise exactly the same readers and cleaning code as a real run.
"""

from __future__ import annotations

import warnings

import pytest

from fairvalue.config import load_config
from fairvalue.data.cleaning import clean_sales, load_ring_sales
from fairvalue.data.synthetic import generate_synthetic

warnings.filterwarnings("ignore", category=FutureWarning)


@pytest.fixture(scope="session")
def cfg(tmp_path_factory):
    root = tmp_path_factory.mktemp("synthetic")
    overrides = {f"paths.{k}": str(root / k) for k in ["raw", "interim", "processed", "artifacts", "reports"]}
    config = load_config("synthetic", overrides)
    config.summary = generate_synthetic(config)  # type: ignore[attr-defined]
    return config


@pytest.fixture(scope="session")
def ring(cfg):
    """(ring_sales, geo, load provenance) built from the raw synthetic files."""
    return load_ring_sales(cfg, use_cache=False)


@pytest.fixture(scope="session")
def cleaned(cfg, ring):
    """(clean_sales frame, provenance) under the default cleaning rules."""
    sales, geo, prov = ring
    return clean_sales(cfg, sales, geo, prov)


@pytest.fixture(scope="session")
def model_features(cfg, ring, cleaned):
    """(model_features, area_index) without EPC features."""
    from fairvalue.data.features import build_model_features

    return build_model_features(cfg, cleaned[0], ring[1])
