"""UK postcode helpers.

A postcode looks like ``SW11 6AA``: outward code (``SW11``, the *district*) and inward code
(``6AA``). The *sector* is the postcode without its last two characters (``SW11 6``).
"""

from __future__ import annotations

import re

import pandas as pd

_NON_ALNUM = re.compile(r"[^A-Z0-9]")


def normalise_one(postcode: str | None) -> str:
    """Upper-case with one space before the inward code: ``' sw116aa '`` -> ``'SW11 6AA'``.

    Text that cannot be a postcode is returned cleaned but unchanged in shape, so a lookup
    simply misses it instead of raising.
    """
    if postcode is None:
        return ""
    compact = _NON_ALNUM.sub("", str(postcode).upper())
    if len(compact) < 5:
        return compact
    return f"{compact[:-3]} {compact[-3:]}"


def normalise(postcodes: pd.Series) -> pd.Series:
    """Vectorised `normalise_one`; anything with fewer than 5 or more than 7 characters becomes NA."""
    compact = postcodes.astype("string").str.upper().str.replace(r"[^A-Z0-9]", "", regex=True)
    ok = compact.str.len().between(5, 7)
    out = compact.str[:-3] + " " + compact.str[-3:]
    return out.where(ok)


def sector_of(postcodes: pd.Series) -> pd.Series:
    """``'SW11 6AA'`` -> ``'SW11 6'`` (input must already be normalised)."""
    return postcodes.str[:-2]


def district_of(postcodes: pd.Series) -> pd.Series:
    """``'SW11 6AA'`` -> ``'SW11'`` (the outward code; input must already be normalised)."""
    return postcodes.str.split(" ").str[0]


def area_of(postcodes: pd.Series) -> pd.Series:
    """``'SW11 6AA'`` -> ``'SW'`` (leading letters of the outward code)."""
    return postcodes.str.extract(r"^([A-Z]{1,2})", expand=False)
