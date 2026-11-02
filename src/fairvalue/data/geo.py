"""Geography table: one row per English postcode inside the load ring.

Joins three official sources:

* ONS postcode lookup  -> every postcode ever issued (also terminated ones), its LSOA and local authority;
* OS Code-Point Open   -> coordinates of *live* postcodes. A live English postcode that is newer than the lookup
                          is kept too: its local authority comes from Code-Point's admin district code and its
                          LSOA (hence deprivation) stays missing;
* IoD 2025 File 7      -> deprivation scores per LSOA.

Terminated postcodes have no coordinates of their own, but older sales still use them. They fall back to
the centroid of their postcode **sector**, then of their **district**; ``coord_source`` records which one
was used so the weaker locations stay visible.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fairvalue.config import Config
from fairvalue.data import sources
from fairvalue.data.features import IMD_FEATURES
from fairvalue.data.postcodes import district_of, sector_of

ENGLAND = "E92000001"  # Code-Point country code
GEO_COLUMNS = ["postcode", "sector", "district", "lad", "lad_name", "lsoa", "easting", "northing", "lat", "lon",
               "dist_km", "terminated", "coord_source", "imd_decile", *IMD_FEATURES]


def build_geo(cfg: Config) -> tuple[pd.DataFrame, list[str]]:
    """Return (geo, provenance notes). Only postcodes within ``catchment.load_ring_km`` are kept."""
    from pyproj import Transformer

    c = cfg["catchment"]
    lookup, cp, imd = sources.read_lookup(cfg), sources.read_codepoint(cfg), sources.read_imd(cfg)

    newer = cp[(cp["country"] == ENGLAND) & ~cp["postcode"].isin(set(lookup["postcode"]))]
    names = lookup.drop_duplicates("lad").set_index("lad")["lad_name"]
    lookup = pd.concat([lookup, pd.DataFrame({
        "postcode": newer["postcode"].to_numpy(), "terminated": False, "lsoa": None,
        "lad": newer["lad"].to_numpy(), "lad_name": newer["lad"].map(names).fillna(newer["lad"]).to_numpy()})],
        ignore_index=True)
    geo = lookup.merge(cp[["postcode", "easting", "northing"]], on="postcode", how="left")
    geo["sector"] = sector_of(geo["postcode"])
    geo["district"] = district_of(geo["postcode"])
    has_xy = geo["easting"].notna()
    # A postcode that Code-Point still lists is live, whatever the lookup says.
    geo["terminated"] = geo["terminated"].to_numpy(bool) & ~has_xy.to_numpy()
    geo["coord_source"] = np.where(has_xy, "codepoint", None)

    live = geo[has_xy]
    for level, name in [("sector", "sector_centroid"), ("district", "district_centroid")]:
        centroid = live.groupby(level)[["easting", "northing"]].mean()
        missing = geo["easting"].isna()
        e, n = geo.loc[missing, level].map(centroid["easting"]), geo.loc[missing, level].map(centroid["northing"])
        found = e.notna()
        geo.loc[e.index[found], "easting"] = e[found]
        geo.loc[e.index[found], "northing"] = n[found]
        geo.loc[e.index[found], "coord_source"] = name
    geo = geo.dropna(subset=["easting", "northing"])  # nothing to locate them with

    geo["dist_km"] = np.hypot(geo["easting"] - c["easting"], geo["northing"] - c["northing"]) / 1000.0
    geo = geo[geo["dist_km"] <= c["load_ring_km"]].copy()

    lon, lat = Transformer.from_crs("EPSG:27700", "EPSG:4326", always_xy=True).transform(
        geo["easting"].to_numpy(), geo["northing"].to_numpy())
    geo["lat"], geo["lon"] = lat, lon

    geo = geo.merge(imd, on="lsoa", how="left")
    notes = [
        "Postcode coordinates inside load ring by source: "
        f"{ {str(k): int(v) for k, v in geo['coord_source'].value_counts().items()} }",
        f"Postcodes inside load ring without an LSOA/IMD match: {int(geo['imd_score'].isna().sum()):,}",
    ]
    return geo[GEO_COLUMNS].reset_index(drop=True), notes
