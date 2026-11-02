"""Data layer: official sources -> clean_sales (contract 1) -> model_features (contract 2).

    sources     download + one reader per native file format
    geo         postcode coordinates, local authority and deprivation (the geography table)
    cleaning    raw sales -> clean_sales, with a provenance log of every dropped row
    epc_match   sales <-> EPC certificate address matching (optional floor-area features)
    features    clean_sales -> model_features (past-only area encodings, splits)
    contracts   runtime checks of the data contracts
    postcodes   postcode normalisation helpers
    synthetic   offline dataset written in the exact official file formats
"""
