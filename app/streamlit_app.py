"""fairvalue web demo (Streamlit).

Calls the same service layer as the API (fairvalue.service), so there is one
source of truth. Run with:

    FAIRVALUE_ARTIFACTS=artifacts streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import html
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from fairvalue import ATTRIBUTION, DISCLAIMER
from fairvalue.service import ServiceError, get_service

ARTIFACTS = os.environ.get("FAIRVALUE_ARTIFACTS", "artifacts")
TYPE_LABELS = {"D": "Detached", "S": "Semi-detached", "T": "Terraced", "F": "Flat / maisonette"}
CRITERIA = {
    "appreciation": "Appreciation",
    "yield": "Rental yield",
    "neighbourhood": "Neighbourhood",
    "stability": "Stability",
}
PAGES = ["Fair price", "Rent & yield", "Investment optimizer", "Area explorer", "About"]
PAGE_ICONS = {
    "Fair price": "🏠",
    "Rent & yield": "💷",
    "Investment optimizer": "🎯",
    "Area explorer": "🗺️",
    "About": "ℹ️",
}

PALETTE = {
    "indigo": "#4F46E5",
    "violet": "#7C3AED",
    "sky": "#0EA5E9",
    "teal": "#0D9488",
    "emerald": "#10B981",
    "amber": "#F59E0B",
    "rose": "#F43F5E",
    "slate": "#0F172A",
    "muted": "#475569",
}

SAMPLE_PROPERTIES = [
    {"label": "SW11 1AA · Wandsworth", "postcode": "SW11 1AA", "ptype": "F", "tenure": "L"},
    {"label": "CR0 1AA · Croydon", "postcode": "CR0 1AA", "ptype": "T", "tenure": "F"},
    {"label": "E1 0AA · Tower Hamlets", "postcode": "E1 0AA", "ptype": "F", "tenure": "L"},
    {"label": "NW1 0AA · Camden", "postcode": "NW1 0AA", "ptype": "T", "tenure": "F"},
    {"label": "KT1 4AA · Richmond", "postcode": "KT1 4AA", "ptype": "S", "tenure": "F"},
]

OPT_PRESETS = {
    "growth": ("🚀 Growth Focus", {"appreciation": 4.0, "yield": 1.0, "neighbourhood": 1.5, "stability": 1.0}),
    "yield": ("💰 High Yield", {"appreciation": 1.0, "yield": 4.5, "neighbourhood": 1.0, "stability": 1.5}),
    "balanced": ("⚖️ Balanced", {"appreciation": 1.5, "yield": 1.5, "neighbourhood": 1.5, "stability": 1.5}),
    "defensive": ("🛡️ Low Risk", {"appreciation": 1.0, "yield": 1.0, "neighbourhood": 3.5, "stability": 4.0}),
}

st.set_page_config(page_title="fairvalue · London", page_icon="🏠", layout="wide")


# ---------------------------------------------------------------------------
# Theme & UI helpers
# ---------------------------------------------------------------------------
def inject_theme_css() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&family=JetBrains+Mono:wght@500;600&display=swap');

        :root {
            --fv-indigo: #4F46E5;
            --fv-violet: #7C3AED;
            --fv-teal: #0D9488;
            --fv-sky: #0EA5E9;
            --fv-rose: #F43F5E;
            --fv-amber: #F59E0B;
            --fv-ink: #0F172A;
            --fv-muted: #475569;
        }

        /* Accurate typography across UI without overriding Streamlit icon fonts */
        html, body, [data-testid="stAppViewContainer"], [data-testid="stSidebar"],
        p, li, label, input, textarea, select, button, .stMarkdown {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        }

        h1, h2, h3, h4, .fv-hero-title, .fv-kpi-value, [data-testid="stMetricValue"] {
            font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
            letter-spacing: -0.02em;
        }

        [data-testid="stMetricValue"], .fv-kpi-value, td, th {
            font-variant-numeric: tabular-nums;
        }

        code, pre, .fv-mono {
            font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace !important;
        }

        [data-testid="stIconMaterial"],
        .material-symbols-rounded,
        .material-symbols-outlined,
        .material-icons {
            font-family: 'Material Symbols Rounded', 'Material Symbols Outlined', 'Material Icons' !important;
        }

        /* Ambient pastel mesh canvas */
        [data-testid="stAppViewContainer"] > .main {
            background:
                radial-gradient(900px 420px at 8% -5%, rgba(79, 70, 229, 0.08), transparent 60%),
                radial-gradient(760px 380px at 92% 0%, rgba(14, 165, 233, 0.08), transparent 55%),
                radial-gradient(700px 360px at 55% 100%, rgba(16, 185, 129, 0.06), transparent 60%),
                #F8FAFC;
        }

        .block-container {
            padding-top: 1.6rem;
            padding-bottom: 3rem;
            max-width: 1220px;
        }

        /* Dark indigo gradient sidebar */
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #1E1B4B 0%, #312E81 52%, #0F172A 100%);
            border-right: 1px solid rgba(255, 255, 255, 0.12);
        }

        [data-testid="stSidebar"] * {
            color: #E2E8F0;
        }

        [data-testid="stSidebar"] .stRadio > div {
            gap: 0.35rem;
        }

        [data-testid="stSidebar"] .stRadio label {
            background: rgba(255, 255, 255, 0.06);
            border: 1px solid rgba(255, 255, 255, 0.10);
            border-radius: 12px;
            padding: 0.55rem 0.85rem;
            transition: all 0.18s ease;
            cursor: pointer;
        }

        [data-testid="stSidebar"] .stRadio label:hover {
            background: rgba(99, 102, 241, 0.28);
            border-color: rgba(165, 180, 252, 0.45);
            transform: translateX(2px);
        }

        [data-testid="stSidebar"] .stRadio label:has(input:checked) {
            background: linear-gradient(135deg, rgba(79, 70, 229, 0.85), rgba(14, 165, 233, 0.72));
            border-color: rgba(199, 210, 254, 0.75);
            box-shadow: 0 6px 18px rgba(15, 23, 42, 0.32);
        }

        [data-testid="stSidebar"] button {
            background: rgba(255, 255, 255, 0.12) !important;
            color: #F8FAFC !important;
            border: 1px solid rgba(255, 255, 255, 0.22) !important;
            border-radius: 10px !important;
        }

        [data-testid="stSidebar"] button:hover {
            background: rgba(244, 63, 94, 0.28) !important;
            border-color: rgba(251, 113, 133, 0.6) !important;
        }

        /* Hero banner */
        .fv-hero {
            border-radius: 20px;
            padding: 1.45rem 1.75rem;
            color: #FFFFFF;
            margin-bottom: 1.25rem;
            box-shadow: 0 14px 34px rgba(30, 27, 75, 0.14);
            position: relative;
            overflow: hidden;
        }

        .fv-hero-badge {
            display: inline-block;
            font-size: 0.75rem;
            font-weight: 600;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            padding: 0.25rem 0.72rem;
            border-radius: 999px;
            background: rgba(255, 255, 255, 0.18);
            border: 1px solid rgba(255, 255, 255, 0.28);
            margin-bottom: 0.55rem;
        }

        .fv-hero-title {
            font-size: 1.85rem;
            font-weight: 800;
            line-height: 1.18;
            margin: 0 0 0.35rem 0;
            color: #FFFFFF;
        }

        .fv-hero-sub {
            font-size: 0.98rem;
            line-height: 1.5;
            margin: 0;
            color: rgba(255, 255, 255, 0.92);
            max-width: 780px;
        }

        /* KPI cards */
        .fv-kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 16px;
            padding: 1rem 1.15rem 1.05rem 1.15rem;
            box-shadow: 0 6px 20px rgba(15, 23, 42, 0.04);
            height: 100%;
        }

        .fv-kpi-label {
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: #64748B;
            margin-bottom: 0.32rem;
        }

        .fv-kpi-value {
            font-size: 1.6rem;
            font-weight: 800;
            color: #0F172A;
            line-height: 1.2;
            margin-bottom: 0.28rem;
        }

        .fv-kpi-sub {
            font-size: 0.82rem;
            color: #475569;
            line-height: 1.35;
        }

        /* Info / SDG cards */
        .fv-sdg-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 16px;
            padding: 1.1rem 1.2rem;
            box-shadow: 0 6px 20px rgba(15, 23, 42, 0.04);
            height: 100%;
        }

        .fv-sdg-tag {
            display: inline-block;
            font-size: 0.74rem;
            font-weight: 700;
            padding: 0.2rem 0.6rem;
            border-radius: 999px;
            margin-bottom: 0.5rem;
        }

        /* Elevated form container */
        [data-testid="stForm"] {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 18px;
            padding: 1.25rem 1.35rem;
            box-shadow: 0 8px 26px rgba(15, 23, 42, 0.05);
        }

        /* Primary & secondary buttons */
        .stButton > button[kind="primary"],
        [data-testid="stFormSubmitButton"] > button {
            background: linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%) !important;
            color: #FFFFFF !important;
            border: none !important;
            border-radius: 12px !important;
            font-weight: 600 !important;
            padding: 0.52rem 1.15rem !important;
            box-shadow: 0 6px 18px rgba(79, 70, 229, 0.26) !important;
            transition: transform 0.14s ease, box-shadow 0.14s ease !important;
        }

        .stButton > button[kind="primary"]:hover,
        [data-testid="stFormSubmitButton"] > button:hover {
            transform: translateY(-1px);
            box-shadow: 0 10px 24px rgba(79, 70, 229, 0.34) !important;
        }

        .stButton > button[kind="secondary"] {
            background: #FFFFFF !important;
            color: #1E293B !important;
            border: 1px solid #CBD5E1 !important;
            border-radius: 11px !important;
            font-weight: 600 !important;
            transition: all 0.15s ease !important;
        }

        .stButton > button[kind="secondary"]:hover {
            border-color: #4F46E5 !important;
            background: #EEF2FF !important;
            color: #3730A3 !important;
        }

        [data-testid="stDownloadButton"] > button {
            background: linear-gradient(135deg, #0D9488 0%, #0EA5E9 100%) !important;
            color: #FFFFFF !important;
            border: none !important;
            border-radius: 11px !important;
            font-weight: 600 !important;
            box-shadow: 0 5px 15px rgba(13, 148, 136, 0.24) !important;
        }

        /* Expanders and dataframes */
        [data-testid="stExpander"] {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 14px;
        }

        [data-testid="stDataFrame"] {
            border-radius: 14px;
            overflow: hidden;
            border: 1px solid #E2E8F0;
        }

        .fv-section-label {
            font-size: 0.8rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #4F46E5;
            margin: 0.25rem 0 0.45rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_hero(badge: str, title: str, subtitle: str, gradient: str) -> None:
    st.markdown(
        f"""
        <div class="fv-hero" style="background: {gradient};">
            <div class="fv-hero-badge">{html.escape(badge)}</div>
            <div class="fv-hero-title">{html.escape(title)}</div>
            <p class="fv-hero-sub">{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(col, label: str, value: str, sub: str, accent: str) -> None:
    col.markdown(
        f"""
        <div class="fv-kpi-card" style="border-top: 4px solid {accent};">
            <div class="fv-kpi-label">{html.escape(label)}</div>
            <div class="fv-kpi-value">{html.escape(value)}</div>
            <div class="fv-kpi-sub">{html.escape(sub)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_plotly(fig: go.Figure) -> go.Figure:
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(255,255,255,0.85)",
        font={"family": "Inter, sans-serif", "color": "#0F172A", "size": 12},
        hoverlabel={"bgcolor": "#0F172A", "font_color": "#FFFFFF", "font_family": "Inter, sans-serif"},
    )
    return fig


def init_state(svc) -> None:
    if "_pending_nav" in st.session_state:
        st.session_state["nav_radio"] = st.session_state.pop("_pending_nav")
    if st.session_state.pop("_pending_fp_reset", False):
        for k, v in [
            ("fp_postcode", ""),
            ("postcode", ""),
            ("fp_ptype", "F"),
            ("fp_tenure", "L"),
            ("fp_new_build", False),
            ("fp_prev_price", 0),
            ("fp_prev_date", ""),
            ("fp_asking", 0),
        ]:
            st.session_state[k] = v

    st.session_state.setdefault("nav_radio", "Fair price")
    st.session_state.setdefault("postcode", "")
    st.session_state.setdefault("fp_postcode", st.session_state.get("postcode", ""))
    st.session_state.setdefault("fp_ptype", "F")
    st.session_state.setdefault("fp_tenure", "L")
    st.session_state.setdefault("fp_new_build", False)
    st.session_state.setdefault("fp_prev_price", 0)
    st.session_state.setdefault("fp_prev_date", "")
    st.session_state.setdefault("fp_asking", 0)
    st.session_state.setdefault("ry_postcode", st.session_state.get("postcode", ""))
    st.session_state.setdefault("ry_ptype", "F")

    # Optimizer widget defaults
    st.session_state.setdefault("opt_budget", 450_000)
    st.session_state.setdefault("opt_types", ["F", "T"])
    st.session_state.setdefault("opt_max_dist", 50)
    st.session_state.setdefault("opt_w_app", 1.0)
    st.session_state.setdefault("opt_w_yld", 1.0)
    st.session_state.setdefault("opt_w_nbr", 1.0)
    st.session_state.setdefault("opt_w_stb", 1.0)
    st.session_state.setdefault("opt_min_decile", 1)
    st.session_state.setdefault("opt_conservative", True)
    st.session_state.setdefault("opt_n_results", 10)
    st.session_state.setdefault("opt_use_portfolio", False)
    st.session_state.setdefault("opt_port_budget", 1_200_000)
    st.session_state.setdefault("opt_port_size", 3)
    st.session_state.setdefault("opt_max_lad", 1)

    boroughs = sorted(svc.scorecard_df["lad_name"].dropna().unique())
    if boroughs:
        st.session_state.setdefault("ae_borough", boroughs[0])
    st.session_state.setdefault("ae_ptype", "F")


def go_to_page(page: str) -> None:
    st.session_state["_pending_nav"] = page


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


def svc_type_name(code: str) -> str:
    """Rent rows use the service's type names (e.g. 'Flat/maisonette')."""
    return {"D": "Detached", "S": "Semi-detached", "T": "Terraced", "F": "Flat/maisonette"}[code]


def range_chart(pred: dict, asking: float | None = None) -> go.Figure:
    """Horizontal band chart: 90% band (light), 80% band (dark), point estimate (dot)."""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=[pred["lo90"], pred["hi90"]],
            y=["band", "band"],
            mode="lines",
            line={"width": 30, "color": "rgba(14, 165, 233, 0.25)"},
            name="90% conformal band",
            hovertemplate="£%{x:,.0f}<extra>90% band</extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[pred["lo80"], pred["hi80"]],
            y=["band", "band"],
            mode="lines",
            line={"width": 22, "color": "rgba(79, 70, 229, 0.75)"},
            name="80% conformal band",
            hovertemplate="£%{x:,.0f}<extra>80% band</extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[pred["point"]],
            y=["band"],
            mode="markers",
            name="Fair value estimate",
            marker={"size": 19, "color": "#10B981", "symbol": "diamond", "line": {"width": 2, "color": "#0F172A"}},
            hovertemplate="£%{x:,.0f}<extra>Fair value</extra>",
        )
    )
    if asking:
        fig.add_vline(
            x=asking,
            line_dash="dash",
            line_width=2.5,
            line_color=PALETTE["rose"],
            annotation_text=f"Asking {money(asking)}",
            annotation_position="top",
            annotation_font_color=PALETTE["rose"],
        )
    fig.update_layout(
        height=195,
        margin={"l": 12, "r": 12, "t": 34, "b": 10},
        showlegend=True,
        legend={"orientation": "h", "y": -0.35},
        yaxis={"visible": False},
        xaxis={"tickprefix": "£", "tickformat": ",.0f", "gridcolor": "#E2E8F0"},
    )
    return style_plotly(fig)


def drivers_chart(drivers: list[dict]) -> go.Figure:
    d = pd.DataFrame(drivers).iloc[::-1]
    colors = [PALETTE["emerald"] if v >= 0 else PALETTE["rose"] for v in d["effect_pct"]]
    fig = go.Figure(
        go.Bar(
            x=d["effect_pct"],
            y=d["label"],
            orientation="h",
            marker={"color": colors, "line": {"width": 0}},
            hovertemplate="%{x:+.1f}%<extra></extra>",
        )
    )
    fig.add_vline(x=0, line_color="#94A3B8", line_width=1.2)
    fig.update_layout(
        height=48 + 34 * len(d),
        margin={"l": 10, "r": 12, "t": 10, "b": 10},
        xaxis={"ticksuffix": "%", "title": "Approximate effect on fair price", "gridcolor": "#E2E8F0"},
        yaxis={"gridcolor": "rgba(0,0,0,0)"},
    )
    return style_plotly(fig)


def rent_comparison_chart(rent_rows: list[dict], title: str) -> go.Figure:
    df = pd.DataFrame(rent_rows)
    df = df.dropna(subset=["median"])
    fig = go.Figure()
    for name, col, color in [
        ("Lower quartile", "lq", PALETTE["sky"]),
        ("Median", "median", PALETTE["indigo"]),
        ("Upper quartile", "uq", PALETTE["teal"]),
    ]:
        fig.add_trace(
            go.Bar(
                name=name,
                x=df["category"],
                y=df[col],
                marker_color=color,
                hovertemplate="%{x}: £%{y:,.0f}/mo<extra>" + name + "</extra>",
            )
        )
    fig.update_layout(
        title={"text": title, "font": {"size": 14}},
        barmode="group",
        height=310,
        margin={"l": 10, "r": 10, "t": 38, "b": 10},
        yaxis={"tickprefix": "£", "tickformat": ",.0f", "gridcolor": "#E2E8F0"},
        legend={"orientation": "h", "y": -0.22},
    )
    return style_plotly(fig)


def show_error(err: Exception) -> None:
    st.error(f"⚠️ {err}")


def _run_fair_price_prediction(svc, postcode: str, ptype: str, tenure: str, new_build: bool,
                                prev_price: float, prev_date: str, asking: float) -> bool:
    profile = {
        "postcode": postcode,
        "property_type": ptype,
        "tenure": tenure,
        "new_build": new_build,
        "previous_price": float(prev_price) if prev_price else None,
        "previous_date": prev_date.strip() or None if prev_price else None,
        "asking_price": float(asking) if asking else None,
    }
    try:
        st.session_state["prediction"] = svc.predict(profile)
        st.session_state["profile"] = profile
        st.session_state["postcode"] = postcode
        st.session_state["ry_postcode"] = postcode
        return True
    except (ServiceError, ValueError) as err:
        show_error(err)
        return False


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def page_fair_price(svc) -> None:
    render_hero(
        "Conformal Valuation Engine",
        "Fair Price Band",
        "Registered HM Land Registry sales calibrated into honest 80% and 90% price intervals within 50 km of Charing Cross.",
        "linear-gradient(125deg, #312E81 0%, #4F46E5 50%, #0EA5E9 100%)",
    )

    st.markdown('<div class="fv-section-label">Quick-Try London Postcodes</div>', unsafe_allow_html=True)
    q_cols = st.columns(len(SAMPLE_PROPERTIES))
    for idx, sample in enumerate(SAMPLE_PROPERTIES):
        if q_cols[idx].button(sample["label"], key=f"fp_quick_{idx}", use_container_width=True):
            st.session_state["fp_postcode"] = sample["postcode"]
            st.session_state["fp_ptype"] = sample["ptype"]
            st.session_state["fp_tenure"] = sample["tenure"]
            st.session_state["fp_new_build"] = False
            st.session_state["fp_prev_price"] = 0
            st.session_state["fp_prev_date"] = ""
            st.session_state["fp_asking"] = 0
            _run_fair_price_prediction(
                svc, sample["postcode"], sample["ptype"], sample["tenure"], False, 0, "", 0
            )
            st.rerun()

    with st.form("fair_price"):
        c1, c2, c3, c4 = st.columns([1.4, 1.2, 1.0, 0.8])
        postcode = c1.text_input("Postcode", key="fp_postcode", placeholder="e.g. SW11 1AA")
        ptype = c2.selectbox("Property type", list(TYPE_LABELS), format_func=type_label, key="fp_ptype")
        tenure = c3.selectbox(
            "Tenure",
            ["F", "L"],
            format_func=lambda t: "Freehold" if t == "F" else "Leasehold",
            key="fp_tenure",
        )
        new_build = c4.checkbox("New build", key="fp_new_build")
        with st.expander("Optional: previous sale and asking price"):
            o1, o2, o3 = st.columns(3)
            prev_price = o1.number_input("Last sale price (£)", min_value=0, step=5_000, key="fp_prev_price")
            prev_date = o2.text_input("Last sale month (YYYY-MM)", placeholder="2019-06", key="fp_prev_date")
            asking = o3.number_input("Asking price (£) – quote check", min_value=0, step=5_000, key="fp_asking")

        b1, b2 = st.columns([3, 1])
        submitted = b1.form_submit_button("✨ Estimate fair price", type="primary", use_container_width=True)
        cleared = b2.form_submit_button("↺ Reset inputs", use_container_width=True)

    if cleared:
        st.session_state["_pending_fp_reset"] = True
        st.session_state.pop("prediction", None)
        st.session_state.pop("profile", None)
        st.rerun()

    if submitted:
        if not postcode.strip():
            st.warning("Please enter a postcode or click one of the quick-try buttons above.")
            return
        _run_fair_price_prediction(svc, postcode, ptype, tenure, new_build, prev_price, prev_date, asking)

    pred = st.session_state.get("prediction")
    if not pred:
        st.info("Enter a postcode inside the 50 km catchment around Charing Cross — or pick a quick-try postcode above — to see the fair value band.")
        return
    profile = st.session_state["profile"]

    head_l, head_r = st.columns([2.2, 1])
    head_l.subheader(f"{type_label(profile['property_type'])} in {pred['postcode']} · {pred['lad_name']}")
    if head_r.button("💷 Check Rent & Yield for this postcode →", key="fp_to_rent", use_container_width=True):
        st.session_state["postcode"] = pred["postcode"]
        st.session_state["ry_postcode"] = pred["postcode"]
        st.session_state["ry_ptype"] = profile["property_type"]
        go_to_page("Rent & yield")
        st.rerun()

    k1, k2, k3 = st.columns(3)
    render_kpi_card(
        k1,
        "Fair Value (Point Estimate)",
        money(pred["point"]),
        f"Market level as of {pred['valuation_month']}",
        PALETTE["indigo"],
    )
    render_kpi_card(
        k2,
        "80% Conformal Band",
        f"{money(pred['lo80'])} – {money(pred['hi80'])}",
        "~8 in 10 comparable sales land inside",
        PALETTE["teal"],
    )
    render_kpi_card(
        k3,
        "90% Conformal Band",
        f"{money(pred['lo90'])} – {money(pred['hi90'])}",
        "~9 in 10 comparable sales land inside",
        PALETTE["sky"],
    )

    st.write("")
    st.plotly_chart(range_chart(pred, profile.get("asking_price")))

    qc = pred.get("quote_check")
    if qc:
        box = st.success if qc["position"].startswith("within") else st.warning
        box(
            f"**Quote check:** asking price is {qc['vs_point_pct']:+.1f}% vs our point estimate — "
            f"{qc['position']}. {qc['message']}"
        )
    for w in pred.get("warnings", []):
        st.warning(w)

    left, right = st.columns([1, 1])
    with left:
        st.markdown("**What drives this estimate**")
        if pred.get("drivers"):
            st.plotly_chart(drivers_chart(pred["drivers"]))
            st.caption(
                "Effects from TreeSHAP on the log-price model: how much each factor pushes this "
                "estimate up or down versus a typical property. Approximate, not additive in £."
            )
        else:
            st.caption("Explanations are available for the gradient-boosted model only.")
    with right:
        st.markdown("**Recent sales in the same postcode sector**")
        comps = pd.DataFrame(pred.get("comparables", []))
        if comps.empty:
            st.caption("No recent sales in this sector.")
        else:
            display_comps = comps.copy()
            display_comps["price"] = display_comps["price"].map(money)
            display_comps["new_build"] = display_comps["new_build"].map({True: "Yes", False: ""})
            st.dataframe(
                display_comps[["date", "price", "street", "property_type", "tenure", "new_build"]],
                hide_index=True,
            )
            st.download_button(
                "📥 Download comparables (CSV)",
                data=comps.to_csv(index=False).encode("utf-8"),
                file_name=f"comparables_{pred['postcode'].replace(' ', '_')}.csv",
                mime="text/csv",
                key="fp_dl_comps",
            )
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
    return {
        "low": rent_row["lq"] * 12 / pred["hi80"] if rent_row.get("lq") else None,
        "mid": rent_row["median"] * 12 / pred["point"] if rent_row.get("median") else None,
        "high": rent_row["uq"] * 12 / pred["lo80"] if rent_row.get("uq") else None,
    }


def rent_frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows).rename(
        columns={"category": "Category", "lq": "Lower quartile", "median": "Median", "uq": "Upper quartile"}
    )
    for c in ["Lower quartile", "Median", "Upper quartile"]:
        df[c] = df[c].map(lambda v: "–" if v is None or pd.isna(v) else f"£{v:,.0f}")
    return df


def page_rent_yield(svc) -> None:
    render_hero(
        "ONS Rental Benchmark",
        "Rent Range & Gross Yield",
        "Borough-level monthly rent quartiles paired with fair-value price bands to gauge gross rental yield.",
        "linear-gradient(125deg, #065F46 0%, #0D9488 52%, #0EA5E9 100%)",
    )

    st.markdown('<div class="fv-section-label">Quick-Pick Borough Postcodes</div>', unsafe_allow_html=True)
    ry_cols = st.columns(4)
    for idx, sample in enumerate(SAMPLE_PROPERTIES[:4]):
        if ry_cols[idx].button(sample["label"], key=f"ry_quick_{idx}", use_container_width=True):
            st.session_state["ry_postcode"] = sample["postcode"]
            st.session_state["postcode"] = sample["postcode"]
            st.rerun()

    with st.form("rent_lookup"):
        c_in, c_btn = st.columns([3, 1])
        postcode = c_in.text_input("Postcode", key="ry_postcode", placeholder="e.g. CR0 1AA")
        c_btn.write("")
        c_btn.write("")
        lookup = c_btn.form_submit_button("🔍 Check rents & yield", type="primary", use_container_width=True)

    if lookup:
        st.session_state["postcode"] = postcode

    if not postcode.strip():
        st.info("Enter a postcode or click a quick-pick borough button above to view monthly rents and yield.")
        return
    try:
        rent = svc.rent(postcode=postcode)
    except (ServiceError, ValueError) as err:
        show_error(err)
        return

    h_l, h_r = st.columns([2.2, 1])
    h_l.subheader(f"Monthly rents in {rent['lad_name']}")
    if h_r.button("🏠 Estimate Fair Price here →", key="ry_to_fp", use_container_width=True):
        st.session_state["fp_postcode"] = postcode
        st.session_state["postcode"] = postcode
        go_to_page("Fair price")
        st.rerun()

    ch1, ch2 = st.columns(2)
    ch1.plotly_chart(rent_comparison_chart(rent["by_bedroom"], "Monthly rent by bedrooms"))
    ch2.plotly_chart(rent_comparison_chart(rent["by_type"], "Monthly rent by property type"))

    c1, c2 = st.columns(2)
    c1.markdown("**By bedrooms**")
    c1.dataframe(rent_frame(rent["by_bedroom"]), hide_index=True)
    c2.markdown("**By property type**")
    c2.dataframe(rent_frame(rent["by_type"]), hide_index=True)

    combined_rent = pd.concat(
        [
            pd.DataFrame(rent["by_bedroom"]).assign(group="By bedroom"),
            pd.DataFrame(rent["by_type"]).assign(group="By property type"),
        ],
        ignore_index=True,
    )
    st.download_button(
        "📥 Download rent quartiles (CSV)",
        data=combined_rent.to_csv(index=False).encode("utf-8"),
        file_name=f"rents_{rent['lad']}.csv",
        mime="text/csv",
        key="ry_dl_rents",
    )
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
        ptype = st.selectbox("Property type", list(TYPE_LABELS), format_func=type_label, key="ry_ptype")
        try:
            district = svc.locate(postcode)[0]["district"]
            sc = svc.scorecard(district, ptype)
        except (ServiceError, ValueError, KeyError) as err:
            show_error(err)
            return
        y = {"low": sc.get("yield_low"), "mid": sc.get("yield_mid"), "high": sc.get("yield_high")}
        st.caption(
            f"Using the typical fair price of a {type_label(ptype).lower()} in {district} "
            f"({money(sc.get('price_mid'))})."
        )
    m1, m2, m3 = st.columns(3)
    render_kpi_card(m1, "Low Yield", pct(y["low"]), "Lower-quartile rent / upper 80% price", PALETTE["amber"])
    render_kpi_card(m2, "Middle Yield", pct(y["mid"]), "Median rent / fair value point", PALETTE["teal"])
    render_kpi_card(m3, "High Yield", pct(y["high"]), "Upper-quartile rent / lower 80% price", PALETTE["emerald"])
    st.write("")
    st.warning(
        "**Gross yield, before costs**: excludes letting fees, maintenance, service charge, ground rent, "
        "voids, insurance, tax and mortgage interest. Net yields are typically 1–3 points lower."
    )


def options_frame(options: list[dict]) -> pd.DataFrame:
    rows = []
    for o in options:
        rows.append(
            {
                "Rank": o["rank"],
                "District": o["district"],
                "Borough": o["lad_name"],
                "Type": type_label(o["property_type"]),
                "Fair price": money(o["price_mid"]),
                "80% band": f"{money(o['lo80'])} – {money(o['hi80'])}",
                "Gross yield": f"{pct(o['yield_low'])} – {pct(o['yield_high'])}",
                "5y growth / yr": pct(o.get("appreciation")),
                "Volatility": pct(o.get("volatility")),
                "IMD decile": "–" if o.get("imd_decile") is None else f"{o['imd_decile']:.1f}",
                "Score": round(o["total_score"], 3),
                "Robustness": pct(o.get("robustness"), 0),
                "Pareto": "✓" if o.get("pareto") else "",
            }
        )
    return pd.DataFrame(rows)


def contributions_chart(options: list[dict]) -> go.Figure:
    long = []
    for o in options:
        label = f"#{o['rank']} {o['district']} {o['property_type']}"
        for key, val in (o.get("contributions") or {}).items():
            long.append({"option": label, "criterion": CRITERIA.get(key, key), "contribution": val})
    df = pd.DataFrame(long)
    fig = px.bar(
        df,
        x="option",
        y="contribution",
        color="criterion",
        barmode="stack",
        color_discrete_map={
            "Appreciation": PALETTE["indigo"],
            "Rental yield": PALETTE["emerald"],
            "Neighbourhood": PALETTE["sky"],
            "Stability": PALETTE["amber"],
        },
        labels={"contribution": "Weighted score", "option": ""},
    )
    fig.update_layout(height=360, margin={"l": 10, "r": 10, "t": 10, "b": 10}, legend={"orientation": "h"})
    return style_plotly(fig)


def options_map(options: list[dict]) -> go.Figure | None:
    df = pd.DataFrame(options).dropna(subset=["lat", "lon"])
    if df.empty:
        return None
    df["type"] = df["property_type"].map(type_label)
    df["label"] = df["district"] + " · " + df["type"]
    fig = px.scatter_map(
        df,
        lat="lat",
        lon="lon",
        size="total_score",
        color="type",
        color_discrete_sequence=[PALETTE["indigo"], PALETTE["teal"], PALETTE["amber"], PALETTE["rose"]],
        hover_name="label",
        hover_data={
            "price_mid": ":,.0f",
            "yield_mid": ":.2%",
            "rank": True,
            "lat": False,
            "lon": False,
            "total_score": ":.3f",
        },
        zoom=8,
        height=430,
        map_style="open-street-map",
        size_max=22,
    )
    fig.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0}, legend={"orientation": "h"})
    return style_plotly(fig)


def page_optimizer(svc) -> None:
    render_hero(
        "Multi-Criteria Decision Support",
        "Investment Optimizer",
        "Rank London postcode districts × property types under your budget using appreciation, yield, neighbourhood quality, and stability.",
        "linear-gradient(125deg, #4C1D95 0%, #6D28D9 48%, #EC4899 100%)",
    )

    st.markdown('<div class="fv-section-label">Strategy Presets</div>', unsafe_allow_html=True)
    p_cols = st.columns(len(OPT_PRESETS))
    for idx, (pkey, (plabel, pweights)) in enumerate(OPT_PRESETS.items()):
        if p_cols[idx].button(plabel, key=f"opt_preset_{pkey}", use_container_width=True):
            st.session_state["opt_w_app"] = pweights["appreciation"]
            st.session_state["opt_w_yld"] = pweights["yield"]
            st.session_state["opt_w_nbr"] = pweights["neighbourhood"]
            st.session_state["opt_w_stb"] = pweights["stability"]
            st.toast(f"Applied preset: {plabel}")
            st.rerun()

    with st.form("optimizer"):
        c1, c2, c3 = st.columns(3)
        budget = c1.number_input(
            "Budget (£)", min_value=50_000, max_value=10_000_000, step=25_000, key="opt_budget"
        )
        types = c2.multiselect("Property types", list(TYPE_LABELS), format_func=type_label, key="opt_types")
        max_dist = c3.slider("Max distance from Charing Cross (km)", 5, 50, key="opt_max_dist")
        st.markdown("**How much do you care about…** (0 = ignore)")
        w1, w2, w3, w4 = st.columns(4)
        weights = {
            "appreciation": w1.slider("Appreciation", 0.0, 5.0, step=0.5, key="opt_w_app"),
            "yield": w2.slider("Rental yield", 0.0, 5.0, step=0.5, key="opt_w_yld"),
            "neighbourhood": w3.slider("Neighbourhood", 0.0, 5.0, step=0.5, key="opt_w_nbr"),
            "stability": w4.slider("Stability (low volatility)", 0.0, 5.0, step=0.5, key="opt_w_stb"),
        }
        d1, d2, d3 = st.columns(3)
        min_decile = d1.slider("Minimum deprivation decile (1 = most deprived)", 1, 10, key="opt_min_decile")
        conservative = d2.toggle("Conservative: top of 80% band must fit budget", key="opt_conservative")
        n_results = d3.slider("Number of options", 3, 25, key="opt_n_results")
        with st.expander("Portfolio mode (pick several options under one total budget)"):
            p1, p2, p3 = st.columns(3)
            use_portfolio = p1.checkbox("Build a portfolio", key="opt_use_portfolio")
            portfolio_budget = p1.number_input("Total budget (£)", min_value=100_000, step=50_000, key="opt_port_budget")
            portfolio_size = p2.slider("Max number of properties", 2, 6, key="opt_port_size")
            max_per_lad = p3.slider("Max per borough", 1, 3, key="opt_max_lad")
        run = st.form_submit_button("🎯 Find best-value options", type="primary", use_container_width=True)

    if run:
        if not types:
            st.warning("Pick at least one property type.")
            return
        if sum(weights.values()) == 0:
            st.warning("Give at least one criterion a weight above zero.")
            return
        request = {
            "budget": float(budget),
            "property_types": types,
            "weights": weights,
            "max_distance_km": float(max_dist),
            "min_imd_decile": float(min_decile) if min_decile > 1 else None,
            "conservative": conservative,
            "n_results": int(n_results),
            "min_sales": 10,
            "portfolio_budget": float(portfolio_budget) if use_portfolio else None,
            "portfolio_size": int(portfolio_size),
            "max_per_lad": int(max_per_lad),
        }
        try:
            st.session_state["opt_result"] = svc.optimize(request)
        except (ServiceError, ValueError) as err:
            show_error(err)
            return

    res = st.session_state.get("opt_result")
    if not res:
        st.info("Set your budget and priorities (or pick a strategy preset above), then press **Find best-value options**.")
        return
    options = res.get("options", [])
    if not options:
        st.warning(
            "Nothing fits. Try a higher budget, more property types, a larger radius, "
            "or switch off conservative mode."
        )
        return

    top_opt = options[0]
    best_yield = max((o.get("yield_mid") or 0) for o in options)
    lowest_price = min(o["price_mid"] for o in options)

    k1, k2, k3, k4 = st.columns(4)
    render_kpi_card(k1, "Feasible Options", str(res.get("n_feasible", 0)), f"Showing top {len(options)}", PALETTE["violet"])
    render_kpi_card(
        k2,
        "Top Ranked Option",
        f"{top_opt['district']} ({top_opt['property_type']})",
        f"Score {top_opt['total_score']:.3f} · {top_opt['lad_name']}",
        PALETTE["indigo"],
    )
    render_kpi_card(k3, "Best Mid Yield", pct(best_yield), "Across shortlisted options", PALETTE["emerald"])
    render_kpi_card(k4, "Lowest Fair Price", money(lowest_price), "Within your budget filter", PALETTE["sky"])
    st.write("")

    opt_df = options_frame(options)
    st.dataframe(opt_df, hide_index=True)

    act1, act2 = st.columns([1, 1.3])
    act1.download_button(
        "📥 Download ranked options (CSV)",
        data=opt_df.to_csv(index=False).encode("utf-8"),
        file_name="fairvalue_ranked_options.csv",
        mime="text/csv",
        key="opt_dl_csv",
    )
    if act2.button(
        f"🗺️ Explore top borough ({top_opt['lad_name']}) →",
        key="opt_to_area",
        use_container_width=True,
    ):
        st.session_state["ae_borough"] = top_opt["lad_name"]
        st.session_state["ae_ptype"] = top_opt["property_type"]
        go_to_page("Area explorer")
        st.rerun()

    st.caption(
        "**Robustness** = share of 200 small random changes to your weights in which the option stays in "
        "the top list. **Pareto ✓** = no other option is better on every criterion at once."
    )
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
            port_df = options_frame(chosen)
            st.dataframe(port_df, hide_index=True)
            st.download_button(
                "📥 Download portfolio (CSV)",
                data=port_df.to_csv(index=False).encode("utf-8"),
                file_name="fairvalue_portfolio.csv",
                mime="text/csv",
                key="opt_dl_portfolio",
            )
        st.markdown(
            f"Total price **{money(port.get('total_price'))}** · total score "
            f"**{port.get('total_score', 0):.3f}** · solver: {port.get('status', '–')}"
        )

    st.subheader("Check before you decide")
    for item in res.get("check_before_you_decide", []):
        st.markdown(f"- {item}")
    if res.get("caveats"):
        with st.expander("Caveats"):
            for c in res["caveats"]:
                st.markdown(f"- {c}")


def page_area_explorer(svc) -> None:
    render_hero(
        "Borough & District Intelligence",
        "Area Explorer",
        "Inspect historical local price indices, 5-year appreciation, volatility, and postcode-district fair prices.",
        "linear-gradient(125deg, #0369A1 0%, #0EA5E9 48%, #4F46E5 100%)",
    )

    sc = svc.scorecard_df
    boroughs = sorted(sc["lad_name"].dropna().unique())
    c1, c2, c3 = st.columns([1.4, 1.0, 1.1])
    borough = c1.selectbox("Borough / local authority", boroughs, key="ae_borough")
    ptype = c2.selectbox("Property type", list(TYPE_LABELS), format_func=type_label, key="ae_ptype")
    c3.write("")
    c3.write("")
    estimate_sample = c3.button("🏠 Estimate sample home here →", key="ae_to_fp", use_container_width=True)

    rows = sc[(sc["lad_name"] == borough) & (sc["property_type"] == ptype)]
    if rows.empty:
        st.info("No scorecard rows for this combination.")
        return

    if estimate_sample:
        geo_match = svc.geo[svc.geo["lad_name"] == borough]
        if not geo_match.empty:
            sample_pc = str(geo_match.index[0])
            tenure = "L" if ptype == "F" else "F"
            st.session_state["fp_postcode"] = sample_pc
            st.session_state["fp_ptype"] = ptype
            st.session_state["fp_tenure"] = tenure
            st.session_state["fp_new_build"] = False
            st.session_state["fp_prev_price"] = 0
            st.session_state["fp_prev_date"] = ""
            st.session_state["fp_asking"] = 0
            _run_fair_price_prediction(svc, sample_pc, ptype, tenure, False, 0, "", 0)
            go_to_page("Fair price")
            st.rerun()
        else:
            st.warning(f"No sample postcode found for {borough}.")

    lad = rows["lad"].iat[0]
    m1, m2, m3 = st.columns(3)
    render_kpi_card(
        m1, "Appreciation (5y / yr)", pct(rows["appreciation"].iat[0]), f"{borough} · {type_label(ptype)}", PALETTE["emerald"]
    )
    render_kpi_card(
        m2, "Volatility (Annual SD)", pct(rows["volatility"].iat[0]), "Year-on-year return spread", PALETTE["amber"]
    )
    render_kpi_card(
        m3, "Last 12 Months", pct(rows["growth_1y"].iat[0]), "Trailing annual index change", PALETTE["indigo"]
    )
    st.write("")

    series = svc.index_series(lad, ptype)
    if len(series):
        fig = px.area(
            series,
            x="month",
            y="index",
            labels={"index": "Index (first month = 100)", "month": ""},
            color_discrete_sequence=[PALETTE["indigo"]],
        )
        fig.update_traces(line={"width": 2.6}, fillcolor="rgba(79, 70, 229, 0.14)")
        fig.update_layout(
            height=350,
            margin={"l": 10, "r": 10, "t": 10, "b": 10},
            xaxis={"gridcolor": "#E2E8F0"},
            yaxis={"gridcolor": "#E2E8F0"},
        )
        st.plotly_chart(style_plotly(fig))
        st.caption(
            "Local price index built only from past registered sales (trailing median, shrunk towards "
            "the borough level). Historical description, not a forecast."
        )

    st.markdown(f"**Postcode districts in {borough}**")
    table = rows.sort_values("price_mid")[
        ["district", "price_mid", "lo80", "hi80", "yield_mid", "imd_decile", "n_sales_12m"]
    ].copy()
    table = table.rename(
        columns={
            "district": "District",
            "price_mid": "Typical fair price",
            "lo80": "80% low",
            "hi80": "80% high",
            "yield_mid": "Gross yield",
            "imd_decile": "IMD decile",
            "n_sales_12m": "Sales (12m)",
        }
    )
    for c in ["Typical fair price", "80% low", "80% high"]:
        table[c] = table[c].map(money)
    table["Gross yield"] = table["Gross yield"].map(pct)
    st.dataframe(table, hide_index=True)
    st.download_button(
        "📥 Download district table (CSV)",
        data=table.to_csv(index=False).encode("utf-8"),
        file_name=f"districts_{borough.replace(' ', '_')}_{ptype}.csv",
        mime="text/csv",
        key="ae_dl_csv",
    )


def page_about(svc) -> None:
    render_hero(
        "Open Public Data · Transparent AI",
        "About fairvalue",
        "Data-centric AI for fair property prices, area rents, and budget-constrained investment decisions within 50 km of central London.",
        "linear-gradient(125deg, #1E1B4B 0%, #4F46E5 50%, #F43F5E 100%)",
    )

    st.error(f"**Not financial advice.** {DISCLAIMER}")

    j1, j2 = st.columns(2)
    if j1.button("🏠 Try Fair Price Estimator →", type="primary", key="ab_to_fp", use_container_width=True):
        go_to_page("Fair price")
        st.rerun()
    if j2.button("🎯 Launch Investment Optimizer →", key="ab_to_opt", use_container_width=True):
        go_to_page("Investment optimizer")
        st.rerun()

    st.subheader("Sustainable Development Goals")
    s1, s2, s3 = st.columns(3)
    sdgs = [
        (
            s1,
            "SDG 8 · Decent Work & Growth",
            "#FEF3C7",
            "#92400E",
            PALETTE["amber"],
            "Clearer, free price and yield estimates help households and small investors bargain on equal terms.",
        ),
        (
            s2,
            "SDG 9 · Industry & Innovation",
            "#E0E7FF",
            "#3730A3",
            PALETTE["indigo"],
            "An open, reproducible, provenance-logged AI pipeline built on public registries anyone can audit.",
        ),
        (
            s3,
            "SDG 11 · Sustainable Cities",
            "#D1FAE5",
            "#065F46",
            PALETTE["emerald"],
            "Catchment-wide transparency across London's commuter belt with neighbourhood context alongside price.",
        ),
    ]
    for col, tag, bg, fg, accent, body in sdgs:
        col.markdown(
            f"""
            <div class="fv-sdg-card" style="border-top: 4px solid {accent};">
                <div class="fv-sdg-tag" style="background: {bg}; color: {fg};">{html.escape(tag)}</div>
                <div class="fv-kpi-sub" style="font-size: 0.9rem; color: #1E293B;">{html.escape(body)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    meta = svc.meta
    metrics = meta.get("metrics", {})
    if metrics:
        st.write("")
        st.subheader("How accurate is it? (out-of-time test period)")
        c = st.columns(5)
        render_kpi_card(c[0], "Median Error", pct(metrics.get("mdape")), "MdAPE on unseen sales", PALETTE["rose"])
        render_kpi_card(c[1], "Within ±10%", pct(metrics.get("within_10"), 0), "Point estimate accuracy", PALETTE["indigo"])
        render_kpi_card(c[2], "Within ±20%", pct(metrics.get("within_20"), 0), "Point estimate accuracy", PALETTE["sky"])
        render_kpi_card(c[3], "80% Coverage", pct(metrics.get("coverage_80"), 0), "Target: 80%", PALETTE["teal"])
        render_kpi_card(c[4], "90% Coverage", pct(metrics.get("coverage_90"), 0), "Target: 90%", PALETTE["emerald"])
        st.caption(
            f"Data to {meta.get('data_end', '–')}; market level {meta.get('serving_month', '–')}; "
            f"trained on {(meta.get('n_train') or meta.get('n_train_production', 0)):,} sales."
        )

    st.subheader("Known limitations")
    epc = meta.get("epc_used", False)
    st.markdown(
        "- No **lease length** in the open data (matters a lot for flats).\n"
        "- Rents are **area-level** (borough), not quality-adjusted; yields are **gross**.\n"
        + (
            "- Floor area comes from **EPC** records matched by address; unmatched homes rely on location only.\n"
            if epc
            else "- This build has **no EPC floor area**, so size and condition are unknown to the model.\n"
        )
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
    inject_theme_css()
    try:
        svc = load_service(ARTIFACTS)
    except FileNotFoundError:
        st.error(
            f"No trained artifacts found in `{ARTIFACTS}`. Run `make demo` (synthetic) or `make all` "
            "(real data) first, or set FAIRVALUE_ARTIFACTS."
        )
        st.stop()

    init_state(svc)

    st.sidebar.markdown("## 🏠 fairvalue")
    st.sidebar.caption("London 50 km Catchment · Fair Price, Yield & Portfolio Intelligence")
    page = st.sidebar.radio(
        "Navigation",
        PAGES,
        key="nav_radio",
        format_func=lambda p: f"{PAGE_ICONS.get(p, '')}  {p}",
        label_visibility="collapsed",
    )
    st.sidebar.divider()
    meta = svc.meta
    st.sidebar.caption(
        f"**Model cut:** {meta.get('data_end', '–')}  \n"
        f"**Serving month:** {meta.get('serving_month', '–')}"
    )
    if st.sidebar.button("🧹 Clear saved results", key="sidebar_reset", use_container_width=True):
        for k in ("prediction", "profile", "opt_result"):
            st.session_state.pop(k, None)
        st.toast("Cleared saved predictions and optimizer results.")
        st.rerun()
    st.sidebar.divider()
    st.sidebar.caption(DISCLAIMER)

    {
        "Fair price": page_fair_price,
        "Rent & yield": page_rent_yield,
        "Investment optimizer": page_optimizer,
        "Area explorer": page_area_explorer,
        "About": page_about,
    }[page](svc)


main()
