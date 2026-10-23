"""fairvalue web demo (Streamlit).

Calls the same service layer as the API (fairvalue.service), so there is one
source of truth. Run with:

    FAIRVALUE_ARTIFACTS=artifacts streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from fairvalue import ATTRIBUTION, DISCLAIMER
from fairvalue.service import ServiceError, get_service

ARTIFACTS = os.environ.get("FAIRVALUE_ARTIFACTS", "artifacts")
TYPE_LABELS = {"D": "Detached", "S": "Semi-detached", "T": "Terraced", "F": "Flat / maisonette"}
CRITERIA = {"appreciation": "Appreciation", "yield": "Rental yield", "neighbourhood": "Neighbourhood",
            "stability": "Stability"}
PAGES = ["Fair price", "Rent & yield", "Investment optimizer", "Area explorer", "About"]

st.set_page_config(page_title="fairvalue · London", page_icon="🏠", layout="wide")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner="Loading model and area data…")
def load_service(path: str):
    return get_service(path)


def money(x) -> str:
    if x is None or pd.isna(x):
        return "–"
    x = float(x)
    if abs(x) >= 1_000_000:
        return f"£{x / 1_000_000:,.2f}m"
    if abs(x) >= 10_000:
        return f"£{x / 1_000:,.0f}k"
    return f"£{x:,.0f}"


def pct(x, digits: int = 1) -> str:
    return "–" if x is None or pd.isna(x) else f"{100 * float(x):.{digits}f}%"


def type_label(code: str) -> str:
    return TYPE_LABELS.get(code, code)


def range_chart(pred: dict, asking: float | None = None) -> go.Figure:
    """Horizontal band chart: 90% band (light), 80% band (dark), point estimate (dot)."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[pred["lo90"], pred["hi90"]], y=["band", "band"], mode="lines",
                             line={"width": 26, "color": "rgba(37, 99, 235, 0.25)"}, name="90% band",
                             hovertemplate="%{x:,.0f}<extra>90% band</extra>"))
    fig.add_trace(go.Scatter(x=[pred["lo80"], pred["hi80"]], y=["band", "band"], mode="lines",
                             line={"width": 26, "color": "rgba(37, 99, 235, 0.6)"}, name="80% band",
                             hovertemplate="%{x:,.0f}<extra>80% band</extra>"))
    fig.add_trace(go.Scatter(x=[pred["point"]], y=["band"], mode="markers", name="Fair value",
                             marker={"size": 18, "color": "#111827", "symbol": "diamond"},
                             hovertemplate="%{x:,.0f}<extra>Fair value</extra>"))
    if asking:
        fig.add_vline(x=asking, line_dash="dash", line_color="#dc2626",
                      annotation_text=f"Asking {money(asking)}", annotation_position="top")
    fig.update_layout(height=170, margin={"l": 10, "r": 10, "t": 30, "b": 10}, showlegend=True,
                      legend={"orientation": "h", "y": -0.35}, yaxis={"visible": False},
                      xaxis={"tickprefix": "£", "tickformat": ",.0f"})
    return fig


def drivers_chart(drivers: list[dict]) -> go.Figure:
    d = pd.DataFrame(drivers).iloc[::-1]
    colors = ["#16a34a" if v >= 0 else "#dc2626" for v in d["effect_pct"]]
    fig = go.Figure(go.Bar(x=d["effect_pct"], y=d["label"], orientation="h", marker_color=colors,
                           hovertemplate="%{x:+.1f}%<extra></extra>"))
    fig.update_layout(height=40 + 32 * len(d), margin={"l": 10, "r": 10, "t": 10, "b": 10},
                      xaxis={"ticksuffix": "%", "title": "Approximate effect on fair price"})
    return fig


def show_error(err: Exception) -> None:
    st.error(f"⚠️ {err}")


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def page_fair_price(svc) -> None:
    st.header("Fair price band")
    st.caption("What would this home sell for today, based on registered sales — with an honest range.")
    with st.form("fair_price"):
        c1, c2, c3, c4 = st.columns(4)
        postcode = c1.text_input("Postcode", value=st.session_state.get("postcode", ""),
                                 placeholder="e.g. SW11 6AA")
        ptype = c2.selectbox("Property type", list(TYPE_LABELS), format_func=type_label, index=3)
        tenure = c3.selectbox("Tenure", ["F", "L"], format_func=lambda t: "Freehold" if t == "F" else "Leasehold",
                              index=1 if ptype == "F" else 0)
        new_build = c4.checkbox("New build")
        with st.expander("Optional: previous sale and asking price"):
            o1, o2, o3 = st.columns(3)
            prev_price = o1.number_input("Last sale price (£)", min_value=0, step=5_000, value=0)
            prev_date = o2.text_input("Last sale month (YYYY-MM)", placeholder="2019-06")
            asking = o3.number_input("Asking price (£) – quote check", min_value=0, step=5_000, value=0)
        submitted = st.form_submit_button("Estimate fair price", type="primary")

    if submitted:
        if not postcode.strip():
            st.warning("Please enter a postcode.")
            return
        profile = {"postcode": postcode, "property_type": ptype, "tenure": tenure, "new_build": new_build,
                   "previous_price": float(prev_price) if prev_price else None,
                   "previous_date": prev_date.strip() or None if prev_price else None,
                   "asking_price": float(asking) if asking else None}
        try:
            st.session_state["prediction"] = svc.predict(profile)
            st.session_state["profile"] = profile
            st.session_state["postcode"] = postcode
        except (ServiceError, ValueError) as err:
            show_error(err)
            return

    pred = st.session_state.get("prediction")
    if not pred:
        st.info("Enter a postcode inside the 50 km catchment around Charing Cross to begin.")
        return
    profile = st.session_state["profile"]

    st.subheader(f"{type_label(profile['property_type'])} in {pred['postcode']} · {pred['lad_name']}")
    m1, m2, m3 = st.columns(3)
    m1.metric("Fair value (point estimate)", money(pred["point"]))
    m2.metric("80% band", f"{money(pred['lo80'])} – {money(pred['hi80'])}")
    m3.metric("90% band", f"{money(pred['lo90'])} – {money(pred['hi90'])}")
    st.markdown(f"**In plain English:** we'd expect about **8 in 10** similar sales to complete between "
                f"**{money(pred['lo80'])}** and **{money(pred['hi80'])}** "
                f"(market level of {pred['valuation_month']}).")
    st.plotly_chart(range_chart(pred, profile.get("asking_price")))

    qc = pred.get("quote_check")
    if qc:
        box = st.success if qc["position"].startswith("within") else st.warning
        box(f"**Quote check:** asking price is {qc['vs_point_pct']:+.1f}% vs our point estimate — "
            f"{qc['position']}. {qc['message']}")
    for w in pred.get("warnings", []):
        st.warning(w)

    left, right = st.columns([1, 1])
    with left:
        st.markdown("**What drives this estimate**")
        if pred.get("drivers"):
            st.plotly_chart(drivers_chart(pred["drivers"]))
            st.caption("Effects from TreeSHAP on the log-price model: how much each factor pushes this "
                       "estimate up or down versus a typical property. Approximate, not additive in £.")
        else:
            st.caption("Explanations are available for the gradient-boosted model only.")
    with right:
        st.markdown("**Recent sales in the same postcode sector**")
        comps = pd.DataFrame(pred.get("comparables", []))
        if comps.empty:
            st.caption("No recent sales in this sector.")
        else:
            comps["price"] = comps["price"].map(money)
            comps["new_build"] = comps["new_build"].map({True: "Yes", False: ""})
            st.dataframe(comps[["date", "price", "street", "property_type", "tenure", "new_build"]],
                         hide_index=True)
            st.caption("House numbers are omitted. Contains HM Land Registry data © Crown copyright.")

    with st.expander("How to read this"):
        st.markdown(
            "The **point estimate** is the model's best guess of the registered sale price today. "
            "The **bands** come from *conformal prediction*: we checked how far the model's guesses missed on "
            "recent sales it had never seen, and widened the range until 80% (or 90%) of those sales fell inside. "
            "So the band is a measured promise about accuracy, not a guess — but it can't see condition, "
            "renovations or lease length, so always compare with a survey."
        )


def yield_from_band(pred: dict, rent_row: dict) -> dict:
    """Gross yield range = annual rent quartiles over the fair price band."""
    return {"low": rent_row["lq"] * 12 / pred["hi80"] if rent_row.get("lq") else None,
            "mid": rent_row["median"] * 12 / pred["point"] if rent_row.get("median") else None,
            "high": rent_row["uq"] * 12 / pred["lo80"] if rent_row.get("uq") else None}


def rent_frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows).rename(columns={"category": "Category", "lq": "Lower quartile",
                                            "median": "Median", "uq": "Upper quartile"})
    for c in ["Lower quartile", "Median", "Upper quartile"]:
        df[c] = df[c].map(lambda v: "–" if v is None or pd.isna(v) else f"£{v:,.0f}")
    return df


def page_rent_yield(svc) -> None:
    st.header("Rent range and gross yield")
    st.caption("Area rents are borough-level guides from the ONS, not a prediction for one property.")
    postcode = st.text_input("Postcode", value=st.session_state.get("postcode", ""), placeholder="e.g. CR0 1AA")
    if not postcode.strip():
        st.info("Enter a postcode (or estimate a fair price first).")
        return
    try:
        rent = svc.rent(postcode=postcode)
    except (ServiceError, ValueError) as err:
        show_error(err)
        return

    st.subheader(f"Monthly rents in {rent['lad_name']}")
    c1, c2 = st.columns(2)
    c1.markdown("**By bedrooms**")
    c1.dataframe(rent_frame(rent["by_bedroom"]), hide_index=True)
    c2.markdown("**By property type**")
    c2.dataframe(rent_frame(rent["by_type"]), hide_index=True)
    st.caption(f"{rent['period_note']} {rent['note']}")

    st.subheader("Gross yield range")
    pred, profile = st.session_state.get("prediction"), st.session_state.get("profile")
    same = pred and profile and pred["postcode"].replace(" ", "") == postcode.upper().replace(" ", "")
    if same:
        ptype = profile["property_type"]
        row = next((r for r in rent["by_type"] if r["category"] == svc_type_name(ptype)), None)
        if row is None:
            st.caption("No rent statistics for this property type here.")
            return
        y = yield_from_band(pred, row)
        st.caption(f"Using your fair price band for the {type_label(ptype).lower()} at {pred['postcode']}.")
    else:
        ptype = st.selectbox("Property type", list(TYPE_LABELS), format_func=type_label, index=3)
        try:
            district = svc.locate(postcode)[0]["district"]
            sc = svc.scorecard(district, ptype)
        except (ServiceError, ValueError, KeyError) as err:
            show_error(err)
            return
        y = {"low": sc.get("yield_low"), "mid": sc.get("yield_mid"), "high": sc.get("yield_high")}
        st.caption(f"Using the typical fair price of a {type_label(ptype).lower()} in {district} "
                   f"({money(sc.get('price_mid'))}).")
    m1, m2, m3 = st.columns(3)
    m1.metric("Low (cheap rent, high price)", pct(y["low"]))
    m2.metric("Middle", pct(y["mid"]))
    m3.metric("High (dear rent, low price)", pct(y["high"]))
    st.warning("**Gross yield, before costs**: excludes letting fees, maintenance, service charge, ground rent, "
               "voids, insurance, tax and mortgage interest. Net yields are typically 1–3 points lower.")


def svc_type_name(code: str) -> str:
    """Rent rows use the service's type names (e.g. 'Flat/maisonette')."""
    return {"D": "Detached", "S": "Semi-detached", "T": "Terraced", "F": "Flat/maisonette"}[code]


def options_frame(options: list[dict]) -> pd.DataFrame:
    rows = []
    for o in options:
        rows.append({
            "Rank": o["rank"], "District": o["district"], "Borough": o["lad_name"],
            "Type": type_label(o["property_type"]), "Fair price": money(o["price_mid"]),
            "80% band": f"{money(o['lo80'])} – {money(o['hi80'])}",
            "Gross yield": f"{pct(o['yield_low'])} – {pct(o['yield_high'])}",
            "5y growth / yr": pct(o.get("appreciation")), "Volatility": pct(o.get("volatility")),
            "IMD decile": "–" if o.get("imd_decile") is None else f"{o['imd_decile']:.1f}",
            "Score": round(o["total_score"], 3), "Robustness": pct(o.get("robustness"), 0),
            "Pareto": "✓" if o.get("pareto") else "",
        })
    return pd.DataFrame(rows)


def contributions_chart(options: list[dict]) -> go.Figure:
    long = []
    for o in options:
        label = f"#{o['rank']} {o['district']} {o['property_type']}"
        for key, val in (o.get("contributions") or {}).items():
            long.append({"option": label, "criterion": CRITERIA.get(key, key), "contribution": val})
    df = pd.DataFrame(long)
    fig = px.bar(df, x="option", y="contribution", color="criterion", barmode="stack",
                 labels={"contribution": "Weighted score", "option": ""})
    fig.update_layout(height=360, margin={"l": 10, "r": 10, "t": 10, "b": 10}, legend={"orientation": "h"})
    return fig


def options_map(options: list[dict]) -> go.Figure | None:
    df = pd.DataFrame(options).dropna(subset=["lat", "lon"])
    if df.empty:
        return None
    df["type"] = df["property_type"].map(type_label)
    df["label"] = df["district"] + " · " + df["type"]
    fig = px.scatter_map(df, lat="lat", lon="lon", size="total_score", color="type", hover_name="label",
                         hover_data={"price_mid": ":,.0f", "yield_mid": ":.2%", "rank": True, "lat": False,
                                     "lon": False, "total_score": ":.3f"},
                         zoom=8, height=430, map_style="open-street-map", size_max=22)
    fig.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0}, legend={"orientation": "h"})
    return fig


def page_optimizer(svc) -> None:
    st.header("Investment optimizer")
    st.caption("Ranks postcode districts × property types under your budget by weighing historical "
               "appreciation, rental yield, neighbourhood quality and price stability. Decision support only.")
    with st.form("optimizer"):
        c1, c2, c3 = st.columns(3)
        budget = c1.number_input("Budget (£)", min_value=50_000, max_value=10_000_000, value=450_000, step=25_000)
        types = c2.multiselect("Property types", list(TYPE_LABELS), default=["F", "T"], format_func=type_label)
        max_dist = c3.slider("Max distance from Charing Cross (km)", 5, 50, 50)
        st.markdown("**How much do you care about…** (0 = ignore)")
        w1, w2, w3, w4 = st.columns(4)
        weights = {"appreciation": w1.slider("Appreciation", 0.0, 5.0, 1.0, 0.5),
                   "yield": w2.slider("Rental yield", 0.0, 5.0, 1.0, 0.5),
                   "neighbourhood": w3.slider("Neighbourhood", 0.0, 5.0, 1.0, 0.5),
                   "stability": w4.slider("Stability (low volatility)", 0.0, 5.0, 1.0, 0.5)}
        d1, d2, d3 = st.columns(3)
        min_decile = d1.slider("Minimum deprivation decile (1 = most deprived)", 1, 10, 1)
        conservative = d2.toggle("Conservative: top of 80% band must fit budget", value=True)
        n_results = d3.slider("Number of options", 3, 25, 10)
        with st.expander("Portfolio mode (pick several options under one total budget)"):
            p1, p2, p3 = st.columns(3)
            use_portfolio = p1.checkbox("Build a portfolio")
            portfolio_budget = p1.number_input("Total budget (£)", min_value=100_000, value=1_200_000, step=50_000)
            portfolio_size = p2.slider("Max number of properties", 2, 6, 3)
            max_per_lad = p3.slider("Max per borough", 1, 3, 1)
        run = st.form_submit_button("Find best-value options", type="primary")

    if run:
        if not types:
            st.warning("Pick at least one property type.")
            return
        if sum(weights.values()) == 0:
            st.warning("Give at least one criterion a weight above zero.")
            return
        request = {"budget": float(budget), "property_types": types, "weights": weights,
                   "max_distance_km": float(max_dist), "min_imd_decile": float(min_decile) if min_decile > 1 else None,
                   "conservative": conservative, "n_results": int(n_results), "min_sales": 10,
                   "portfolio_budget": float(portfolio_budget) if use_portfolio else None,
                   "portfolio_size": int(portfolio_size), "max_per_lad": int(max_per_lad)}
        try:
            st.session_state["opt_result"] = svc.optimize(request)
        except (ServiceError, ValueError) as err:
            show_error(err)
            return

    res = st.session_state.get("opt_result")
    if not res:
        st.info("Set your budget and priorities, then press **Find best-value options**.")
        return
    options = res.get("options", [])
    st.markdown(f"**{res.get('n_feasible', 0)}** district × type options fit your constraints; "
                f"showing the top {len(options)}.")
    if not options:
        st.warning("Nothing fits. Try a higher budget, more property types, a larger radius, "
                   "or switch off conservative mode.")
        return

    st.dataframe(options_frame(options), hide_index=True)
    st.caption("**Robustness** = share of 200 small random changes to your weights in which the option stays in "
               "the top list. **Pareto ✓** = no other option is better on every criterion at once.")
    left, right = st.columns([1, 1])
    with left:
        st.markdown("**Where they are**")
        fig = options_map(options)
        if fig is not None:
            st.plotly_chart(fig)
    with right:
        st.markdown("**Trade-offs: what each option's score is made of**")
        st.plotly_chart(contributions_chart(options))

    port = res.get("portfolio")
    if port:
        st.subheader("Portfolio")
        chosen = port.get("options") or port.get("chosen") or []
        if chosen:
            st.dataframe(options_frame(chosen), hide_index=True)
        st.markdown(f"Total price **{money(port.get('total_price'))}** · total score "
                    f"**{port.get('total_score', 0):.3f}** · solver: {port.get('status', '–')}")

    st.subheader("Check before you decide")
    for item in res.get("check_before_you_decide", []):
        st.markdown(f"- {item}")
    if res.get("caveats"):
        with st.expander("Caveats"):
            for c in res["caveats"]:
                st.markdown(f"- {c}")


def page_area_explorer(svc) -> None:
    st.header("Area explorer")
    sc = svc.scorecard_df
    boroughs = sorted(sc["lad_name"].dropna().unique())
    c1, c2 = st.columns(2)
    borough = c1.selectbox("Borough / local authority", boroughs)
    ptype = c2.selectbox("Property type", list(TYPE_LABELS), format_func=type_label, index=3)
    rows = sc[(sc["lad_name"] == borough) & (sc["property_type"] == ptype)]
    if rows.empty:
        st.info("No scorecard rows for this combination.")
        return
    lad = rows["lad"].iat[0]
    m1, m2, m3 = st.columns(3)
    m1.metric("Appreciation (5y, per year)", pct(rows["appreciation"].iat[0]))
    m2.metric("Volatility (sd of yearly change)", pct(rows["volatility"].iat[0]))
    m3.metric("Last 12 months", pct(rows["growth_1y"].iat[0]))

    series = svc.index_series(lad, ptype)
    if len(series):
        fig = px.line(series, x="month", y="index", labels={"index": "Index (first month = 100)", "month": ""})
        fig.update_layout(height=340, margin={"l": 10, "r": 10, "t": 10, "b": 10})
        st.plotly_chart(fig)
        st.caption("Local price index built only from past registered sales (trailing median, shrunk towards "
                   "the borough level). Historical description, not a forecast.")

    st.markdown(f"**Postcode districts in {borough}**")
    table = rows.sort_values("price_mid")[["district", "price_mid", "lo80", "hi80", "yield_mid", "imd_decile",
                                           "n_sales_12m"]].copy()
    table = table.rename(columns={"district": "District", "price_mid": "Typical fair price", "lo80": "80% low",
                                  "hi80": "80% high", "yield_mid": "Gross yield", "imd_decile": "IMD decile",
                                  "n_sales_12m": "Sales (12m)"})
    for c in ["Typical fair price", "80% low", "80% high"]:
        table[c] = table[c].map(money)
    table["Gross yield"] = table["Gross yield"].map(pct)
    st.dataframe(table, hide_index=True)


def page_about(svc) -> None:
    st.header("About fairvalue")
    st.error(f"**Not financial advice.** {DISCLAIMER}")
    st.markdown(
        "A data-centric AI system for **real estate price prediction and investment optimization** within "
        "50 km of Charing Cross, built entirely on official UK open data. It gives a fair price *band* with "
        "measured uncertainty, area rent ranges, gross yield ranges and a budget-constrained optimizer."
    )
    st.subheader("Sustainable Development Goals")
    st.markdown(
        "- **SDG 8 – Decent work and economic growth:** clearer prices help households and small investors make "
        "sound financial decisions.\n"
        "- **SDG 9 – Industry, innovation and infrastructure:** an open, reproducible AI pipeline on public data "
        "that anyone can audit and reuse.\n"
        "- **SDG 11 – Sustainable cities and communities:** market transparency across a whole commuting "
        "catchment, with neighbourhood context alongside price."
    )
    meta = svc.meta
    metrics = meta.get("metrics", {})
    if metrics:
        st.subheader("How accurate is it? (out-of-time test period)")
        c = st.columns(5)
        c[0].metric("Median error", pct(metrics.get("mdape")))
        c[1].metric("Within ±10%", pct(metrics.get("within_10"), 0))
        c[2].metric("Within ±20%", pct(metrics.get("within_20"), 0))
        c[3].metric("80% band coverage", pct(metrics.get("coverage_80"), 0))
        c[4].metric("90% band coverage", pct(metrics.get("coverage_90"), 0))
        st.caption(f"Data to {meta.get('data_end', '–')}; market level {meta.get('serving_month', '–')}; "
                   f"trained on {meta.get('n_train', 0):,} sales.")
    st.subheader("Known limitations")
    epc = meta.get("epc_used", False)
    st.markdown(
        "- No **lease length** in the open data (matters a lot for flats).\n"
        "- Rents are **area-level** (borough), not quality-adjusted; yields are **gross**.\n"
        + ("- Floor area comes from **EPC** records matched by address; unmatched homes rely on location only.\n"
           if epc else
           "- This build has **no EPC floor area**, so size and condition are unknown to the model.\n")
        + "- Past growth is **historical**, not a forecast. Land value is context only and never scored."
    )
    st.subheader("Data sources and attribution")
    st.markdown(
        "HM Land Registry Price Paid Data · OS Code-Point Open · ONS postcode lookup · "
        "English Indices of Deprivation 2025 · ONS Private Rental Market Statistics · "
        "ONS Price Index of Private Rents."
    )
    st.caption(svc.info().get("attribution", ATTRIBUTION))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    st.sidebar.title("🏠 fairvalue")
    st.sidebar.caption("Fair prices, rents and best-value areas within 50 km of central London.")
    page = st.sidebar.radio("Go to", PAGES)
    st.sidebar.divider()
    st.sidebar.caption(DISCLAIMER)
    try:
        svc = load_service(ARTIFACTS)
    except FileNotFoundError:
        st.error(f"No trained artifacts found in `{ARTIFACTS}`. Run `make demo` (synthetic) or `make all` "
                 "(real data) first, or set FAIRVALUE_ARTIFACTS.")
        st.stop()
    {"Fair price": page_fair_price, "Rent & yield": page_rent_yield, "Investment optimizer": page_optimizer,
     "Area explorer": page_area_explorer, "About": page_about}[page](svc)


main()
