"""Unit tests for the data layer pieces the pipeline tests only exercise indirectly:
postcode helpers, source readers, the download/extract step, the past-only grouped sum and the contracts."""

from __future__ import annotations

import zipfile

import numpy as np
import pandas as pd
import pytest

from fairvalue.data import sources
from fairvalue.data.contracts import ContractError, check_area_index, check_clean_sales, check_model_features
from fairvalue.data.features import trailing_group_sum
from fairvalue.data.postcodes import district_of, normalise, normalise_one, sector_of


def test_postcode_helpers():
    assert normalise_one(" sw116aa ") == "SW11 6AA"
    assert normalise_one("SW1A 1AA") == "SW1A 1AA"
    assert normalise_one("e1 6an") == "E1 6AN"
    assert normalise_one("") == "" and normalise_one(None) == ""
    assert normalise_one("ZZ") == "ZZ"  # too short to be a postcode: cleaned, never raises
    s = normalise(pd.Series(["cr0 1aa", "CR01AA", "x", None, "SW11  6AA"]))
    assert s.tolist()[:3] == ["CR0 1AA", "CR0 1AA", pd.NA] and pd.isna(s.iloc[3]) and s.iloc[4] == "SW11 6AA"
    pcs = pd.Series(["SW11 6AA", "E1 6AN"])
    assert sector_of(pcs).tolist() == ["SW11 6", "E1 6"]
    assert district_of(pcs).tolist() == ["SW11", "E1"]


def test_trailing_group_sum_matches_brute_force():
    """Window is [t - lag - W, t - lag - 1]: never the query's own month, never later months."""
    rng = np.random.default_rng(0)
    n = 400
    keys = rng.choice(list("abcde"), n)
    months = rng.integers(24000, 24060, n)
    values = rng.normal(size=n)
    values[rng.random(n) < 0.05] = np.nan  # rows without a finite value must not count
    q_keys = np.array([*"abcde", "unseen"] * 20, dtype=object)
    q_months = rng.integers(23990, 24080, len(q_keys))
    window, lag = 12, 1
    got_sum, got_n = trailing_group_sum(keys, months, values, q_keys, q_months, window, lag)
    for i, (k, t) in enumerate(zip(q_keys, q_months, strict=True)):
        sel = (keys == k) & (months >= t - lag - window) & (months <= t - lag - 1) & np.isfinite(values)
        assert got_n[i] == sel.sum(), (k, t)
        assert got_sum[i] == pytest.approx(values[sel].sum(), abs=1e-9), (k, t)


def test_trailing_group_sum_handles_empty_history():
    s, n = trailing_group_sum(np.array([], dtype=object), np.array([], int), np.array([]), np.array(["a"], dtype=object),
                              np.array([24000]), 12, 1)
    assert s.tolist() == [0.0] and n.tolist() == [0]


def test_age_band_to_year():
    f = sources.age_band_to_year
    assert f("England and Wales: 1930-1949") == 1939.5
    assert f("England and Wales: before 1900") == 1890
    assert f("England and Wales: 2007 onwards") == 2007
    assert f(2015) == 2015
    assert np.isnan(f(None)) and np.isnan(f("NO DATA!"))


def test_geo_keeps_live_postcodes_newer_than_the_lookup(cfg, ring):
    """Code-Point lists live postcodes the ONS lookup does not know yet: they keep their coordinates and a local
    authority (from Code-Point), and only their deprivation is missing."""
    geo = ring[1]
    newer = geo[geo["lsoa"].isna()]
    assert len(newer) > 0
    assert (newer["coord_source"] == "codepoint").all() and not newer["terminated"].any()
    assert newer["lad"].notna().all() and newer["lad_name"].notna().all()
    assert newer["imd_score"].isna().all() and geo.loc[geo["lsoa"].notna(), "imd_score"].notna().all()


def test_street_key_is_never_null(model_features):
    """A sale without a street name falls into the district's '|DISTRICT' group (the export step needs a key)."""
    mf, _ = model_features
    assert mf["street"].notna().all()
    blank = mf.loc[mf["street"].str.startswith("|"), "street"]
    assert len(blank) > 0
    assert (blank == "|" + mf.loc[blank.index, "district"]).all()


def test_read_rent_workbooks(cfg):
    prms = sources.read_prms(cfg)
    assert set(prms["bedrooms"]) == {"room", "studio", "one_bed", "two_bed", "three_bed", "four_plus", "all"}
    assert list(prms.columns) == ["lad", "area_name", "bedrooms", "count", "lq", "median", "uq", "mean"]
    assert (prms["lq"] <= prms["median"]).all() and (prms["median"] <= prms["uq"]).all()
    pipr = sources.read_pipr(cfg)
    assert {"lad", "area_name", "month", "Index", "Rental price detached", "Index two bed"} <= set(pipr.columns)
    assert pipr["month"].dtype == "period[M]" and pipr["month"].max() == pd.Period("2026-09", "M")
    base = pipr[(pipr["month"] == pd.Period("2023-01", "M")) & (pipr["lad"] != "K02000001")]
    assert np.allclose(base["Index"], 100.0)  # the published base month


def test_download_extracts_zip_members(tmp_path):
    """The zip step used for the postcode lookup and Code-Point: flat extraction and tree-preserving extraction."""
    archive = tmp_path / "src.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("Data/CSV/ab.csv", "AB1 0AA,10,1,2\n")
        zf.writestr("Doc/readme.txt", "ignore me")
        zf.writestr("lookup.csv", "pcds\nAB1 0AA\n")
    raw = tmp_path / "raw"
    raw.mkdir()
    sources._download_zip_member(archive.as_uri(), raw, sources.Path("codepoint"), r"Data/CSV/[^/]+\.csv$", "codepoint",
                                 keep_tree=True)
    assert (raw / "codepoint/Data/CSV/ab.csv").read_text().startswith("AB1 0AA")
    assert not (raw / "codepoint/Doc").exists() and not list(raw.glob("*.download"))  # temp file is cleaned up
    sources._download_zip_member(archive.as_uri(), raw, sources.Path("lookup"), r"lookup\.csv$", "lookup")
    assert (raw / "lookup/lookup.csv").exists()
    with pytest.raises(RuntimeError, match="no file matching"):
        sources._download_zip_member(archive.as_uri(), raw, sources.Path("x"), r"nothing\.csv$", "x")


def test_fetch_never_leaves_a_partial_file(tmp_path):
    with pytest.raises(RuntimeError, match="Could not download"):
        sources._fetch((tmp_path / "missing.csv").as_uri(), tmp_path / "out" / "f.csv", retries=1)
    assert not (tmp_path / "out" / "f.csv").exists() and not list((tmp_path / "out").glob("*.part"))


def test_contracts_reject_bad_inputs(cleaned, model_features):
    clean = cleaned[0]
    check_clean_sales(clean)
    dup = pd.concat([clean, clean.iloc[:1]], ignore_index=True)
    with pytest.raises(ContractError, match="transaction_id is not unique"):
        check_clean_sales(dup)
    with pytest.raises(ContractError, match="columns differ"):
        check_clean_sales(clean.drop(columns=["lad"]))

    mf, idx = model_features
    check_model_features(mf)
    bad = mf.copy()
    bad.loc[bad.index[bad["split"] == "train"][0], "target"] = np.nan
    bad.attrs["feature_columns"] = mf.attrs["feature_columns"]
    with pytest.raises(ContractError, match="non-finite target"):
        check_model_features(bad)
    with pytest.raises(ContractError, match="required columns missing"):
        check_model_features(mf.drop(columns=["target"]))
    no_attrs = mf.copy()
    no_attrs.attrs = {}
    with pytest.raises(ContractError, match="feature_columns"):
        check_model_features(no_attrs)

    check_area_index(idx)
    with pytest.raises(ContractError, match="duplicate"):
        check_area_index(pd.concat([idx, idx.iloc[:1]], ignore_index=True))
    with pytest.raises(ContractError, match="ALL"):
        check_area_index(idx[idx["lad"] != "ALL"])
