"""fairvalue: a data-centric AI system for real estate price prediction and
investment optimisation within 50 km of central London.

Layers (each talks to the next through a written data contract):
    data        -> clean_sales, model_features      (contracts 1 and 2)
    models      -> area_index, predict interface    (contracts 3 and 4)
    evaluation  -> harness, conformal coverage, ablations
    invest      -> rent, yield, scorecard, optimizer (contract 5)
    api / app   -> FastAPI service and Streamlit web demo
"""

__version__ = "1.0.0"

ATTRIBUTION = (
    "Contains HM Land Registry data © Crown copyright and database right 2026. "
    "This data is licensed under the Open Government Licence v3.0. "
    "Contains OS data © Crown copyright and database right 2026 (Code-Point Open). "
    "Contains Royal Mail data © Royal Mail copyright and database right 2026. "
    "Contains National Statistics data © Crown copyright and database right 2026 "
    "(ONS postcode lookup, Price Index of Private Rents, Private Rental Market Statistics). "
    "English Indices of Deprivation 2025, MHCLG, Open Government Licence v3.0."
)

DISCLAIMER = (
    "Decision-support information, not financial advice. Fair price bands are statistical "
    "estimates from registered sales; rents are area-level guides; yields are gross "
    "(no costs, tax, voids or financing). Always check before you decide."
)
