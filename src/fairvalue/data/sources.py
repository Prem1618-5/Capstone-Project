"""Official data sources: download them, and read each native file format into a tidy frame.

Every reader takes the config and looks for its file under ``paths.raw`` (names are in
``sources.files``), so the same code reads the real downloads and the synthetic files written by
``fairvalue.data.synthetic``.

    download_all(cfg)        fetch every source into paths.raw (resumable; skips files already there)
    iter_ppd_chunks(path)    HM Land Registry Price Paid Data, one CSV file, in chunks
    read_lookup(cfg)         ONS postcode -> LSOA -> local authority lookup (England)
    read_codepoint(cfg)      OS Code-Point Open postcode coordinates
    read_imd(cfg)            English Indices of Deprivation 2025, one row per LSOA
    read_prms(cfg)           ONS Private Rental Market Statistics (rent quartiles by LA x bedrooms)
    read_pipr(cfg)           ONS Price Index of Private Rents (index and mean rent by LA)
    read_epc(cfg)            optional EPC bulk certificates (None when no files are present)
"""

from __future__ import annotations

import logging
import re
import shutil
import time
import urllib.request
import zipfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from fairvalue.config import Config
from fairvalue.data.postcodes import normalise

log = logging.getLogger(__name__)

# Price Paid Data has no header row. Positions are fixed by HM Land Registry.
PPD_COLUMNS = ["transaction_id", "price", "date", "postcode", "property_type", "new_build", "tenure", "paon",
               "saon", "street", "locality", "town", "district", "county", "ppd_category", "record_status"]
PPD_USECOLS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 14, 15]
PPD_KEPT = [PPD_COLUMNS[i] for i in PPD_USECOLS]

# IoD 2025 File 7 headers -> our names (matched by prefix so a renamed vintage suffix does not break us).
IMD_SOURCE_COLUMNS = {
    "imd_score": "Index of Multiple Deprivation (IMD) Score",
    "imd_decile": "Index of Multiple Deprivation (IMD) Decile",
    "imd_income": "Income Score",
    "imd_employment": "Employment Score",
    "imd_education": "Education, Skills and Training Score",
    "imd_health": "Health Deprivation and Disability Score",
    "imd_crime": "Crime Score",
    "imd_barriers": "Barriers to Housing and Services Score",
    "imd_living_env": "Living Environment Score",
}

# PRMS area tables: sheet suffix -> bedroom category used by invest.rent.
PRMS_SHEETS = {"2.1": "room", "2.2": "studio", "2.3": "one_bed", "2.4": "two_bed", "2.5": "three_bed",
               "2.6": "four_plus", "2.7": "all"}

ENERGY_RATING = {r: 7 - i for i, r in enumerate("ABCDEFG")}  # A (best) = 7 ... G (worst) = 1


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------
def _fetch(url: str, dest: Path, retries: int = 3) -> None:
    """Stream `url` to `dest` through a temporary file, so an interrupted download is never mistaken for a
    complete one."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "fairvalue/1.0 (open-data research)"})
            with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as fh:
                expected = resp.headers.get("Content-Length")
                shutil.copyfileobj(resp, fh, 1 << 20)
            if expected and tmp.stat().st_size != int(expected):
                raise OSError(f"truncated download: got {tmp.stat().st_size} of {expected} bytes")
            tmp.replace(dest)
            return
        except Exception as err:  # network errors, truncated files, HTTP errors
            tmp.unlink(missing_ok=True)
            if attempt == retries:
                raise RuntimeError(f"Could not download {url}: {err}") from err
            wait = 2 ** attempt
            log.warning("Download failed (%s); retry %d/%d in %ds", err, attempt, retries - 1, wait)
            time.sleep(wait)


def _have(path: Path, force: bool) -> bool:
    return path.exists() and path.stat().st_size > 0 and not force


def _download_zip_member(url: str, raw: Path, target_dir: Path, pattern: str, label: str,
                         keep_tree: bool = False) -> None:
    """Download a zip and extract the members whose path matches `pattern` into `raw / target_dir`
    (flat, or with the archive's own folders when `keep_tree`)."""
    zpath = raw / f"{label}.zip.download"
    log.info("Downloading %s", label)
    _fetch(url, zpath)
    try:
        with zipfile.ZipFile(zpath) as zf:
            members = [m for m in zf.namelist() if re.search(pattern, m) and not m.endswith("/")]
            if not members:
                raise RuntimeError(f"{label}: no file matching {pattern!r} inside the archive")
            for m in members:
                out = raw / target_dir / (m if keep_tree else Path(m).name)
                out.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(m) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
    finally:
        zpath.unlink(missing_ok=True)


def download_all(cfg: Config) -> None:
    """Fetch every official source into ``paths.raw``. Files already on disk are kept, so an
    interrupted download resumes where it stopped. ``--set sources.force=true`` re-downloads all."""
    s, raw = cfg["sources"], cfg.path("raw")
    force = bool(s.get("force", False))
    raw.mkdir(parents=True, exist_ok=True)
    files = s["files"]

    # Price Paid Data: one file per year (the largest download, ~6 GB for 1995-2026).
    def ppd(year: int) -> str:
        dest = raw / Path(files["ppd_glob"]).parent / f"pp-{year}.csv"
        if _have(dest, force):
            return f"pp-{year}.csv (kept)"
        _fetch(s["ppd_url"].format(year=year), dest)
        return f"pp-{year}.csv"

    with ThreadPoolExecutor(max_workers=4) as pool:
        for name in pool.map(ppd, s["ppd_years"]):
            log.info("PPD %s", name)

    lookup = cfg.raw_file("lookup_csv")
    if not _have(lookup, force):
        _download_zip_member(s["lookup_url"], raw, lookup.parent.relative_to(raw), re.escape(lookup.name) + "$",
                             "lookup")
    codepoint_dir = cfg.raw_file("codepoint_dir")
    if not (codepoint_dir.exists() and any(codepoint_dir.glob("*.csv"))) or force:
        _download_zip_member(s["codepoint_url"], raw, Path("codepoint"), r"Data/CSV/[^/]+\.csv$", "codepoint",
                             keep_tree=True)
    for key, url_key in [("imd_csv", "imd_url"), ("prms", "prms_url"), ("pipr", "pipr_url"),
                         ("land_value", "land_value_url")]:
        dest = cfg.raw_file(key)
        if _have(dest, force):
            continue
        log.info("Downloading %s", dest.name)
        try:
            _fetch(s[url_key], dest)
        except RuntimeError:
            if key == "land_value":  # context note only: the pipeline works without it
                log.warning("Land value file could not be downloaded; the scorecard note will be generic")
                continue
            raise
    log.info("EPC bulk certificates are not downloaded: they need a free personal sign-in "
             "(https://epc.opendatacommunities.org). Put the CSVs in %s to enable them.",
             raw / Path(files["epc_glob"]).parent)
    log.info("Download complete: %s", raw)


# ---------------------------------------------------------------------------
# Readers
# ---------------------------------------------------------------------------
def ppd_files(cfg: Config) -> list[Path]:
    return sorted(cfg.path("raw").glob(cfg["sources"]["files"]["ppd_glob"]))


def iter_ppd_chunks(path: Path, chunksize: int = 1_000_000) -> Iterator[pd.DataFrame]:
    """Yield a PPD file in chunks with the columns in `PPD_KEPT` (all text; parsing happens later)."""
    reader = pd.read_csv(path, header=None, usecols=PPD_USECOLS, dtype=str, keep_default_na=False,
                         na_values=[""], chunksize=chunksize, encoding="utf-8", encoding_errors="replace")
    for chunk in reader:
        chunk.columns = [PPD_COLUMNS[i] for i in PPD_USECOLS]
        yield chunk


def read_lookup(cfg: Config) -> pd.DataFrame:
    """ONS postcode lookup for England: postcode, terminated, lsoa, lad, lad_name.

    The lookup lists terminated postcodes too (``doterm`` is set), which older sales still use.
    """
    raw = pd.read_csv(cfg.raw_file("lookup_csv"), usecols=["pcds", "doterm", "lsoa21cd", "ladcd", "ladnm"],
                      dtype=str, keep_default_na=False, na_values=[""])
    raw = raw[raw["ladcd"].str.startswith("E", na=False)]
    return pd.DataFrame({
        "postcode": normalise(raw["pcds"]).to_numpy(),
        "terminated": raw["doterm"].notna().to_numpy(),
        "lsoa": raw["lsoa21cd"].to_numpy(),
        "lad": raw["ladcd"].to_numpy(),
        "lad_name": raw["ladnm"].to_numpy(),
    }).dropna(subset=["postcode"]).drop_duplicates("postcode").reset_index(drop=True)


def read_codepoint(cfg: Config) -> pd.DataFrame:
    """OS Code-Point Open: postcode, easting, northing, country, lad for live postcodes (files have no header).

    ``lad`` is Code-Point's admin district code, which for England is the local authority district code.
    """
    parts = []
    for path in sorted(cfg.raw_file("codepoint_dir").glob("*.csv")):
        d = pd.read_csv(path, header=None, usecols=[0, 2, 3, 4, 8],
                        names=["postcode", "easting", "northing", "country", "lad"],
                        dtype={"postcode": str, "easting": "float64", "northing": "float64", "country": str, "lad": str})
        parts.append(d)
    if not parts:
        raise FileNotFoundError(f"No Code-Point CSV files in {cfg.raw_file('codepoint_dir')}; run `fairvalue download`.")
    cp = pd.concat(parts, ignore_index=True)
    cp["postcode"] = normalise(cp["postcode"]).to_numpy()
    cp = cp[cp["postcode"].notna() & (cp["easting"] > 0) & (cp["northing"] > 0)]  # 0 = no coordinates
    return cp.drop_duplicates("postcode").reset_index(drop=True)


def _find_column(columns: list[str], prefix: str) -> str:
    for c in columns:
        if c.startswith(prefix):
            return c
    raise KeyError(f"No column starting with {prefix!r}; found {columns[:6]}...")


def read_imd(cfg: Config) -> pd.DataFrame:
    """IoD 2025 File 7: one row per 2021 LSOA with the scores we use as neighbourhood features."""
    path = cfg.raw_file("imd_csv")
    columns = list(pd.read_csv(path, nrows=0).columns)
    lsoa = _find_column(columns, "LSOA code")
    chosen = {name: _find_column(columns, prefix) for name, prefix in IMD_SOURCE_COLUMNS.items()}
    raw = pd.read_csv(path, usecols=[lsoa, *chosen.values()])
    out = pd.DataFrame({"lsoa": raw[lsoa].astype(str)})
    for name, col in chosen.items():
        out[name] = pd.to_numeric(raw[col], errors="coerce")
    return out.drop_duplicates("lsoa").reset_index(drop=True)


def _clean_header(value) -> str:
    """'Area Code1' -> 'area code' (ONS appends footnote numbers to header cells)."""
    return re.sub(r"\d+$", "", str(value).strip().lower()).strip()


def _find_header_row(raw: pd.DataFrame, marker: str, limit: int = 30) -> int:
    for i in range(min(limit, len(raw))):
        if any(_clean_header(v) == marker for v in raw.iloc[i].tolist()):
            return i
    raise ValueError(f"Could not find a header row containing {marker!r}")


def read_prms(cfg: Config) -> pd.DataFrame:
    """ONS Private Rental Market Statistics, area tables 2.1-2.7 stacked.

    Columns: lad, area_name, bedrooms (room/studio/one_bed/two_bed/three_bed/four_plus/all),
    count, mean, lq, median, uq. Suppressed cells ([x], -) become NaN.
    """
    path = cfg.raw_file("prms")
    xls = pd.ExcelFile(path)
    frames = []
    for sheet in xls.sheet_names:
        m = re.fullmatch(r"table\s*(2\.\d)", sheet.strip(), flags=re.I)
        if not m or m.group(1) not in PRMS_SHEETS:
            continue
        raw = pd.read_excel(xls, sheet_name=sheet, header=None)
        h = _find_header_row(raw, "area code")
        names = [_clean_header(v) for v in raw.iloc[h].tolist()]
        body = raw.iloc[h + 1:].copy()
        body.columns = names
        code, area = "area code", "area"
        d = pd.DataFrame({
            "lad": body[code].astype(str).str.strip(),
            "area_name": body[area].astype(str).str.strip(),
            "bedrooms": PRMS_SHEETS[m.group(1)],
            "count": pd.to_numeric(body["count of rents"], errors="coerce"),
            "mean": pd.to_numeric(body["mean"], errors="coerce"),
            "lq": pd.to_numeric(body["lower quartile"], errors="coerce"),
            "median": pd.to_numeric(body["median"], errors="coerce"),
            "uq": pd.to_numeric(body["upper quartile"], errors="coerce"),
        })
        frames.append(d[d["lad"].str.match(r"^[A-Z]\d{8}$")])
    if not frames:
        raise ValueError(f"No PRMS area tables (Table2.1-2.7) found in {path}")
    out = pd.concat(frames, ignore_index=True)
    order = {b: i for i, b in enumerate(PRMS_SHEETS.values())}
    out = out.sort_values(["bedrooms"], key=lambda s: s.map(order), kind="stable")
    return out[["lad", "area_name", "bedrooms", "count", "lq", "median", "uq", "mean"]].reset_index(drop=True)


def read_pipr(cfg: Config) -> pd.DataFrame:
    """ONS Price Index of Private Rents: one row per (local authority, month).

    Columns: lad, area_name, month (Period[M]), then every numeric series from the workbook under
    its published name ('Index', 'Index two bed', 'Rental price detached', ...).
    """
    path = cfg.raw_file("pipr")
    xls = pd.ExcelFile(path)
    sheet = next((s for s in xls.sheet_names if re.fullmatch(r"table\s*1", s.strip(), flags=re.I)), None)
    if sheet is None:
        raise ValueError(f"No 'Table 1' sheet in {path}; found {xls.sheet_names}")
    raw = pd.read_excel(xls, sheet_name=sheet, header=None)
    h = _find_header_row(raw, "area code")
    body = raw.iloc[h + 1:].copy()
    body.columns = [str(v).strip() for v in raw.iloc[h].tolist()]
    body = body.rename(columns={"Time period": "time", "Area code": "lad", "Area name": "area_name"})
    out = pd.DataFrame({
        "lad": body["lad"].astype(str).str.strip().to_numpy(),
        "area_name": body["area_name"].astype(str).str.strip().to_numpy(),
        "month": pd.PeriodIndex(pd.to_datetime(body["time"], errors="coerce"), freq="M"),
    })
    skip = {"time", "lad", "area_name", "Region or country name"}
    for c in body.columns:
        if c in skip or c.startswith(("Monthly change", "Annual change")):
            continue
        out[c] = pd.to_numeric(body[c], errors="coerce").to_numpy()  # '[x]' / '[z]' markers -> NaN
    return out[out["month"].notna()].reset_index(drop=True)


def age_band_to_year(text) -> float:
    """'England and Wales: 1930-1949' -> 1940; 'before 1900' -> 1890; '2007 onwards' -> 2007; 2015 -> 2015."""
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return np.nan
    years = [int(y) for y in re.findall(r"(?<!\d)(1[5-9]\d\d|20\d\d)(?!\d)", str(text))]
    if not years:
        return np.nan
    if len(years) >= 2:
        return float(np.mean(years[:2]))
    if "before" in str(text).lower():
        return float(years[0] - 10)
    return float(years[0])


def read_epc(cfg: Config) -> pd.DataFrame | None:
    """EPC bulk certificates (optional): one row per certificate, or None when no files exist.

    Columns: lmk_key, postcode, address, lodged (datetime), floor_area, energy_rating_num (A=7..G=1),
    habitable_rooms, age_band_year.
    """
    paths = sorted(cfg.path("raw").glob(cfg["sources"]["files"]["epc_glob"]))
    if not paths:
        return None
    parts = []
    for path in paths:
        head = pd.read_csv(path, nrows=0)
        by_upper = {c.upper(): c for c in head.columns}
        want = ["LMK_KEY", "POSTCODE", "ADDRESS", "ADDRESS1", "ADDRESS2", "ADDRESS3", "TOTAL_FLOOR_AREA",
                "CURRENT_ENERGY_RATING", "NUMBER_HABITABLE_ROOMS", "CONSTRUCTION_AGE_BAND", "LODGEMENT_DATE"]
        cols = [by_upper[c] for c in want if c in by_upper]
        d = pd.read_csv(path, usecols=cols, dtype=str)
        d.columns = [c.upper() for c in d.columns]
        if "ADDRESS" not in d.columns:
            d["ADDRESS"] = d[[c for c in ("ADDRESS1", "ADDRESS2", "ADDRESS3") if c in d.columns]].fillna("").agg(" ".join, axis=1)
        parts.append(d)
    raw = pd.concat(parts, ignore_index=True)
    out = pd.DataFrame({
        "lmk_key": raw["LMK_KEY"].astype(str),
        "postcode": normalise(raw["POSTCODE"]).to_numpy(),
        "address": raw["ADDRESS"].fillna("").astype(str),
        "lodged": pd.to_datetime(raw.get("LODGEMENT_DATE"), errors="coerce") if "LODGEMENT_DATE" in raw else pd.NaT,
        "floor_area": pd.to_numeric(raw.get("TOTAL_FLOOR_AREA"), errors="coerce"),
        "energy_rating_num": raw.get("CURRENT_ENERGY_RATING", pd.Series(index=raw.index, dtype=str))
                                .str.strip().str.upper().map(ENERGY_RATING),
        "habitable_rooms": pd.to_numeric(raw.get("NUMBER_HABITABLE_ROOMS"), errors="coerce"),
        "age_band_year": raw.get("CONSTRUCTION_AGE_BAND", pd.Series(index=raw.index, dtype=object))
                            .map(age_band_to_year),
    })
    out = out.dropna(subset=["postcode"])
    out.loc[out["floor_area"] <= 0, "floor_area"] = np.nan
    return out.reset_index(drop=True)
