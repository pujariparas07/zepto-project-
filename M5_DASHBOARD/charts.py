"""Enterprise Dark Navy SaaS Styling & Interactive Plotly Visualization Library."""
from __future__ import annotations

from typing import Any, Dict

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config import PALETTE


def fmt_inr(val: float, decimals: int = 0) -> str:
    sign = "-" if val < 0 else ""
    av = abs(val)
    if av >= 1e7:
        return f"{sign}₹{av / 1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av / 1e5:.2f} L"
    return f"{sign}₹{av:,.{decimals}f}"


def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
            color: #F8FAFC;
        }
        .stApp {
            background: radial-gradient(circle at 12% 0%, #101B33 0%, #070B14 52%, #050811 100%);
        }
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header[data-testid="stHeader"] {
            background: rgba(7, 11, 20, 0.72);
            backdrop-filter: blur(12px);
            border-bottom: 1px solid rgba(148, 163, 184, 0.10);
        }
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0B1222 0%, #070B14 100%);
            border-right: 1px solid rgba(148, 163, 184, 0.14);
        }
        .brand-box {
            padding: 0.55rem 0.65rem 0.95rem 0.65rem;
            margin-bottom: 0.75rem;
            border-bottom: 1px solid rgba(148, 163, 184, 0.14);
        }
        .brand-badge {
            display: inline-flex; align-items: center; gap: 6px;
            padding: 3px 9px; border-radius: 999px;
            background: rgba(59, 130, 246, 0.14);
            border: 1px solid rgba(59, 130, 246, 0.35);
            color: #60A5FA; font-size: 0.68rem; font-weight: 700;
            letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 8px;
        }
        .brand-title { font-size: 1.3rem; font-weight: 800; letter-spacing: 0.03em; color: #F8FAFC; margin: 0; }
        .brand-sub { font-size: 0.76rem; color: #94A3B8; margin-top: 4px; }

        .page-hero {
            background: linear-gradient(135deg, rgba(19, 28, 49, 0.94) 0%, rgba(15, 23, 42, 0.82) 100%);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 14px; padding: 1.2rem 1.45rem; margin-bottom: 1.2rem;
            display: flex; justify-content: space-between; align-items: center;
            flex-wrap: wrap; gap: 1rem; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.32);
        }
        .hero-kicker { font-size: 0.72rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.1em; color: #38BDF8; margin-bottom: 4px; }
        .hero-title { font-size: 1.52rem; font-weight: 800; color: #F8FAFC; margin: 0; letter-spacing: -0.02em; }
        .hero-desc { font-size: 0.86rem; color: #94A3B8; margin-top: 4px; }
        .live-pill {
            display: inline-flex; align-items: center; gap: 8px;
            padding: 7px 13px; border-radius: 999px;
            background: rgba(16, 185, 129, 0.12); border: 1px solid rgba(16, 185, 129, 0.35);
            color: #34D399; font-size: 0.75rem; font-weight: 600; white-space: nowrap;
        }
        .live-dot { width: 8px; height: 8px; border-radius: 50%; background: #10B981; box-shadow: 0 0 8px #10B981; display: inline-block; }

        .kpi-card {
            background: linear-gradient(160deg, #131C31 0%, #0E1628 100%);
            border: 1px solid rgba(148, 163, 184, 0.15); border-radius: 13px;
            padding: 1.0rem 1.1rem; min-height: 120px; height: 100%;
            display: flex; flex-direction: column; justify-content: space-between;
            transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
        }
        .kpi-card:hover { transform: translateY(-2px); border-color: rgba(59, 130, 246, 0.45); box-shadow: 0 10px 24px rgba(0, 0, 0, 0.35); }
        .kpi-label { font-size: 0.73rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; color: #94A3B8; margin-bottom: 6px; }
        .kpi-value { font-family: 'JetBrains Mono', monospace; font-size: 1.46rem; font-weight: 700; color: #F8FAFC; font-variant-numeric: tabular-nums; line-height: 1.18; }
        .kpi-sub { font-size: 0.75rem; color: #94A3B8; margin-top: 8px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

        .pill-pos { background: rgba(16,185,129,0.14); color: #34D399; border: 1px solid rgba(16,185,129,0.32); padding: 2px 7px; border-radius: 6px; font-weight: 600; font-size: 0.7rem; }
        .pill-neg { background: rgba(239,68,68,0.14); color: #F87171; border: 1px solid rgba(239,68,68,0.32); padding: 2px 7px; border-radius: 6px; font-weight: 600; font-size: 0.7rem; }
        .pill-neu { background: rgba(59,130,246,0.14); color: #60A5FA; border: 1px solid rgba(59,130,246,0.32); padding: 2px 7px; border-radius: 6px; font-weight: 600; font-size: 0.7rem; }
        .pill-warn { background: rgba(245,158,11,0.14); color: #FBBF24; border: 1px solid rgba(245,158,11,0.32); padding: 2px 7px; border-radius: 6px; font-weight: 600; font-size: 0.7rem; }

        .section-hdr {
            font-size: 1.02rem; font-weight: 700; color: #F1F5F9;
            margin: 1.2rem 0 0.6rem 0; padding-bottom: 0.38rem;
            border-bottom: 1px solid rgba(148, 163, 184, 0.14);
        }
        .insight-card {
            background: linear-gradient(135deg, rgba(19, 28, 49, 0.95) 0%, rgba(15, 23, 42, 0.88) 100%);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-left: 4px solid #3B82F6; border-radius: 11px;
            padding: 1.0rem 1.15rem; margin-bottom: 0.85rem; height: 100%;
        }
        .insight-card.danger { border-left-color: #EF4444; }
        .insight-card.success { border-left-color: #10B981; }
        .insight-card.warn { border-left-color: #F59E0B; }
        .insight-cat { font-size: 0.70rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: #38BDF8; margin-bottom: 4px; }
        .insight-card.danger .insight-cat { color: #F87171; }
        .insight-card.success .insight-cat { color: #34D399; }
        .insight-card.warn .insight-cat { color: #FBBF24; }
        .insight-head { font-size: 0.96rem; font-weight: 700; color: #F8FAFC; margin-bottom: 6px; }
        .insight-body { font-size: 0.83rem; color: #CBD5E1; line-height: 1.5; margin-bottom: 8px; }
        .insight-act { font-size: 0.79rem; color: #93C5FD; font-weight: 600; }

        .hypo-banner {
            background: rgba(245, 158, 11, 0.12);
            border: 1px solid rgba(245, 158, 11, 0.38);
            border-left: 4px solid #F59E0B; border-radius: 10px;
            padding: 0.75rem 1.05rem; margin-bottom: 1rem;
            font-size: 0.84rem; color: #FDE68A;
        }

        div[data-testid="stDataFrame"] {
            border: 1px solid rgba(148, 163, 184, 0.16); border-radius: 10px; overflow: hidden;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, badge_text: str = "", badge_type: str = "neu", subtext: str = "") -> None:
    pill = f'<span class="pill-{badge_type}">{badge_text}</span>' if badge_text else ""
    sub = f"<span>{subtext}</span>" if subtext else ""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div><div class="kpi-label">{label}</div><div class="kpi-value">{value}</div></div>
            <div class="kpi-sub">{pill}{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_hero(kicker: str, title: str, desc: str, live_badge: str) -> None:
    st.markdown(
        f"""
        <div class="page-hero">
            <div>
                <div class="hero-kicker">{kicker}</div>
                <h1 class="hero-title">{title}</h1>
                <div class="hero-desc">{desc}</div>
            </div>
            <div class="live-pill"><span class="live-dot"></span>{live_badge}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_insight_card(item: Dict[str, Any]) -> None:
    sev = item.get("severity", "info")
    st.markdown(
        f"""
        <div class="insight-card {sev}">
            <div class="insight-cat">{item['category']}</div>
            <div class="insight-head">{item['headline']}</div>
            <div class="insight-body">{item['detail']}</div>
            <div class="insight-act">Action: {item['action']}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def apply_plotly_theme(fig: go.Figure, height: int = 365, legend_top: bool = True) -> go.Figure:
    leg = (
        dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, bgcolor="rgba(0,0,0,0)")
        if legend_top
        else dict(bgcolor="rgba(15,23,42,0.7)", bordercolor="rgba(148,163,184,0.2)", borderwidth=1)
    )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(19, 28, 49, 0.72)",
        plot_bgcolor="rgba(15, 23, 42, 0.45)",
        font=dict(family="Plus Jakarta Sans, sans-serif", color="#E2E8F0", size=12),
        title=dict(font=dict(size=14, color="#F8FAFC"), x=0.02, xanchor="left"),
        height=height,
        margin=dict(l=48, r=24, t=54, b=42),
        legend=leg,
        hovermode="x unified",
        hoverlabel=dict(bgcolor="#0F172A", bordercolor="#3B82F6", font=dict(color="#F8FAFC", size=12)),
    )
    fig.update_xaxes(gridcolor="rgba(148, 163, 184, 0.10)", zerolinecolor="rgba(148, 163, 184, 0.22)")
    fig.update_yaxes(gridcolor="rgba(148, 163, 184, 0.10)", zerolinecolor="rgba(148, 163, 184, 0.22)")
    return fig


def build_night_waterfall(night: Dict[str, Any], day: Dict[str, Any], ref_mult: float = 0.0) -> go.Figure:
    ref_po = (night["refund_gmv_abs"] / night["orders"]) * ref_mult if night["orders"] > 0 else 0.0
    adj_cm = night["cm_per_order"] - ref_po
    adj_day_cm = (day["cm_per_order"] - (day["refund_gmv_abs"] / day["orders"]) * ref_mult) if day["orders"] > 0 else 0.0

    xs = ["Gross Margin (22%)", "+ Delivery Fee", "= Net Revenue", "- Rider Cost", "- Packaging", "- Night Store Cost"]
    ys = [night["gross_margin_per_order"], night["fee_per_order"], 0, -night["rider_per_order"], -night["pkg_per_order"], -night["store_cost_per_order"]]
    ms = ["relative", "relative", "total", "relative", "relative", "relative"]
    txts = [f"₹{night['gross_margin_per_order']:.1f}", f"+₹{night['fee_per_order']:.1f}", f"₹{night['net_rev_per_order']:.1f}", f"-₹{night['rider_per_order']:.1f}", f"-₹{night['pkg_per_order']:.1f}", f"-₹{night['store_cost_per_order']:.1f}"]

    if ref_mult > 0:
        xs.append(f"- Refund ({int(ref_mult*100)}%)")
        ys.append(-ref_po)
        ms.append("relative")
        txts.append(f"-₹{ref_po:.1f}")
    xs.append("= Contrib. Margin")
    ys.append(0)
    ms.append("total")
    txts.append(f"₹{adj_cm:+.2f}")

    fig = go.Figure(
        go.Waterfall(
            orientation="v", measure=ms, x=xs, y=ys, text=txts, textposition="outside",
            increasing={"marker": {"color": PALETTE["blue"]}},
            decreasing={"marker": {"color": PALETTE["red"]}},
            totals={"marker": {"color": PALETTE["indigo"]}},
            connector={"line": {"color": "rgba(148,163,184,0.35)"}},
        )
    )
    if day["orders"] > 0:
        fig.add_hline(y=adj_day_cm, line_dash="dash", line_color=PALETTE["green"], annotation_text=f"Day CM/Order (₹{adj_day_cm:+.2f})")
    fig.update_layout(title="Night Order Contribution Margin Waterfall (₹ / Order)", yaxis_title="INR / Order")
    return apply_plotly_theme(fig, height=390)


def build_weekly_trend_chart(wk_df: pd.DataFrame, metric: str, stacked_orders: bool = False) -> go.Figure:
    fig = go.Figure()
    if stacked_orders and metric == "Delivered Orders":
        fig.add_trace(go.Bar(x=wk_df["Week Label"], y=wk_df["Day Orders"], name="Day Orders", marker_color=PALETTE["blue"], opacity=0.88))
        fig.add_trace(go.Bar(x=wk_df["Week Label"], y=wk_df["Night Orders"], name="Night Orders", marker_color=PALETTE["cyan"]))
        fig.update_layout(barmode="stack", title="Weekly Delivered Orders (Day vs. Night)")
    else:
        col = PALETTE["red"] if "Night CM" in metric else PALETTE["cyan"]
        fig.add_trace(
            go.Scatter(
                x=wk_df["Week Label"], y=wk_df[metric], mode="lines+markers", name=metric,
                line=dict(color=col, width=2.8), marker=dict(size=7),
                fill="tozeroy", fillcolor="rgba(6, 182, 212, 0.10)",
            )
        )
        if "CM" in metric:
            fig.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
        fig.update_layout(title=f"Weekly Trend — {metric}")
    if 8 in wk_df["Week"].values and 9 in wk_df["Week"].values:
        fig.add_vline(x="W9", line_dash="dot", line_color=PALETTE["amber"], annotation_text="Night Launch (W9)")
    return apply_plotly_theme(fig, height=365)


def build_novelty_decay_chart(exp: Dict[str, Any]) -> go.Figure:
    wk = exp["weekly"]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=wk["Week Label"], y=wk["Order Lift (%)"], mode="lines+markers+text",
            text=[f"{v:+.1f}%" for v in wk["Order Lift (%)"]], textposition="top center",
            name="Weekly Order Lift (%)", line=dict(color=PALETTE["red"], width=2.8), marker=dict(size=8),
            error_y=dict(
                type="data", symmetric=False,
                array=wk["Lift CI High (%)"] - wk["Order Lift (%)"],
                arrayminus=wk["Order Lift (%)"] - wk["Lift CI Low (%)"],
                color="rgba(239,68,68,0.6)",
            ),
        )
    )
    fig.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
    fig.update_layout(
        title=f"Weekly Novelty Decay W9–W16 (Slope {exp['novelty_slope_pp_wk']:.2f} pp/wk, DiD p={exp['novelty_did']['p_value']:.1e})",
        yaxis_title="Night Orders / User Lift (%)",
    )
    return apply_plotly_theme(fig, height=375)


def build_forecast_chart(fc: Dict[str, Any]) -> go.Figure:
    ws = fc["weekly_series"]
    hist = ws[ws["Period"] == "Actual"]
    fut = ws[ws["Period"] == "Forecast"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=hist["Week Label"], y=hist["Actual Orders"], mode="lines+markers", name="Actual Night Orders (W9–W16)", line=dict(color="#F8FAFC", width=2.6)))
    fig.add_trace(go.Scatter(x=hist["Week Label"], y=hist["Paid Baseline (2×Ctrl)"], mode="lines+markers", name="Paid Steady-State (2×Control)", line=dict(color=PALETTE["green"], width=2.0, dash="dash")))
    fig.add_trace(go.Scatter(x=["W16"] + list(fut["Week Label"]), y=[hist["Actual Orders"].iloc[-1]] + list(fut["Forecast"]), mode="lines+markers", name="Structural Forecast (W17–W20)", line=dict(color=PALETTE["blue"], width=2.8)))
    fig.add_trace(go.Scatter(x=list(fut["Week Label"]) + list(fut["Week Label"])[::-1], y=list(fut["PI High"]) + list(fut["PI Low"])[::-1], fill="toself", fillcolor="rgba(59,130,246,0.18)", line=dict(color="rgba(0,0,0,0)"), name="95% Prediction Interval"))
    fig.add_hline(y=fc["break_even_weekly_16stores"], line_dash="dashdot", line_color=PALETTE["red"], annotation_text=f"16-Store Break-Even @ ₹25 Fee ({fc['break_even_weekly_16stores']:,.0f}/wk)")
    fig.update_layout(title=f"4-Week Night Demand Forecast (Novelty Half-Life = {fc['novelty_half_life_days']:.1f} Days)", yaxis_title="Night Orders / Week")
    return apply_plotly_theme(fig, height=385)


def build_rider_cost_24h_chart(df24: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    color_map = {
        "Night Peak Rider Cost (₹58)": PALETTE["red"],
        "Shoulder Rider Cost (₹42)": PALETTE["amber"],
        "Standard Day (₹34)": PALETTE["blue"],
    }
    fig.add_trace(
        go.Bar(
            x=df24["hour"], y=df24["Orders Since Launch"], name="Orders Since Launch",
            marker_color=[color_map[p] for p in df24["Period"]], opacity=0.82,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df24["hour"], y=df24["rider_cost_per_order"], name="Rider Cost / Order (₹)",
            yaxis="y2", mode="lines+markers", line=dict(color="#F8FAFC", width=2.4), marker=dict(size=6),
        )
    )
    fig.update_layout(
        title="24-Hour Order Volume vs. Hourly Rider Cost (IST)",
        xaxis_title="Hour of Day (IST)",
        yaxis=dict(title="Delivered Orders (Since Launch)"),
        yaxis2=dict(title="Rider Cost / Order (₹)", overlaying="y", side="right", range=[0, 70], showgrid=False),
    )
    return apply_plotly_theme(fig, height=360)
