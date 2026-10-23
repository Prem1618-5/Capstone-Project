# Provenance log

- Raw rows read: **31,610,742**
- Rows kept: **6,249,268**
- Rows dropped: **25,361,474**

## Drops by stage and reason

| Stage | Reason | Rows |
|---|---|---:|
| load | missing_postcode | 50,792 |
| load | outside_load_ring_or_non_england_postcode | 23,177,907 |
| clean | superseded_record_version | 0 |
| clean | deleted_record | 0 |
| clean | outside_data_window_or_bad_date | 4,289 |
| clean | property_type_other | 143,902 |
| clean | duplicate_sale | 10,129 |
| history | ppd_category_not_selected | 304,161 |
| history | price_outside_hard_limits | 2,276 |
| history | non_positive_price | 0 |
| history | outside_training_ring | 1,592,708 |
| history | robust_outlier_mad_z>4.0 | 75,310 |

## Sources

| Name | File | Bytes | SHA-256 (first 16) |
|---|---|---:|---|
| HMLR PPD pp-1995 | pp-1995.csv | 139,427,399 | `9a3671663cf21518` |
| HMLR PPD pp-1996 | pp-1996.csv | 169,672,292 | `184730b4ab9fe2e9` |
| HMLR PPD pp-1997 | pp-1997.csv | 192,752,518 | `c8d7d481881034de` |
| HMLR PPD pp-1998 | pp-1998.csv | 185,265,661 | `a4a3b6c51521975e` |
| HMLR PPD pp-1999 | pp-1999.csv | 204,412,596 | `94244d50a2c82b8d` |
| HMLR PPD pp-2000 | pp-2000.csv | 193,403,540 | `ffc2ece4fbaa492a` |
| HMLR PPD pp-2001 | pp-2001.csv | 220,264,042 | `ae0e0806857def48` |
| HMLR PPD pp-2002 | pp-2002.csv | 239,344,429 | `a437468d27cc8f47` |
| HMLR PPD pp-2003 | pp-2003.csv | 219,039,457 | `46e83d6a44102a8b` |
| HMLR PPD pp-2004 | pp-2004.csv | 218,673,956 | `53b90da991535624` |
| HMLR PPD pp-2005 | pp-2005.csv | 187,585,989 | `0f4fa73bf0209ca8` |
| HMLR PPD pp-2006 | pp-2006.csv | 235,220,185 | `d79b8d7687d4159b` |
| HMLR PPD pp-2007 | pp-2007.csv | 226,206,473 | `c70508d262fbc555` |
| HMLR PPD pp-2008 | pp-2008.csv | 115,618,842 | `2d6f26f928b37089` |
| HMLR PPD pp-2009 | pp-2009.csv | 108,265,538 | `c90e30e37393ec35` |
| HMLR PPD pp-2010 | pp-2010.csv | 114,497,684 | `0c328111c1adfa81` |
| HMLR PPD pp-2011 | pp-2011.csv | 114,100,421 | `4715e27c40fc2dff` |
| HMLR PPD pp-2012 | pp-2012.csv | 115,480,992 | `6df8570c7b6ecaed` |
| HMLR PPD pp-2013 | pp-2013.csv | 140,174,843 | `c111999510f6b047` |
| HMLR PPD pp-2014 | pp-2014.csv | 170,482,701 | `6001129f1e3019c7` |
| HMLR PPD pp-2015 | pp-2015.csv | 175,207,909 | `b16108a0c074e863` |
| HMLR PPD pp-2016 | pp-2016.csv | 181,646,479 | `3ddb83af8195fc19` |
| HMLR PPD pp-2017 | pp-2017.csv | 185,355,333 | `e5eacbcfca377e07` |
| HMLR PPD pp-2018 | pp-2018.csv | 180,182,279 | `2e9fb3872f0800c8` |
| HMLR PPD pp-2019 | pp-2019.csv | 176,115,167 | `94764797c69f0255` |
| HMLR PPD pp-2020 | pp-2020.csv | 156,338,463 | `ca172e2eec82097d` |
| HMLR PPD pp-2021 | pp-2021.csv | 223,312,496 | `04f6869b861bcebd` |
| HMLR PPD pp-2022 | pp-2022.csv | 187,904,681 | `e543dd53d6b2f8f4` |
| HMLR PPD pp-2023 | pp-2023.csv | 150,366,878 | `0d87c096be0c46d3` |
| HMLR PPD pp-2024 | pp-2024.csv | 162,424,209 | `afec0cff353cc457` |
| HMLR PPD pp-2025 | pp-2025.csv | 169,648,191 | `83540b18086e5748` |
| HMLR PPD pp-2026 | pp-2026.csv | 67,147,774 | `3ba529a2e622f381` |
| ONS postcode lookup | PCD_OA21_LSOA21_MSOA21_LAD_NOV25_UK_LU.csv | 416,550,408 | `99721657ff14f10d` |
| IMD 2025 File 7 | imd2025_file7.csv | 9,897,666 | `b1b716aa2e476449` |

## Notes

- Postcode coordinates inside load ring by source: {'codepoint': 388706, 'sector_centroid': 243188, 'district_centroid': 13939}
- Postcodes inside load ring without an LSOA/IMD match: 1,709
- Rows kept only for evaluation (fixed test filter, dropped from history): 75,310
- EPC enrichment not used in this run (no EPC bulk files found or disabled).
