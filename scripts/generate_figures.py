"""Generate extended Matplotlib and Seaborn analysis figures from real fairvalue artifacts and reports.

Outputs are written to `reports/figures/` alongside the core figures `01_`..`06_`:
  - 07_data_funnel_and_conformal_calibration.png
  - 08_ablation_ci_forest_and_window_scaling.png
  - 09_catchment_spatial_market_and_yield_frontier.png
  - 10_area_index_historical_trajectories.png
  - 11_borough_calibration_and_feature_families.png

Run from the repository root:
  python scripts/generate_figures.py
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import lightgbm as lgb
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
ARTIFACTS = ROOT / "artifacts"
FIGURES = REPORTS / "figures"

TYPE_NAMES = {"D": "Detached", "S": "Semi-detached", "T": "Terraced", "F": "Flat"}
TYPE_COLORS = {"D": "#7C3AED", "S": "#0EA5E9", "T": "#10B981", "F": "#F59E0B"}

PALETTE = {
    "navy": "#1E3A5F",
    "blue": "#2563EB",
    "sky": "#0EA5E9",
    "teal": "#0D9488",
    "green": "#15803D",
    "amber": "#D97706",
    "red": "#DC2626",
    "slate": "#475569",
    "muted": "#94A3B8",
    "bg": "#FAFAFB",
}


def setup_style() -> None:
    sns.set_theme(style="whitegrid", context="notebook")
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": PALETTE["bg"],
        "axes.edgecolor": "#CBD5E1",
        "axes.titleweight": "bold",
        "axes.titlesize": 12.5,
        "axes.labelsize": 10.5,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "grid.color": "#E2E8F0",
        "grid.linestyle": "--",
        "grid.linewidth": 0.7,
        "legend.framealpha": 0.94,
        "legend.edgecolor": "#CBD5E1",
        "font.sans-serif": ["DejaVu Sans", "Segoe UI", "Arial"],
    })


def save_fig(fig: plt.Figure, filename: str) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    out = FIGURES / filename
    fig.savefig(out, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Wrote {out.relative_to(ROOT)}")


def fig_07_provenance_and_conformal() -> None:
    prov = json.loads((REPORTS / "provenance.json").read_text(encoding="utf-8"))
    model_meta = json.loads((ARTIFACTS / "model" / "model_meta.json").read_text(encoding="utf-8"))

    # Left: Provenance attrition funnel
    reasons_map = {
        "outside_load_ring_or_non_england_postcode": "Outside 70 km ring / non-England",
        "outside_training_ring": "50-70 km outer ring (history only)",
        "ppd_category_not_selected": "PPD Category B (non-standard)",
        "property_type_other": "Property type 'O' (non-residential)",
        "robust_outlier_mad_z>4.0": "Robust MAD outlier (|z| > 4.0)",
        "missing_postcode": "Missing postcode",
        "outside_data_window_or_bad_date": "Outside window / incomplete Aug 2026",
        "duplicate_sale": "Duplicate transaction",
        "price_outside_hard_limits": "Price < £10k or > £20M",
    }
    drops = [d for d in prov["drops"] if d["rows"] > 0]
    drops_sorted = sorted(drops, key=lambda d: d["rows"], reverse=True)

    labels = ["Raw HMLR PPD\n(1995-2026)"] + [reasons_map.get(d["reason"], d["reason"]) for d in drops_sorted] + [
        "Clean Kept History\n(inside 50 km)"
    ]
    values = [prov["rows_in"] / 1e6] + [d["rows"] / 1e6 for d in drops_sorted] + [prov["rows_out"] / 1e6]
    colors = [PALETTE["navy"]] + [PALETTE["amber"] if "ring" in d["reason"] else PALETTE["red"] for d in drops_sorted] + [
        PALETTE["teal"]
    ]

    fig = plt.figure(figsize=(15.5, 6.8))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.15, 1.0], wspace=0.30)

    ax1 = fig.add_subplot(gs[0, 0])
    y_pos = np.arange(len(labels))
    bars = ax1.barh(y_pos, values, color=colors, edgecolor="white", linewidth=0.8, height=0.72)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(labels)
    ax1.invert_yaxis()
    ax1.set_xscale("log")
    ax1.set_xlim(1e-3, 120)
    ax1.set_xlabel("Row Count (Millions, log scale)")
    ax1.set_title("Provenance Funnel: 31.79M Raw Rows to 6.26M Clean Sales")

    raw_total = prov["rows_in"]
    raw_counts = [prov["rows_in"]] + [d["rows"] for d in drops_sorted] + [prov["rows_out"]]
    for bar, cnt in zip(bars, raw_counts, strict=True):
        pct = cnt / raw_total * 100
        if cnt >= 1_000_000:
            txt = f"{cnt / 1e6:.2f}M ({pct:.1f}%)"
        else:
            txt = f"{cnt / 1e3:.1f}k ({pct:.2f}%)"
        ax1.text(bar.get_width() * 1.15, bar.get_y() + bar.get_height() / 2, txt, va="center", fontsize=8.8, color="#1E293B")

    # Right: Normalized Conformal Calibration (top = group quantiles, bottom = scale booster gain)
    gs_right = gs[0, 1].subgridspec(2, 1, height_ratios=[1.0, 1.15], hspace=0.42)
    ax2 = fig.add_subplot(gs_right[0, 0])
    ax3 = fig.add_subplot(gs_right[1, 0])

    conf = model_meta["conformal"]
    groups = sorted(conf["group_q"]["0.8"].keys())
    pretty_grp = [f"{g.split('|')[0]} · {'Repeat' if g.split('|')[1] == '1' else 'First'}" for g in groups]
    q80 = [conf["group_q"]["0.8"][g] for g in groups]
    q90 = [conf["group_q"]["0.9"][g] for g in groups]

    gx = np.arange(len(groups))
    w = 0.36
    ax2.bar(gx - w / 2, q80, width=w, color=PALETTE["blue"], label="Normalized q80")
    ax2.bar(gx + w / 2, q90, width=w, color=PALETTE["teal"], label="Normalized q90")
    ax2.axhline(conf["global_q"]["0.8"], color=PALETTE["blue"], linestyle=":", linewidth=1.2, alpha=0.8)
    ax2.axhline(conf["global_q"]["0.9"], color=PALETTE["teal"], linestyle=":", linewidth=1.2, alpha=0.8)
    ax2.set_xticks(gx)
    ax2.set_xticklabels(pretty_grp, rotation=22, ha="right", fontsize=8.8)
    ax2.set_ylabel("Normalized Quantile q")
    ax2.set_ylim(0, 4.7)
    ax2.set_title("Normalized Conformal Quantiles (Type × Repeat Sale)")
    ax2.legend(loc="upper right", ncol=2, fontsize=8.5)

    sb = lgb.Booster(model_str=conf["scale_model_str"])
    simp = pd.Series(sb.feature_importance("gain"), index=conf["scale_features"])
    simp = (simp / simp.sum() * 100).sort_values(ascending=True).tail(10)
    scale_colors = [PALETTE["navy"] if v >= 8 else PALETTE["sky"] for v in simp.values]
    bars3 = ax3.barh(simp.index, simp.values, color=scale_colors, height=0.68)
    ax3.set_xlim(0, simp.max() * 1.18)
    ax3.set_xlabel("Share of Residual-Scale Booster Gain (%)")
    ax3.set_title("What Drives Adaptive Uncertainty σ(x)? (Top 10 Scale Features)")
    for b in bars3:
        ax3.text(b.get_width() + 0.6, b.get_y() + b.get_height() / 2, f"{b.get_width():.1f}%", va="center", fontsize=8.5)

    save_fig(fig, "07_data_funnel_and_conformal_calibration.png")


def fig_08_ablation_ci_and_window() -> None:
    ab = json.loads((REPORTS / "ablation_summary.json").read_text(encoding="utf-8"))
    ref_mdape = ab["reference"]["metrics"]["mdape"] * 100

    rows = []
    for g in ab["ablations"]:
        if g["key"] in ("3", "4"):
            continue
        for v in g["variants"]:
            delta = (v["metrics"]["mdape"] * 100) - ref_mdape
            ci_lo = v["delta_ci"][0] * 100
            ci_hi = v["delta_ci"][1] * 100
            if abs(delta) < 1e-6 and abs(ci_lo) < 1e-6 and abs(ci_hi) < 1e-6 and "reference" in v["label"].lower():
                continue
            if g["key"] == "M" and "Area median" in v["label"]:
                # Plot Area median in text annotation or keep full list excluding extreme +8.05 outlier?
                # Better: keep all except Area median (+8.05 pp) OR show broken/annotated, wait: let's keep Ridge (+2.53) and note Area median!
                continue
            rows.append({
                "label": f"[{g['key']}] {v['label']}",
                "kind": g["kind"],
                "delta": delta,
                "ci_lo": ci_lo,
                "ci_hi": ci_hi,
                "n_train": v["n_train"],
                "seconds": v["seconds"],
                "mdape": v["metrics"]["mdape"] * 100,
            })

    df = pd.DataFrame(rows).sort_values("delta", ascending=True).reset_index(drop=True)

    fig = plt.figure(figsize=(15.8, 7.4))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.25, 0.95], wspace=0.28)
    ax1 = fig.add_subplot(gs[0, 0])

    kind_color = {"data": PALETTE["blue"], "model": PALETTE["red"], "ladder": PALETTE["amber"]}
    y = np.arange(len(df))
    ax1.axvline(0.0, color="#0F172A", linestyle="--", linewidth=1.2, zorder=1)
    for i, r in df.iterrows():
        c = kind_color.get(r["kind"], PALETTE["slate"])
        xerr = [[max(0.0, r["delta"] - r["ci_lo"])], [max(0.0, r["ci_hi"] - r["delta"])]]
        ax1.errorbar(
            r["delta"],
            i,
            xerr=xerr,
            fmt="o",
            color=c,
            ecolor=c,
            elinewidth=2.0,
            capsize=3.5,
            markersize=6.5,
            zorder=3,
        )
        sign = "+" if r["delta"] > 0 else ""
        ha = "left" if r["delta"] >= 0 else "right"
        ax1.text(r["ci_hi"] + 0.08 if r["delta"] >= 0 else r["ci_lo"] - 0.08, i, f"{sign}{r['delta']:.2f} pp", va="center", ha=ha, fontsize=8.5, color="#1E293B")

    ax1.set_yticks(y)
    ax1.set_yticklabels(df["label"], fontsize=8.9)
    ax1.set_xlim(-0.65, 3.85)
    ax1.set_xlabel("Change in Test MdAPE vs Reference 9.30% (pp, 95% Paired-Bootstrap CI)")
    ax1.set_title("Ablation Forest Plot: Data Decisions vs Model Choice\n(Note: Area Median baseline is +8.05 pp, off-scale)")

    handles = [
        plt.Line2D([0], [0], marker="o", color=PALETTE["blue"], linestyle="", markersize=7, label="Data decision"),
        plt.Line2D([0], [0], marker="o", color=PALETTE["red"], linestyle="", markersize=7, label="Model family swap"),
        plt.Line2D([0], [0], marker="o", color=PALETTE["amber"], linestyle="", markersize=7, label="Modelling ladder"),
    ]
    ax1.legend(handles=handles, loc="lower right", fontsize=9)

    # Right: Training window scaling curve (Group 6)
    ax2 = fig.add_subplot(gs[0, 1])
    g6 = next(g for g in ab["ablations"] if g["key"] == "6")
    win_order = ["3 years", "5 years", "10 years", "Since 2010, ~15 years (reference)", "Since 1995, ~30 years"]
    short_win = {"3 years": "3 yr\n(2022+)", "5 years": "5 yr\n(2020+)", "10 years": "10 yr\n(2015+)", "Since 2010, ~15 years (reference)": "15 yr\n(2010+ ref)", "Since 1995, ~30 years": "30 yr\n(1995+)"}
    w_rows = []
    for lbl in win_order:
        v = next(x for x in g6["variants"] if x["label"] == lbl)
        w_rows.append({
            "win": short_win[lbl],
            "mdape": v["metrics"]["mdape"] * 100,
            "n_m": v["n_train"] / 1e6,
            "sec": v["seconds"],
        })
    wdf = pd.DataFrame(w_rows)
    wx = np.arange(len(wdf))

    l1 = ax2.plot(wx, wdf["mdape"], marker="o", linewidth=2.4, markersize=8, color=PALETTE["blue"], label="Test MdAPE (%) [left]", zorder=4)
    for idx_w, (xi, yi, nm) in enumerate(zip(wx, wdf["mdape"], wdf["n_m"], strict=True)):
        dy = 12 if idx_w != 3 else 14
        ax2.annotate(f"{yi:.2f}%\n({nm:.2f}M rows)", (xi, yi), textcoords="offset points", xytext=(0, dy), ha="center", fontsize=8.3, color=PALETTE["navy"],
                     bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))

    ax2.set_xticks(wx)
    ax2.set_xticklabels(wdf["win"])
    ax2.set_ylim(9.18, 9.56)
    ax2.set_ylabel("Test MdAPE (%)", color=PALETTE["blue"])
    ax2.set_title("Training Window Scaling: Accuracy vs Compute Cost")

    ax2_r = ax2.twinx()
    ax2_r.grid(False)
    l2 = ax2_r.bar(wx, wdf["sec"], width=0.45, alpha=0.22, color=PALETTE["amber"], edgecolor=PALETTE["amber"], label="Training runtime (s) [right]")
    for xi, si in zip(wx, wdf["sec"], strict=True):
        if si >= 180:
            ax2_r.text(xi, si * 0.45, f"{si:.0f}s", ha="center", va="center", fontsize=8.5, color="#92400E", fontweight="bold")
        else:
            ax2_r.text(xi, si + 10, f"{si:.0f}s", ha="center", va="bottom", fontsize=8.3, color="#92400E", fontweight="bold")
    ax2_r.set_ylim(0, 620)
    ax2_r.set_ylabel("Training Runtime (seconds)", color=PALETTE["amber"])

    lines = l1 + [l2]
    ax2.legend(lines, [h.get_label() for h in lines], loc="upper right", fontsize=8.5)

    save_fig(fig, "08_ablation_ci_forest_and_window_scaling.png")


def fig_09_catchment_spatial_and_yield() -> None:
    sc = pd.read_parquet(ARTIFACTS / "scorecard.parquet")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16.0, 6.8), gridspec_kw={"wspace": 0.24})

    # Left: Spatial catchment map (district median price across all types)
    dist_agg = (
        sc.groupby("district", as_index=False)
        .agg(
            lat=("lat", "first"),
            lon=("lon", "first"),
            dist_km=("dist_km", "first"),
            price_mid=("price_mid", "median"),
            yield_mid=("yield_mid", "median"),
            n_sales=("n_sales_12m", "sum"),
        )
        .dropna(subset=["lat", "lon", "price_mid"])
    )
    sc_plot = ax1.scatter(
        dist_agg["lon"],
        dist_agg["lat"],
        c=np.log10(dist_agg["price_mid"] / 1000.0),
        s=np.clip(dist_agg["n_sales"] / 18.0, 18, 170),
        cmap="viridis",
        alpha=0.85,
        edgecolors="white",
        linewidth=0.5,
    )
    # Charing Cross marker and concentric approximate rings (1 deg lat ≈ 111.3 km, 1 deg lon at 51.5N ≈ 69.2 km)
    cx_lon, cx_lat = -0.1276, 51.5074
    ax1.scatter([cx_lon], [cx_lat], marker="*", s=180, color=PALETTE["red"], zorder=5, label="Charing Cross (0 km)")
    theta = np.linspace(0, 2 * np.pi, 200)
    for r_km in (10, 25, 50):
        rx = r_km / 69.2
        ry = r_km / 111.3
        ax1.plot(cx_lon + rx * np.cos(theta), cx_lat + ry * np.sin(theta), linestyle="--", color="#334155", linewidth=0.9, alpha=0.65)
        ax1.text(cx_lon - rx * 0.68, cx_lat + ry * 0.75, f"{r_km} km", ha="center", fontsize=8.3, color="#334155", fontweight="bold")

    highlights = {
        "SW7": ("SW7 (Kensington)", (8, 5)),
        "SW11": ("SW11 (Wandsworth)", (8, -10)),
        "E17": ("E17 (Walthamstow)", (8, 4)),
        "CR0": ("CR0 (Croydon)", (8, -6)),
        "AL1": ("AL1 (St Albans)", (8, 4)),
        "RH10": ("RH10 (Crawley)", (8, 4)),
        "CM20": ("CM20 (Harlow)", (8, 4)),
    }
    for code, (lbl, offset_xy) in highlights.items():
        row = dist_agg[dist_agg["district"] == code]
        if not row.empty:
            r0 = row.iloc[0]
            ax1.annotate(lbl, (r0["lon"], r0["lat"]), xytext=offset_xy, textcoords="offset points", fontsize=8.0, fontweight="bold", color="#0F172A",
                         bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="#CBD5E1", alpha=0.85))

    cbar = fig.colorbar(sc_plot, ax=ax1, pad=0.02)
    tick_vals = np.log10([250, 500, 1000, 2000, 4000])
    cbar.set_ticks(tick_vals)
    cbar.set_ticklabels(["£250k", "£500k", "£1M", "£2M", "£4M"])
    cbar.set_label("District Median Fair Price")
    ax1.set_xlabel("Longitude (°)")
    ax1.set_ylabel("Latitude (°)")
    ax1.set_title("50 km London Catchment: Spatial Price Gradient (District Medians)")
    ax1.legend(loc="lower right", fontsize=8.8)

    # Right: Price vs Gross Yield Frontier by Property Type (Seaborn)
    valid = sc.dropna(subset=["price_mid", "yield_mid"]).copy()
    valid = valid[(valid["price_mid"] <= 2_500_000) & (valid["yield_mid"] <= 0.10)]
    valid["price_k"] = valid["price_mid"] / 1000.0
    valid["yield_pct"] = valid["yield_mid"] * 100.0
    valid["Type"] = valid["property_type"].map(TYPE_NAMES)

    sns.scatterplot(
        data=valid,
        x="price_k",
        y="yield_pct",
        hue="Type",
        palette={TYPE_NAMES[k]: v for k, v in TYPE_COLORS.items()},
        alpha=0.52,
        s=32,
        edgecolor="none",
        ax=ax2,
    )
    # Add binned median trend line across all types
    bins = pd.qcut(valid["price_k"], q=14, duplicates="drop")
    trend = valid.groupby(bins, observed=True).agg(px=("price_k", "median"), yld=("yield_pct", "median"))
    ax2.plot(trend["px"], trend["yld"], color="#0F172A", linewidth=2.3, marker="o", markersize=4.5, label="Market Median Curve")
    ax2.axhline(valid["yield_pct"].median(), color=PALETTE["slate"], linestyle=":", linewidth=1.1, label=f"Catchment Median Yield ({valid['yield_pct'].median():.2f}%)")
    ax2.set_xscale("log")
    ax2.set_xticks([150, 250, 400, 600, 1000, 1500, 2500])
    ax2.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"£{int(x)}k" if x < 1000 else f"£{x/1000:.1f}M"))
    ax2.xaxis.set_minor_formatter(mticker.NullFormatter())
    ax2.set_xlabel("District Fair Price Estimate (log scale, up to £2.5M)")
    ax2.set_ylabel("Gross Rental Yield (%)")
    ax2.set_title("Fair Price vs Gross Yield Trade-Off Across 1,725 Market Cells")
    ax2.legend(loc="upper right", fontsize=8.5)

    save_fig(fig, "09_catchment_spatial_market_and_yield_frontier.png")


def fig_10_area_index_trajectories() -> None:
    idx = pd.read_parquet(ARTIFACTS / "area_index.parquet")
    idx["date"] = pd.to_datetime(idx["month"] + "-01")
    idx["price_k"] = np.exp(idx["log_index"]) / 1000.0

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.4))

    # Left: Catchment-wide (ALL) by property type 1995-2026
    all_df = idx[(idx["lad"] == "ALL") & (idx["date"] >= "1996-01-01")].sort_values("date")
    for pt, name in TYPE_NAMES.items():
        sub = all_df[all_df["property_type"] == pt]
        ax1.plot(sub["date"], sub["price_k"], label=name, color=TYPE_COLORS[pt], linewidth=2.0)

    # Shaded regime bands
    ax1.axvspan(pd.Timestamp("2008-01-01"), pd.Timestamp("2009-06-01"), color="#FEE2E2", alpha=0.55, label="2008-09 GFC")
    ax1.axvspan(pd.Timestamp("2022-09-01"), pd.Timestamp("2023-10-01"), color="#FEF3C7", alpha=0.65, label="2022-23 Rate Shock")
    ax1.set_yscale("log")
    ax1.set_yticks([50, 100, 200, 400, 800, 1200])
    ax1.get_yaxis().set_major_formatter(mticker.FuncFormatter(lambda y, _: f"£{int(y)}k" if y < 1000 else f"£{y/1000:.1f}M"))
    ax1.xaxis.set_major_locator(mdates.YearLocator(5))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax1.set_xlabel("Month")
    ax1.set_ylabel("Catchment Index Level (exp(log_index), log scale)")
    ax1.set_title("30-Year Catchment Price Index by Property Type (1996-2026)")
    ax1.legend(loc="upper left", ncol=2, fontsize=8.5)

    # Right: Selected boroughs normalized to 2010-01 = 100 (Terraced / Flats blended or Terraced)
    boroughs = [
        ("E09000020", "Kensington & Chelsea (0-5 km)", "#DC2626"),
        ("E09000032", "Wandsworth (5-10 km)", "#7C3AED"),
        ("E09000031", "Waltham Forest (10-15 km)", "#0EA5E9"),
        ("E09000002", "Barking & Dagenham (15-20 km)", "#10B981"),
        ("E07000240", "St Albans (30-35 km)", "#F59E0B"),
        ("E06000034", "Thurrock (30-40 km)", "#1E3A5F"),
    ]
    sub_b = idx[(idx["property_type"] == "T") & (idx["date"] >= "2010-01-01")].copy()
    for code, label, color in boroughs:
        b = sub_b[sub_b["lad"] == code].sort_values("date")
        base_val = b.loc[b["month"] == "2010-01", "price_k"].iloc[0]
        rebased = b["price_k"] / base_val * 100.0
        ax2.plot(b["date"], rebased, label=label, color=color, linewidth=2.0)

    ax2.axhline(100.0, color="#64748B", linestyle=":", linewidth=1.0)
    ax2.axvspan(pd.Timestamp("2022-09-01"), pd.Timestamp("2023-10-01"), color="#FEF3C7", alpha=0.55)
    ax2.xaxis.set_major_locator(mdates.YearLocator(3))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax2.set_xlabel("Month")
    ax2.set_ylabel("Terraced Price Index (Jan 2010 = 100)")
    ax2.set_title("Borough Divergence Since 2010: Inner vs Outer Commuter Belt")
    ax2.legend(loc="upper left", fontsize=8.3)

    save_fig(fig, "10_area_index_historical_trajectories.png")


def fig_11_borough_calibration_and_feature_families() -> None:
    ev = json.loads((REPORTS / "evaluation.json").read_text(encoding="utf-8"))
    main = ev["Fair-value engine (LightGBM, rungs A+B+C, conformal D)"]
    bdf = pd.DataFrame(main["segments"]["borough"])
    bdf["mdape_pct"] = bdf["mdape"] * 100.0
    bdf["cov80_pct"] = bdf["coverage_80"] * 100.0
    bdf["width80_pct"] = bdf["width_80"] * 100.0

    fig = plt.figure(figsize=(17.2, 6.8))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.05, 1.0], wspace=0.72)
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[0, 1])

    # Left: All 79 boroughs accuracy vs coverage
    sc = ax1.scatter(
        bdf["mdape_pct"],
        bdf["cov80_pct"],
        s=np.clip(bdf["n"] / 15.0, 22, 260),
        c=bdf["width80_pct"],
        cmap="plasma",
        alpha=0.85,
        edgecolors="#1E293B",
        linewidth=0.6,
    )
    ax1.axhspan(77.0, 83.0, color=PALETTE["teal"], alpha=0.14, label="80% ± 3 pp gate")
    ax1.axhline(80.0, color=PALETTE["teal"], linestyle="--", linewidth=1.2)
    ax1.axvline(10.0, color=PALETTE["red"], linestyle="--", linewidth=1.2, label="10% MdAPE gate")

    annot_targets = {
        "Kensington and Chelsea": (-118, 10),
        "Westminster": (-78, 12),
        "Camden": (-52, -16),
        "Crawley": (8, 4),
        "Harlow": (10, -8),
        "Wandsworth": (8, -6),
        "Maidstone": (8, -10),
    }
    for name, offset_pt in annot_targets.items():
        r = bdf[bdf["borough"] == name]
        if not r.empty:
            r0 = r.iloc[0]
            ax1.annotate(
                f"{name} ({r0['mdape_pct']:.1f}%)",
                (r0["mdape_pct"], r0["cov80_pct"]),
                xytext=offset_pt,
                textcoords="offset points",
                fontsize=8.0,
                fontweight="bold",
                color="#0F172A",
                arrowprops=dict(arrowstyle="-", color="#94A3B8", lw=0.7) if abs(offset_pt[0]) > 25 else None,
            )

    cbar = fig.colorbar(sc, ax=ax1, pad=0.025)
    cbar.set_label("Median 80% Band Width (%)")
    ax1.set_xlim(5.5, 23.0)
    ax1.set_xlabel("Borough Test MdAPE (%)")
    ax1.set_ylabel("Empirical 80% Coverage (%)")
    ax1.set_title(f"All {len(bdf)} Evaluated Boroughs: Accuracy vs Calibration")
    ax1.legend(loc="lower left", fontsize=8.5)

    # Right: Feature family contribution breakdown across all 42 features
    model_meta = json.loads((ARTIFACTS / "model" / "model_meta.json").read_text(encoding="utf-8"))
    with gzip.open(ARTIFACTS / "model" / "lgbm_model.txt.gz", "rt", encoding="utf-8") as fh:
        b = lgb.Booster(model_str=fh.read())
    imp = pd.Series(b.feature_importance("gain"), index=model_meta["features"])
    imp = imp / imp.sum() * 100.0

    def family_of(f: str) -> str:
        if f in ("postcode_type_level", "postcode_type_n", "sector_type_level", "sector_type_n", "sector_momentum"):
            return "v2 Type-Specific & Momentum (New)"
        if f in ("postcode_level", "postcode_n", "street_level", "street_n", "sector_level", "sector_n", "district_level", "district_n"):
            return "Area Price Levels (v1 Core)"
        if f in ("prev_value", "years_since_prev", "has_prev", "n_prev_sales", "index_change_since_prev"):
            return "Repeat-Sale History (Rung C)"
        if f.startswith("imd_"):
            return "Neighbourhood Deprivation (IoD 2025)"
        if f in ("x_km", "y_km", "dist_km", "bearing", "rot30_a", "rot30_b", "rot60_a", "rot60_b"):
            return "Spatial Geometry (8 coords)"
        if f in ("month_index", "calendar_month", "log_index"):
            return "Market Index & Time (Rung B)"
        return "Property Attributes (5 flags)"

    fdf = pd.DataFrame({"feature": imp.index, "gain": imp.values})
    fdf["family"] = fdf["feature"].map(family_of)
    fam = (
        fdf.groupby("family", as_index=False)
        .agg(total_gain=("gain", "sum"), n_feats=("feature", "count"))
        .sort_values("total_gain", ascending=True)
    )
    fam_colors = [
        PALETTE["amber"] if "New" in name else PALETTE["blue"] if "Repeat" in name else PALETTE["teal"] if "Area" in name else PALETTE["slate"]
        for name in fam["family"]
    ]
    bars = ax2.barh(fam["family"], fam["total_gain"], color=fam_colors, height=0.62)
    ax2.set_xlim(0, fam["total_gain"].max() * 1.25)
    ax2.set_xlabel("Share of Production LightGBM Split Gain (%)")
    ax2.set_title("All 42 Model Features Grouped by Signal Family")
    for b_bar, (_, row) in zip(bars, fam.iterrows(), strict=True):
        ax2.text(
            b_bar.get_width() + 0.6,
            b_bar.get_y() + b_bar.get_height() / 2,
            f"{row['total_gain']:.1f}% ({int(row['n_feats'])} feats)",
            va="center",
            fontsize=9.0,
            fontweight="bold",
            color="#1E293B",
        )

    save_fig(fig, "11_borough_calibration_and_feature_families.png")


def main() -> None:
    setup_style()
    fig_07_provenance_and_conformal()
    fig_08_ablation_ci_and_window()
    fig_09_catchment_spatial_and_yield()
    fig_10_area_index_trajectories()
    fig_11_borough_calibration_and_feature_families()


if __name__ == "__main__":
    main()
