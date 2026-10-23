"""Sales <-> EPC address matching: normalisation, the number-token guard, and
precision/recall on the synthetic golden sample."""

from __future__ import annotations

import pandas as pd
import pytest

from fairvalue.data import sources
from fairvalue.data.epc_match import (
    epc_address,
    match_addresses,
    normalise_address,
    number_tokens,
    run_matching_experiment,
    sales_address,
)


def test_normalisation():
    got = normalise_address(pd.Series(["Apartment 3, 12 High Rd", "flat 2a, Rose Ct", "12 A Mill Ave"]))
    assert got.tolist() == ["FLAT 3 12 HIGH ROAD", "FLAT 2A ROSE COURT", "12A MILL AVENUE"]
    # "St" only expands to STREET at the end (St John's Road keeps its saint).
    assert normalise_address(pd.Series(["5 St Johns Rd", "5 Church St"])).tolist() == [
        "5 ST JOHNS ROAD", "5 CHURCH STREET"]
    assert number_tokens("FLAT 3 12 HIGH STREET") == ("12", "3")


def test_number_guard_blocks_neighbouring_flat():
    sales = pd.DataFrame({
        "address_key": ["k3", "k4"], "postcode": ["ZA1 1AB"] * 2,
        "norm": normalise_address(pd.Series(["FLAT 3 12 HIGH STREET", "FLAT 4 12 HIGH STREET"])),
    })
    # Only flat 4 has a certificate, written differently from the registry.
    epc = pd.DataFrame({"epc_addr_id": [7], "postcode": ["ZA1 1AB"],
                        "norm": normalise_address(pd.Series(["Apartment 4, 12 High St"]))})
    m = match_addresses(sales, epc, method="fuzzy", threshold=80)
    assert m["address_key"].tolist() == ["k4"]
    assert match_addresses(sales, epc, method="strict").empty or \
        set(match_addresses(sales, epc, method="strict")["address_key"]) <= {"k4"}


def test_ties_are_left_unmatched():
    sales = pd.DataFrame({"address_key": ["k"], "postcode": ["ZA1 1AB"], "norm": ["7 OAK ROAD"]})
    epc = pd.DataFrame({"epc_addr_id": [1, 2], "postcode": ["ZA1 1AB"] * 2, "norm": ["7 OAK ROAD X", "7 OAK ROAD Y"]})
    assert match_addresses(sales, epc, method="fuzzy", threshold=80).empty


@pytest.fixture(scope="module")
def golden_setup(cfg, cleaned):
    """Unique sale addresses, unique EPC addresses and the true (sale, EPC) pairs."""
    clean = cleaned[0]
    epc = sources.read_epc(cfg)
    golden = pd.read_csv(cfg.path("raw") / "epc_golden.csv", dtype=str)
    e = epc.assign(norm=epc_address(epc))
    e_addr = e.drop_duplicates(["postcode", "norm"])[["postcode", "norm"]].reset_index(drop=True)
    e_addr["epc_addr_id"] = range(len(e_addr))
    lmk_to_id = e.merge(e_addr, on=["postcode", "norm"])[["lmk_key", "epc_addr_id"]]
    truth = golden.merge(lmk_to_id, on="lmk_key")[["address_key", "epc_addr_id"]].drop_duplicates()
    s_addr = clean.drop_duplicates("address_key").copy()
    s_addr["norm"] = sales_address(s_addr)
    s_addr = s_addr[s_addr["address_key"].isin(truth["address_key"])]
    truth = truth[truth["address_key"].isin(s_addr["address_key"])]  # properties that actually sold
    return s_addr[["address_key", "postcode", "norm"]], e_addr, truth


def _score(pred: pd.DataFrame, truth: pd.DataFrame) -> tuple[float, float]:
    pairs = set(map(tuple, truth[["address_key", "epc_addr_id"]].astype(str).to_numpy()))
    got = [(str(a), str(b)) in pairs for a, b in zip(pred["address_key"], pred["epc_addr_id"], strict=False)]
    precision = sum(got) / max(len(got), 1)
    correct_keys = {a for (a, _), ok in zip(zip(pred["address_key"], pred["epc_addr_id"], strict=False), got, strict=False) if ok}
    recall = len(correct_keys) / truth["address_key"].nunique()
    return precision, recall


def test_fuzzy_beats_strict_on_golden_sample(golden_setup):
    s_addr, e_addr, truth = golden_setup
    p_strict, r_strict = _score(match_addresses(s_addr, e_addr, "strict"), truth)
    p_fuzzy, r_fuzzy = _score(match_addresses(s_addr, e_addr, "fuzzy", 88), truth)
    assert r_fuzzy > r_strict
    assert p_strict >= 0.99
    assert p_fuzzy >= 0.95
    assert r_fuzzy > 0.95


def test_matching_experiment_runs(cleaned):
    sales = cleaned[0].sample(1500, random_state=0)
    res = run_matching_experiment(sales, n=500, seed=1)
    assert res["method"].tolist() == ["strict", "fuzzy"]
    assert (res["golden_pairs"] > 0).all()
    fuzzy = res.set_index("method").loc["fuzzy"]
    assert fuzzy["recall"] >= res.set_index("method").loc["strict", "recall"]
    assert fuzzy["precision"] > 0.9
