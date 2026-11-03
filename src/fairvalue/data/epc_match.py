"""Sales <-> EPC certificate address matching (optional floor-area features).

Sales and certificates share no identifier, only a postcode and free-text addresses:

    sale  SAON "FLAT 3", PAON "12", street "HIGH STREET"   ->  "FLAT 3 12 HIGH STREET"
    EPC   "Apartment 3, 12 High St"                         ->  "FLAT 3 12 HIGH STREET"

``normalise_address``   upper-case, strip punctuation, expand abbreviations (APARTMENT->FLAT, RD->ROAD, ...)
``match_addresses``     within a postcode: exact match first, then (fuzzy only) the best token-set match above a
                        threshold. A fuzzy match is allowed only if the **numbers** in both addresses are
                        identical, because "Flat 3, 12 High St" and "Flat 4, 12 High St" are 95% similar as
                        strings but are different homes. Ties are left unmatched.
``attach_epc``          adds the EPC features to the cleaned sales and reports the match rate.
``run_matching_experiment``  precision/recall of strict vs fuzzy on a SIMULATED golden sample built from real
                        sale addresses (used when no EPC files are available).
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
from rapidfuzz import fuzz

# Whole-token replacements. "ST" is handled separately: it is STREET only at the end of an address.
ABBREVIATIONS = {
    "APARTMENT": "FLAT", "APT": "FLAT", "RD": "ROAD", "AVE": "AVENUE", "AV": "AVENUE", "CT": "COURT",
    "LN": "LANE", "DR": "DRIVE", "CL": "CLOSE", "GDNS": "GARDENS", "GDN": "GARDEN", "PL": "PLACE",
    "SQ": "SQUARE", "TER": "TERRACE", "TERR": "TERRACE", "CRES": "CRESCENT", "GRN": "GREEN", "PK": "PARK",
    "HSE": "HOUSE", "GR": "GROVE", "WLK": "WALK", "MNR": "MANOR", "CTTGS": "COTTAGES", "BLDGS": "BUILDINGS",
}
_PUNCT = re.compile(r"[,.;:/\\()\"#]")
_NUMBER_LETTER = re.compile(r"\b(\d+) ([A-Z])\b(?= [A-Z]{2,})")  # "12 A MILL ROAD" -> "12A MILL ROAD"


def _normalise_one(text: str) -> str:
    s = _PUNCT.sub(" ", str(text).upper().replace("'", "").replace("&", " AND "))
    tokens = s.split()
    out = []
    for i, tok in enumerate(tokens):
        if tok == "ST" and i == len(tokens) - 1:
            out.append("STREET")
        else:
            out.append(ABBREVIATIONS.get(tok, tok))
    return _NUMBER_LETTER.sub(r"\1\2", " ".join(out))


def normalise_address(addresses: pd.Series) -> pd.Series:
    """Canonical form of free-text addresses (see module doc)."""
    return pd.Series([_normalise_one(a) if isinstance(a, str) else "" for a in addresses.tolist()],
                     index=addresses.index, dtype="object")


def number_tokens(norm: str) -> tuple[str, ...]:
    """The tokens of a normalised address that contain a digit, sorted: the 'who is this flat' fingerprint."""
    return tuple(sorted(t for t in norm.split() if any(ch.isdigit() for ch in t)))


def sales_address(df: pd.DataFrame) -> pd.Series:
    """Normalised address of sales rows (``saon``, ``paon``, ``street``), in the order EPC writes them."""
    parts = [df[c].fillna("").astype(str) for c in ("saon", "paon", "street")]
    return normalise_address(parts[0] + " " + parts[1] + " " + parts[2])


def epc_address(epc: pd.DataFrame) -> pd.Series:
    return normalise_address(epc["address"])


_EMPTY = ["address_key", "epc_addr_id", "score"]


def match_addresses(sales: pd.DataFrame, epc: pd.DataFrame, method: str = "fuzzy", threshold: float = 88) -> pd.DataFrame:
    """Match unique sale addresses to unique EPC addresses.

    sales: ``address_key, postcode, norm``;  epc: ``epc_addr_id, postcode, norm`` (one row per distinct
    address). Returns ``address_key, epc_addr_id, score`` with at most one EPC address per sale address and
    each EPC address used once.
    """
    if method not in ("strict", "fuzzy"):
        raise ValueError(f"method must be 'strict' or 'fuzzy', got {method!r}")
    exact = sales.merge(epc, on=["postcode", "norm"], how="inner")[["address_key", "epc_addr_id"]]
    exact = exact.drop_duplicates("address_key").drop_duplicates("epc_addr_id")
    exact["score"] = 100.0
    if method == "strict":
        return exact.reset_index(drop=True)[_EMPTY]

    left = sales[~sales["address_key"].isin(exact["address_key"])]
    pool = epc[~epc["epc_addr_id"].isin(exact["epc_addr_id"])]
    by_postcode = {pc: g for pc, g in pool.groupby("postcode")}
    found = []
    for pc, grp in left.groupby("postcode"):
        cand = by_postcode.get(pc)
        if cand is None:
            continue
        c_norm, c_id = cand["norm"].tolist(), cand["epc_addr_id"].tolist()
        c_nums = [number_tokens(n) for n in c_norm]
        for key, norm in zip(grp["address_key"], grp["norm"], strict=False):
            nums = number_tokens(norm)
            scores = [(fuzz.token_set_ratio(norm, n) if cn == nums else -1.0) for n, cn in zip(c_norm, c_nums, strict=False)]
            best = max(scores) if scores else -1.0
            if best < threshold or scores.count(best) > 1:  # below threshold, or a tie: do not guess
                continue
            found.append((key, c_id[scores.index(best)], best))
    fuzzy = pd.DataFrame(found, columns=_EMPTY)
    # An EPC address can be the best match of several sale addresses (e.g. two near-identical flats): keep none of them.
    fuzzy = fuzzy[~fuzzy.duplicated("epc_addr_id", keep=False)]
    return pd.concat([exact, fuzzy], ignore_index=True)[_EMPTY]


def attach_epc(clean: pd.DataFrame, epc: pd.DataFrame, method: str = "fuzzy",
               threshold: float = 88) -> tuple[pd.DataFrame, dict]:
    """Add `EPC_FEATURES` to every sale (NaN and ``epc_matched = 0`` where no certificate matched).

    Uses each address's most recent certificate. Returns ``(clean + EPC columns, report)``; the report holds the
    share of sales matched overall and by property type.
    """
    e = epc.assign(norm=epc_address(epc))
    if "lodged" in e:
        e = e.sort_values("lodged", na_position="first")
    e = e.drop_duplicates(["postcode", "norm"], keep="last").reset_index(drop=True)
    e["epc_addr_id"] = np.arange(len(e))

    s = clean.drop_duplicates("address_key")[["address_key", "postcode", "saon", "paon", "street"]].copy()
    s = s[s["postcode"].isin(set(e["postcode"]))]
    s["norm"] = sales_address(s)
    m = match_addresses(s[["address_key", "postcode", "norm"]], e[["epc_addr_id", "postcode", "norm"]], method, threshold)

    feats = m.merge(e[["epc_addr_id", "floor_area", "energy_rating_num", "habitable_rooms", "age_band_year"]],
                    on="epc_addr_id")
    feats = feats.drop(columns=["epc_addr_id", "score"])
    out = clean.merge(feats, on="address_key", how="left")
    out["epc_matched"] = out["address_key"].isin(feats["address_key"]).astype("int8")
    matched = out["epc_matched"].to_numpy(bool)
    report = {
        "method": method, "threshold": threshold,
        "overall": float(matched.mean()) if len(out) else 0.0,
        "by_type": {str(k): float(v) for k, v in out.groupby("property_type")["epc_matched"].mean().items()},
        "n_sale_addresses": int(s["address_key"].nunique()), "n_epc_addresses": int(len(e)),
        "n_matched_addresses": int(len(feats)),
    }
    return out, report


# ---------------------------------------------------------------------------
# Simulated assessor styles (also used to write the synthetic EPC files)
# ---------------------------------------------------------------------------
_LONG_TO_SHORT = {"ROAD": "Rd", "STREET": "St", "AVENUE": "Ave", "COURT": "Ct", "LANE": "Ln", "DRIVE": "Dr",
                  "CLOSE": "Cl", "GARDENS": "Gdns", "PLACE": "Pl", "SQUARE": "Sq", "TERRACE": "Ter",
                  "CRESCENT": "Cres"}


def _typo(text: str, rng: np.random.Generator) -> str:
    """Drop one letter from a long word (a typical data-entry slip)."""
    words = text.split(" ")
    long_idx = [i for i, w in enumerate(words) if len(w) >= 6 and w.isalpha()]
    if not long_idx:
        return text
    i = long_idx[int(rng.integers(len(long_idx)))]
    j = int(rng.integers(1, len(words[i]) - 1))
    words[i] = words[i][:j] + words[i][j + 1:]
    return " ".join(words)


def simulate_epc_address(saon, paon, street, rng: np.random.Generator, town: str = "London") -> str:
    """Write a sale address the way an EPC assessor might.

    About 45% are written exactly like the register, 30% differ only by case, abbreviations or "Apartment"
    for "Flat" (exact match after normalisation), 20% add a town or drop punctuation, and 5% carry a
    typo or a split house-number letter (only a fuzzy match finds those).
    """
    saon, paon, street = ("" if x is None or (isinstance(x, float) and np.isnan(x)) else str(x) for x in (saon, paon, street))
    base = ", ".join(p for p in (saon, paon + (" " + street if street else "")) if p.strip())
    r = rng.random()
    if r < 0.45:
        return base
    if r < 0.75:
        text = base.title()
        for long, short in _LONG_TO_SHORT.items():
            if rng.random() < 0.7:
                text = re.sub(rf"\b{long.title()}\b", short, text)
        return re.sub(r"\bFlat\b", "Apartment", text) if rng.random() < 0.5 else text
    if r < 0.95:
        return base.title() + (f", {town}" if rng.random() < 0.6 else "")
    if rng.random() < 0.5:
        return _typo(base.title(), rng)
    return re.sub(r"\b(\d+)([A-Za-z])\b", r"\1 \2", base.title())


def run_matching_experiment(sales: pd.DataFrame, n: int = 20_000, seed: int = 0, threshold: float = 88) -> pd.DataFrame:
    """Strict vs fuzzy matching on a simulated golden sample.

    Draws up to `n` distinct sale addresses, writes an EPC-style version of each (`simulate_epc_address`) and,
    for every flat, a decoy EPC record for the neighbouring flat that did not sell. Because the true pairs are
    known, precision and recall can be measured. Returns one row per method with overall and flat-only scores.
    """
    rng = np.random.default_rng(seed)
    addr = sales.drop_duplicates("address_key")
    addr = addr.sample(min(n, len(addr)), random_state=seed)[["address_key", "postcode", "saon", "paon", "street", "property_type"]]
    s = addr.assign(norm=sales_address(addr)).reset_index(drop=True)

    epc_rows, decoys, truth = [], [], {}
    for i, r in enumerate(s.itertuples()):
        epc_rows.append((i, r.postcode, _normalise_one(simulate_epc_address(r.saon, r.paon, r.street, rng))))
        truth[r.address_key] = i
        m = re.search(r"\bFLAT (\d+)\b", str(r.saon).upper()) if isinstance(r.saon, str) else None
        if m:  # the next flat along: similar as a string, different home, never in the sample
            decoy = re.sub(r"\bFLAT \d+\b", f"FLAT {int(m.group(1)) + 1}", str(r.saon).upper())
            decoys.append((len(s) + i, r.postcode, _normalise_one(f"{decoy}, {r.paon} {r.street}")))
    e = pd.DataFrame(epc_rows, columns=["epc_addr_id", "postcode", "norm"]).drop_duplicates(["postcode", "norm"])
    # A decoy that reads exactly like a genuine golden address would just be that address: skip it.
    genuine = set(zip(e["postcode"], e["norm"], strict=True))
    decoys = [d for d in decoys if (d[1], d[2]) not in genuine]
    e = pd.concat([e, pd.DataFrame(decoys, columns=e.columns).drop_duplicates(["postcode", "norm"])], ignore_index=True)
    is_flat = s.set_index("address_key")["property_type"].astype(str).eq("F")

    rows = []
    for method in ("strict", "fuzzy"):
        m = match_addresses(s[["address_key", "postcode", "norm"]], e, method, threshold)
        ok = np.array([truth[k] == t for k, t in zip(m["address_key"], m["epc_addr_id"], strict=False)], bool)
        flat = m["address_key"].map(is_flat).fillna(False).to_numpy(bool)
        n_flats = int(is_flat.sum())
        rows.append({
            "method": method, "golden_pairs": len(s),
            "precision": float(ok.mean()) if len(ok) else float("nan"),
            "recall": float(ok.sum() / len(s)),
            "flat_precision": float(ok[flat].mean()) if flat.any() else float("nan"),
            "flat_recall": float(ok[flat].sum() / n_flats) if n_flats else float("nan"),
        })
    return pd.DataFrame(rows)
