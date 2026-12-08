# Provenance log

- Raw rows read: **31,791,593**
- Rows kept: **6,256,373**
- Rows dropped: **25,535,220**

## Drops by stage and reason

| Stage | Reason | Rows |
|---|---|---:|
| load | missing_postcode | 51,000 |
| load | outside_load_ring_or_non_england_postcode | 23,315,319 |
| clean | superseded_record_version | 0 |
| clean | deleted_record | 0 |
| clean | outside_data_window_or_bad_date | 27,266 |
| clean | property_type_other | 145,704 |
| clean | duplicate_sale | 10,167 |
| history | postcode_without_geography | 0 |
| history | ppd_category_not_selected | 307,953 |
| history | price_outside_hard_limits | 2,280 |
| history | non_positive_price | 0 |
| history | outside_training_ring | 1,596,048 |
| history | property_type_not_selected | 0 |
| history | robust_outlier_mad_z>4.0 | 79,483 |

## Sources

| Name | File | Bytes | SHA-256 (first 16) |
|---|---|---:|---|
| HMLR PPD pp-1995 | pp-1995.csv | 139,429,897 | `bc078bfc95be0cd0` |
| HMLR PPD pp-1996 | pp-1996.csv | 169,675,900 | `433427fb9544a1e9` |
| HMLR PPD pp-1997 | pp-1997.csv | 192,756,478 | `ae8a266a6329b2b6` |
| HMLR PPD pp-1998 | pp-1998.csv | 185,267,871 | `e2528c10ce1e979a` |
| HMLR PPD pp-1999 | pp-1999.csv | 204,415,428 | `4702fb06de9a7be4` |
| HMLR PPD pp-2000 | pp-2000.csv | 193,405,897 | `bc2d0a90ca84f46f` |
| HMLR PPD pp-2001 | pp-2001.csv | 220,267,704 | `30f19f9ca9743266` |
| HMLR PPD pp-2002 | pp-2002.csv | 239,347,043 | `58d5e5f6a609fa41` |
| HMLR PPD pp-2003 | pp-2003.csv | 219,041,872 | `0c42fd1864c04c09` |
| HMLR PPD pp-2004 | pp-2004.csv | 218,677,553 | `972cd1429506c81e` |
| HMLR PPD pp-2005 | pp-2005.csv | 187,588,696 | `1ffd52736ab855d4` |
| HMLR PPD pp-2006 | pp-2006.csv | 235,229,102 | `d66be6b9d9fe85d5` |
| HMLR PPD pp-2007 | pp-2007.csv | 226,208,373 | `db942b4134045340` |
| HMLR PPD pp-2008 | pp-2008.csv | 115,619,235 | `39fc685170a63a6e` |
| HMLR PPD pp-2009 | pp-2009.csv | 108,266,440 | `7c8d07f87a15e80c` |
| HMLR PPD pp-2010 | pp-2010.csv | 114,498,147 | `3f79c947dc710924` |
| HMLR PPD pp-2011 | pp-2011.csv | 114,101,646 | `96d714823cf7e490` |
| HMLR PPD pp-2012 | pp-2012.csv | 115,481,904 | `0d3d2ef20488485c` |
| HMLR PPD pp-2013 | pp-2013.csv | 140,177,449 | `3963bd716c38b12a` |
| HMLR PPD pp-2014 | pp-2014.csv | 170,486,907 | `a7ca689477cbcf35` |
| HMLR PPD pp-2015 | pp-2015.csv | 175,212,142 | `96e776e6f6ec3856` |
| HMLR PPD pp-2016 | pp-2016.csv | 181,690,195 | `37cb5754e3de545d` |
| HMLR PPD pp-2017 | pp-2017.csv | 185,364,745 | `39f2555d1418fcc2` |
| HMLR PPD pp-2018 | pp-2018.csv | 180,185,473 | `f9dfd8dc97147854` |
| HMLR PPD pp-2019 | pp-2019.csv | 176,130,639 | `e77bfc4feba75b10` |
| HMLR PPD pp-2020 | pp-2020.csv | 156,407,216 | `b9d08cf0ce25b1cf` |
| HMLR PPD pp-2021 | pp-2021.csv | 223,373,659 | `8193f1059d1e5081` |
| HMLR PPD pp-2022 | pp-2022.csv | 187,984,456 | `d40cbc334905ed6a` |
| HMLR PPD pp-2023 | pp-2023.csv | 150,455,790 | `9cfc1761c021fd4c` |
| HMLR PPD pp-2024 | pp-2024.csv | 162,693,950 | `093d062dc909703a` |
| HMLR PPD pp-2025 | pp-2025.csv | 174,982,097 | `97cf4175e3d0ff45` |
| HMLR PPD pp-2026 | pp-2026.csv | 92,646,790 | `3ae110e7e0bbec48` |
| ONS postcode lookup | PCD_OA21_LSOA21_MSOA21_LAD_NOV25_UK_LU.csv | 416,550,408 | `99721657ff14f10d` |
| IMD 2025 File 7 | imd2025_file7.csv | 9,897,666 | `b1b716aa2e476449` |

## Notes

- Postcode coordinates inside load ring by source: {'codepoint': 388695, 'sector_centroid': 243548, 'district_centroid': 14032}
- Postcodes inside load ring without an LSOA/IMD match: 2,151
- Code-Point Open: 120 area files
- Rows kept only for evaluation (fixed test filter, dropped from history): 79,483
- EPC enrichment not used in this run (no EPC bulk files found or disabled).
