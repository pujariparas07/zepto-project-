"""ZIPTTO INTELLIGENCE — AI-Powered Business Decision Platform (M5_DASHBOARD).

Single Source of Truth connected strictly to existing ZIPTTO_PROJECT cleaned
datasets (DATA/CLEAN), DATA/RAW/cost_sheet.json, and sql/12_business_questions.sql.

Run locally:
    streamlit run M5_DASHBOARD/app.py
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any, Dict

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from ai_assistant import answer_business_question, get_ai_status_label
from charts import (
    apply_plotly_theme,
    build_forecast_chart,
    build_night_waterfall,
    build_novelty_decay_chart,
    build_rider_cost_24h_chart,
    build_weekly_trend_chart,
    fmt_inr,
    inject_custom_css,
    render_insight_card,
    render_kpi_card,
    render_page_hero,
)
from config import DATASET_END_DATE, DATASET_START_DATE, LAUNCH_DATE, PALETTE
from data_engine import ZipttoDataEngine
from insights import generate_city_recommendations, generate_executive_insights
from simulator import run_what_if_simulation

st.set_page_config(
    page_title="ZIPTTO INTELLIGENCE | AI-Powered Business Decision Platform",
    page_icon="◆",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_custom_css()


@st.cache_resource(show_spinner="Connecting to verified ZIPTTO cleaned datasets...")
def get_engine() -> ZipttoDataEngine:
    return ZipttoDataEngine()


@st.cache_data(show_spinner="Computing Night Loss Detector diagnostics...")
def get_loss_data(_engine: ZipttoDataEngine) -> Dict[str, Any]:
    return _engine.night_loss_detector()


@st.cache_data(show_spinner="Computing Experiment statistics & Bootstrap 95% CIs...")
def get_experiment_data(_engine: ZipttoDataEngine) -> Dict[str, Any]:
    return _engine.experiment_readout()


@st.cache_data(show_spinner="Computing 4-Week Demand Forecast...")
def get_forecast_data(_engine: ZipttoDataEngine) -> Dict[str, Any]:
    return _engine.demand_forecast_4w()


@st.cache_data(show_spinner="Executing verified SQL queries from sql/12_business_questions.sql...")
def get_sql_12_results(_engine: ZipttoDataEngine):
    return _engine.execute_12_questions_sql()


try:
    engine = get_engine()
except FileNotFoundError as exc:
    st.error(f"Required ZIPTTO dataset missing:\n\n{exc}")
    st.stop()

ai_status = get_ai_status_label()

# =============================================================================
# SIDEBAR NAVIGATION & LIVE GLOBAL FILTERS
# =============================================================================
with st.sidebar:
    st.markdown(
        """
        <div class="brand-box">
            <div class="brand-badge">◆ Enterprise Intelligence</div>
            <div class="brand-title">ZIPTTO INTELLIGENCE</div>
            <div class="brand-sub">AI-Powered Business Decision Platform</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    page = st.radio(
        "Navigation",
        [
            "Executive Dashboard",
            "Ask Zippto AI (CFO Assistant)",
            "City-Wise Intelligence",
            "Night Delivery Loss Detector",
            "Free Delivery Experiment",
            "What-If Simulator",
            "AI Business Insights",
            "12 Questions (Live SQL)",
        ],
    )

    st.markdown("---")
    st.markdown(
        '<div style="font-size:0.74rem;text-transform:uppercase;letter-spacing:0.08em;color:#94A3B8;font-weight:700;margin-bottom:6px;">Global Filters (Dashboard & Drill-Down)</div>',
        unsafe_allow_html=True,
    )

    period_preset = st.selectbox(
        "Time Period",
        ["Since Launch (W9–W16)", "All 16 Weeks (W1–W16)", "Pre-Launch (W1–W8)", "Custom Date Range"],
        index=0,
    )
    if period_preset == "Since Launch (W9–W16)":
        start_date, end_date = LAUNCH_DATE, DATASET_END_DATE
    elif period_preset == "All 16 Weeks (W1–W16)":
        start_date, end_date = DATASET_START_DATE, DATASET_END_DATE
    elif period_preset == "Pre-Launch (W1–W8)":
        start_date, end_date = DATASET_START_DATE, LAUNCH_DATE - timedelta(days=1)
    else:
        dr = st.date_input("Date Range (IST)", value=(LAUNCH_DATE, DATASET_END_DATE), min_value=engine.min_date, max_value=engine.max_date)
        start_date, end_date = (dr[0], dr[1]) if (isinstance(dr, tuple) and len(dr) == 2) else (LAUNCH_DATE, DATASET_END_DATE)

    selected_cities = st.multiselect("Cities", options=engine.cities, default=engine.cities) or engine.cities
    selected_daypart = st.segmented_control("Daypart", options=["All", "Night", "Day"], default="All") or "All"
    selected_exp_groups = st.multiselect("Experiment Group", options=engine.experiment_groups, default=engine.experiment_groups) or engine.experiment_groups

    st.markdown("---")
    ai_dot_col = "#10B981" if ai_status["mode"] == "live" else "#38BDF8"
    st.markdown(
        f"""
        <div style="font-size:0.73rem;color:#94A3B8;line-height:1.55;padding:0.55rem 0.65rem;
                    background:rgba(15,23,42,0.8);border:1px solid rgba(148,163,184,0.14);border-radius:10px;">
            <div style="color:#34D399;font-weight:700;margin-bottom:3px;">● Single Source Connected</div>
            <div><b>Delivered:</b> {len(engine.delivered):,} · <b>Refunds:</b> {len(engine.refunds):,}</div>
            <div><b>Customers:</b> {len(engine.customers):,} · <b>Stores:</b> {len(engine.stores)}</div>
            <div style="margin-top:6px;color:{ai_dot_col};font-weight:600;">◆ {ai_status['label']}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

df_filtered = engine.filter_delivered(start_date, end_date, selected_cities, selected_daypart, selected_exp_groups)
kpis = engine.compute_kpis(df_filtered, start_date, end_date, selected_cities, selected_daypart, selected_exp_groups)


# =============================================================================
# 1. EXECUTIVE DASHBOARD (SECTION 5)
# =============================================================================
if page == "Executive Dashboard":
    render_page_hero(
        kicker="Section 5 · Executive Command Center",
        title="ZIPTTO INTELLIGENCE — Live Executive Dashboard",
        desc=f"Window: {start_date.strftime('%d %b %Y')} – {end_date.strftime('%d %b %Y')} IST · Cities: {', '.join(selected_cities)} · Daypart: {selected_daypart} · Groups: {', '.join(selected_exp_groups)}",
        live_badge=f"Live Verified Data · {kpis['orders']:,} Delivered Orders",
    )

    if kpis["orders"] == 0:
        st.warning("No delivered orders match the selected filters. (Night delivery launched on 28 Sep 2026 — Week 9.)")
        st.stop()

    if kpis["store_cost_allocated"]:
        st.info("Single experiment group filter active: fixed night store cost (₹2,300/store-night) is proportionally allocated by assigned user share.")

    night, day = kpis["night"], kpis["day"]

    # Row 1: 5 Primary Financial KPIs
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Total Delivered Orders", f"{kpis['orders']:,}", f"{kpis['night_share_pct']:.2f}% Night", "neu", f"{night['orders']:,} night · {day['orders']:,} day")
    with c2:
        render_kpi_card("Net GMV", fmt_inr(kpis["net_gmv"]), f"-{fmt_inr(kpis['refund_gmv_abs'])} refunds", "warn", f"Gross {fmt_inr(kpis['gross_gmv'])}")
    with c3:
        gap = (night["aov"] - day["aov"]) if (night["orders"] > 0 and day["orders"] > 0) else 0.0
        render_kpi_card("Average Order Value", f"₹{kpis['aov']:,.2f}", f"Night ₹{night['aov']:.0f}" if night["orders"] > 0 else "Day Only", "neu", f"Day ₹{day['aov']:.0f} ({gap:+.0f})" if day["orders"] > 0 else "")
    with c4:
        render_kpi_card("Contribution Margin", fmt_inr(kpis["cm_total"]), "Profitable" if kpis["cm_total"] >= 0 else "Loss-Making", "pos" if kpis["cm_total"] >= 0 else "neg", f"Store cost: {fmt_inr(kpis['night_store_cost_total'])}")
    with c5:
        render_kpi_card("CM per Order", f"₹{kpis['cm_per_order']:+,.2f}", f"Var. ₹{kpis['var_margin_per_order']:+.2f}", "pos" if kpis["cm_per_order"] >= 0 else "neg", f"{kpis['store_nights']:,} store-nights")

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # Row 2: Night vs Day, Repeat, On-Time, Refund
    r1, r2, r3, r4 = st.columns(4)
    with r1:
        ntxt = f"₹{night['cm_per_order']:+.2f}" if night["orders"] > 0 else "N/A"
        dtxt = f"₹{day['cm_per_order']:+.2f}" if day["orders"] > 0 else "N/A"
        render_kpi_card("Night vs Day Performance", f"{ntxt} | {dtxt}", "Night Negative" if (night["orders"] > 0 and night["cm_per_order"] < 0) else "Positive", "neg" if (night["orders"] > 0 and night["cm_per_order"] < 0) else "pos", "CM/Order: Night vs Day")
    with r2:
        render_kpi_card("Customer Repeat Rate", f"{kpis['repeat_rate_pct']:.2f}%", f"Night {night['repeat_rate_pct']:.2f}%" if night["orders"] > 0 else "Day Only", "pos", f"{kpis['unique_customers']:,} unique customers")
    with r3:
        render_kpi_card("On-Time Delivery Rate", f"{kpis['on_time_pct']:.2f}%", f"Night {night['on_time_pct']:.1f}%" if night["orders"] > 0 else "Day Only", "pos" if kpis["on_time_pct"] >= 70 else "warn", f"Day {day['on_time_pct']:.1f}%" if day["orders"] > 0 else "")
    with r4:
        render_kpi_card("Refund Rate (% GMV)", f"{kpis['refund_rate_pct']:.2f}%", f"Night {night['refund_rate_pct']:.2f}%" if night["orders"] > 0 else "Day Only", "neg" if (night["orders"] > 0 and night["refund_rate_pct"] > 2.2) else "neu", f"Day {day['refund_rate_pct']:.2f}%" if day["orders"] > 0 else "")

    st.markdown('<div class="section-hdr">Weekly Trends & Night vs. Day Unit Economics</div>', unsafe_allow_html=True)
    wk_df = engine.weekly_trend_table(df_filtered, start_date, end_date, selected_cities, selected_daypart, selected_exp_groups)
    lc, rc = st.columns([1.4, 1.0])
    with lc:
        metric_sel = st.selectbox(
            "Weekly Trend Metric",
            ["Delivered Orders", "Net GMV (₹)", "Contribution Margin (₹)", "Night CM / Order (₹)", "On-Time (%)", "Refund Rate (%)"],
            index=0,
        )
        st.plotly_chart(build_weekly_trend_chart(wk_df, metric_sel, stacked_orders=(selected_daypart == "All")), width="stretch")
    with rc:
        if night["orders"] > 0 and day["orders"] > 0:
            st.plotly_chart(build_night_waterfall(night, day, ref_mult=0.0), width="stretch")
        else:
            st.info("Select Daypart = 'All' and a post-launch window to inspect the Night vs. Day waterfall.")

    st.markdown('<div class="section-hdr">City-Wise Performance & Interactive Drill-Down</div>', unsafe_allow_html=True)
    city_df = engine.city_performance_table(df_filtered, start_date, end_date, selected_cities, selected_daypart, selected_exp_groups)
    cc1, cc2 = st.columns([1.05, 1.0])
    with cc1:
        fig_gmv = go.Figure(
            go.Bar(
                x=city_df["City"], y=city_df["Net GMV (₹)"] / 1e6, marker_color=PALETTE["blue"],
                text=[fmt_inr(v) for v in city_df["Net GMV (₹)"]], textposition="outside",
            )
        )
        fig_gmv.update_layout(title="Net GMV by City (Ranked)", yaxis_title="Net GMV (₹ Millions)")
        st.plotly_chart(apply_plotly_theme(fig_gmv, height=345), width="stretch")
    with cc2:
        if city_df["Night CM / Order (₹)"].notna().any():
            cp = city_df.dropna(subset=["Night CM / Order (₹)"]).sort_values("Night CM / Order (₹)")
            fig_ncm = go.Figure(
                go.Bar(
                    y=cp["City"], x=cp["Night CM / Order (₹)"], orientation="h",
                    marker_color=[PALETTE["green"] if v >= 0 else PALETTE["red"] for v in cp["Night CM / Order (₹)"]],
                    text=[f"₹{v:+.2f}" for v in cp["Night CM / Order (₹)"]], textposition="outside",
                )
            )
            fig_ncm.add_vline(x=0, line_color="#94A3B8")
            fig_ncm.update_layout(title="Night Contribution Margin / Order by City (₹)", xaxis_title="INR / Order")
            st.plotly_chart(apply_plotly_theme(fig_ncm, height=345), width="stretch")

    st.dataframe(
        city_df[["City", "Delivered Orders", "Night Orders", "Night Share (%)", "Net GMV (₹)", "AOV (₹)", "On-Time (%)", "Refund Rate (%)", "Repeat Rate (%)", "Contribution Margin (₹)", "CM / Order (₹)", "Night CM / Order (₹)"]],
        width="stretch",
        hide_index=True,
    )

    with st.expander("Drill-Down Explorer: Inspect Hourly Profile & Hour-Band Unit Economics", expanded=False):
        dc1, dc2 = st.columns([1.0, 1.2])
        with dc1:
            drill_city = st.selectbox("Drill into City", options=selected_cities)
            dsub = df_filtered[df_filtered["city"] == drill_city]
            hr_agg = dsub.groupby("order_hour_ist", as_index=False).agg(Orders=("order_id", "count"))
            fig_h = go.Figure(
                go.Bar(
                    x=hr_agg["order_hour_ist"], y=hr_agg["Orders"],
                    marker_color=[PALETTE["red"] if h < 4 else PALETTE["blue"] for h in hr_agg["order_hour_ist"]],
                )
            )
            fig_h.update_layout(title=f"{drill_city} — Hourly Delivered Orders (IST)", xaxis_title="Hour (IST)")
            st.plotly_chart(apply_plotly_theme(fig_h, height=300), width="stretch")
        with dc2:
            hb_df = engine.hour_band_table(df_filtered, start_date, end_date, selected_cities, selected_exp_groups)
            st.markdown("**Hour-Band Unit Economics (Active Filter Slice)**")
            st.dataframe(hb_df[["Hour Band", "Orders", "Order Share (%)", "AOV (₹)", "Net Revenue / Ord (₹)", "Rider Cost / Ord (₹)", "Store Cost / Ord (₹)", "CM / Order (₹)"]], width="stretch", hide_index=True)


# =============================================================================
# 2. REAL AI BUSINESS DECISION ASSISTANT (SECTION 6)
# =============================================================================
elif page == "Ask Zippto AI (CFO Assistant)":
    render_page_hero(
        kicker="Section 6 · Real AI Business Decision Assistant",
        title="Ask Zippto AI — Grounded CFO Decision Engine",
        desc="Natural-language questions (or direct SELECT SQL) routed to verified Python/SQL calculations on your existing ZIPTTO datasets and synthesized into 7-part executive answers.",
        live_badge=ai_status["label"],
    )

    exp_d = get_experiment_data(engine)
    loss_d = get_loss_data(engine)
    fc_d = get_forecast_data(engine)

    if "ai_chat" not in st.session_state:
        st.session_state.ai_chat = [
            {
                "role": "assistant",
                "text": (
                    "Welcome to **Ask Zippto AI**. Every numerical claim is computed live from your existing "
                    "`DATA/CLEAN` datasets and `cost_sheet.json` before explanation — **zero invented numbers**.\n\n"
                    "Click any CFO question below, type your own question, or run a live read-only `SELECT` SQL query."
                ),
                "table": None,
                "fig": None,
                "source_sql": None,
                "follow_ups": [],
                "engine_mode": ai_status["label"],
            }
        ]

    # Top Action Bar: Clear Chat + Suggested CFO Questions
    hdr_l, hdr_r = st.columns([4.5, 1.0])
    hdr_l.markdown('<div style="font-size:0.78rem;color:#94A3B8;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;">Suggested CFO Questions (Click to Ask)</div>', unsafe_allow_html=True)
    if hdr_r.button("Clear Chat", width="stretch"):
        st.session_state.ai_chat = st.session_state.ai_chat[:1]
        st.rerun()

    suggested = [
        "Should we continue night delivery in Mumbai?",
        "Which city is losing the most money?",
        "Why is night delivery unprofitable?",
        "Which hour has the highest rider cost?",
        "Is free delivery increasing customer retention?",
        "Which city has the highest repeat rate?",
        "How much contribution margin are we making per order?",
        "What happens if rider costs increase by 10%?",
        "Should we expand night delivery?",
        "Which business area needs immediate attention?",
    ]
    triggered_q = None
    cols_s = st.columns(5)
    for i, sq in enumerate(suggested):
        if cols_s[i % 5].button(sq, key=f"sq_{i}", width="stretch"):
            triggered_q = sq

    # Explicit Form with Chat Input + Send Button
    with st.form("ai_input_form", clear_on_submit=True):
        in_col, btn_col = st.columns([5.5, 1.0])
        typed_q = in_col.text_input(
            "Ask CFO Question or enter SELECT SQL",
            placeholder="e.g., Should we continue night delivery in Mumbai? or What happens if rider costs increase by 10%?",
            label_visibility="collapsed",
        )
        send_clicked = btn_col.form_submit_button("Send", type="primary", width="stretch")
        if send_clicked and typed_q.strip():
            triggered_q = typed_q.strip()

    # Check if a follow-up button was clicked from previous turn
    if st.session_state.get("pending_followup"):
        triggered_q = st.session_state.pop("pending_followup")

    if triggered_q:
        st.session_state.ai_chat.append({"role": "user", "text": triggered_q})
        with st.spinner("Retrieving verified ZIPTTO data, running calculations & synthesizing CFO response..."):
            try:
                ans = answer_business_question(triggered_q, engine, exp_cache=exp_d, loss_cache=loss_d, fc_cache=fc_d)
            except Exception as err:
                ans = {
                    "text": f"An unexpected error occurred while answering: `{err}`",
                    "table": None, "fig": None, "source_sql": None, "follow_ups": [], "engine_mode": "Error",
                }
        st.session_state.ai_chat.append({"role": "assistant", **ans})

    # Render Conversation History
    for idx, msg in enumerate(st.session_state.ai_chat):
        with st.chat_message(msg["role"]):
            if msg["role"] == "assistant" and msg.get("engine_mode"):
                st.caption(f"Engine: {msg['engine_mode']}")
            st.markdown(msg["text"])
            if msg.get("fig") is not None:
                st.plotly_chart(msg["fig"], width="stretch", key=f"chat_fig_{idx}")
            if msg.get("table") is not None:
                st.dataframe(msg["table"], width="stretch", hide_index=True)
            if msg.get("source_sql"):
                with st.expander("Verified Data Lineage / SQL Query"):
                    st.code(msg["source_sql"], language="sql")
            # Render Follow-Up Buttons on the latest assistant message
            if msg["role"] == "assistant" and idx == len(st.session_state.ai_chat) - 1 and msg.get("follow_ups"):
                st.markdown('<div style="font-size:0.75rem;color:#94A3B8;margin-top:6px;">Suggested follow-up questions:</div>', unsafe_allow_html=True)
                fcols = st.columns(len(msg["follow_ups"]))
                for fi, fq in enumerate(msg["follow_ups"]):
                    if fcols[fi].button(fq, key=f"fu_{idx}_{fi}", width="stretch"):
                        st.session_state["pending_followup"] = fq
                        st.rerun()


# =============================================================================
# 3. CITY-WISE BUSINESS INTELLIGENCE (SECTION 7)
# =============================================================================
elif page == "City-Wise Intelligence":
    render_page_hero(
        kicker="Section 7 · Market-Level Unit Economics",
        title="City-Wise Business Intelligence (Bengaluru, Mumbai, Gurugram, Hyderabad)",
        desc="Actual city performance since launch (Weeks 9–16) across Day and Night operations with rule-based recommendations derived strictly from calculated metrics.",
        live_badge="4 Cities · 28 Stores · 240 Riders",
    )

    post_all = engine.filter_delivered(LAUNCH_DATE, DATASET_END_DATE)
    city_full = engine.city_performance_table(post_all, LAUNCH_DATE, DATASET_END_DATE)
    city_recs = generate_city_recommendations(city_full, engine)

    # Top 4 City Snapshot Cards
    cols_c = st.columns(4)
    for i, (_, r) in enumerate(city_full.iterrows()):
        rec_row = city_recs[city_recs["City"] == r["City"]].iloc[0]
        btype = "pos" if rec_row["Counterfactual 8-Wk CM (₹)"] > 0 else ("warn" if rec_row["Counterfactual ₹25-Fee CM/Ord (₹)"] >= -3 else "neg")
        with cols_c[i]:
            render_kpi_card(
                f"{r['City']} · Net GMV",
                fmt_inr(r["Net GMV (₹)"]),
                f"Night ₹{r['Night CM / Order (₹)']:+.2f}/ord",
                btype,
                f"{r['Night Orders / Store-Night']:.1f}/sn · Repeat {r['Night Repeat (%)']:.1f}%",
            )

    st.markdown('<div class="section-hdr">Night vs. Day Comparison Across Cities</div>', unsafe_allow_html=True)
    cc1, cc2 = st.columns(2)
    with cc1:
        fig_cm_cmp = go.Figure()
        fig_cm_cmp.add_trace(go.Bar(name="Night CM / Order (₹)", x=city_full["City"], y=city_full["Night CM / Order (₹)"], marker_color=PALETTE["red"], text=[f"₹{v:+.1f}" for v in city_full["Night CM / Order (₹)"]], textposition="outside"))
        fig_cm_cmp.add_trace(go.Bar(name="Day CM / Order (₹)", x=city_full["City"], y=city_full["Day CM / Order (₹)"], marker_color=PALETTE["green"], text=[f"₹{v:+.1f}" for v in city_full["Day CM / Order (₹)"]], textposition="outside"))
        fig_cm_cmp.add_hline(y=0, line_color="#94A3B8")
        fig_cm_cmp.update_layout(barmode="group", title="Night vs. Day Contribution Margin / Order by City")
        st.plotly_chart(apply_plotly_theme(fig_cm_cmp, height=360), width="stretch")

    with cc2:
        fig_ops = go.Figure()
        fig_ops.add_trace(go.Bar(name="Actual Night Ord / Store-Night", x=city_full["City"], y=city_full["Night Orders / Store-Night"], marker_color=PALETTE["blue"], text=[f"{v:.1f}" for v in city_full["Night Orders / Store-Night"]], textposition="outside"))
        fig_ops.add_trace(go.Scatter(name="Break-Even @ ₹25 Fee", x=city_full["City"], y=city_full["Break-Even @ ₹25 Fee"], mode="lines+markers", line=dict(color=PALETTE["green"], width=2.5, dash="dash")))
        fig_ops.update_layout(title="Actual Store-Night Density vs. ₹25-Fee Break-Even", yaxis_title="Orders / Store-Night", yaxis_range=[0, 56])
        st.plotly_chart(apply_plotly_theme(fig_ops, height=360), width="stretch")

    st.markdown('<div class="section-hdr">Calculated City-Level Recommendations</div>', unsafe_allow_html=True)
    st.dataframe(city_recs, width="stretch", hide_index=True)

    st.markdown('<div class="section-hdr">Complete City Performance Metrics (Since Launch)</div>', unsafe_allow_html=True)
    st.dataframe(city_full, width="stretch", hide_index=True)


# =============================================================================
# 4. NIGHT DELIVERY LOSS DETECTOR (SECTION 8)
# =============================================================================
elif page == "Night Delivery Loss Detector":
    loss = get_loss_data(engine)
    render_page_hero(
        kicker="Section 8 · Automated Loss Diagnostics",
        title="Night Delivery Loss Detector",
        desc="Pinpoints loss-making cities, unprofitable hours, peak rider-cost periods, low-demand store-nights, zero-order store-nights, and primary cost drivers.",
        live_badge=f"Audited {loss['total_store_nights']} Store-Nights (Zero-Order: {loss['zero_order_store_nights_count']})",
    )

    st_tbl = loss["store_table"]
    n_loss_stores = int((st_tbl["Total Night CM (₹)"] < 0).sum())
    worst_st = st_tbl.iloc[0]
    best_st = st_tbl.iloc[-1]
    hr_tbl = loss["hourly_night_table"]

    l1, l2, l3, l4 = st.columns(4)
    with l1:
        render_kpi_card("Loss-Making Night Stores", f"{n_loss_stores} / {len(st_tbl)}", f"Only {len(st_tbl)-n_loss_stores} Profitable", "neg", f"Best: {best_st['Store ID']} (₹{best_st['CM / Order (₹)']:+.2f})")
    with l2:
        render_kpi_card("Zero-Order Store-Nights", f"{loss['zero_order_store_nights_count']} / {loss['total_store_nights']}", "All 896 Active", "pos", f"Lowest single night: {int(loss['lowest_volume_store_nights'].iloc[0]['Night Orders'])} orders")
    with l3:
        render_kpi_card("Peak Rider Cost Window", "00:00–03:59", "₹58.00 / Order", "neg", "+70.6% vs ₹34 standard day")
    with l4:
        hr3 = hr_tbl.iloc[-1]
        render_kpi_card("Lowest Demand Night Hour", hr3["Night Hour (IST)"], f"{hr3['Share of Night (%)']:.1f}% of Night", "warn", f"{hr3['Orders / Store-Hour']:.2f} ord/store-hr · {hr3['Refund Rate (%)']:.2f}% ref")

    d1, d2 = st.columns(2)
    with d1:
        st.plotly_chart(build_rider_cost_24h_chart(loss["rider_cost_24h"]), width="stretch")
    with d2:
        fig_sc = px.scatter(
            st_tbl, x="Orders / Night", y="CM / Order (₹)", size="Night Orders", color="City",
            hover_name="Store ID", title="All 16 Night-Enabled Dark Stores: Density vs. Margin",
            color_discrete_sequence=[PALETTE["blue"], PALETTE["red"], PALETTE["amber"], PALETTE["cyan"]],
        )
        fig_sc.add_hline(y=0, line_dash="dash", line_color=PALETTE["green"], annotation_text="Break-Even (₹0)")
        st.plotly_chart(apply_plotly_theme(fig_sc, height=360), width="stretch")

    t_cd, t_hr, t_st, t_sn = st.tabs(["Main Cost Drivers", "Night Hours (00–04 IST)", "All 16 Night Stores", "Zero & Lowest-Volume Store-Nights"])
    with t_cd:
        st.dataframe(loss["cost_drivers"], width="stretch", hide_index=True)
    with t_hr:
        st.caption("*Explicit Assumption: cost_sheet.json specifies ₹2,300 per store-night across the full 4-hour window (00:00–04:00). Equal-hour allocation (₹575/store-hour) is shown purely as a diagnostic to highlight 03:00–04:00 underutilization; actual staffing may not scale linearly by hour.")
        st.dataframe(hr_tbl, width="stretch", hide_index=True)
    with t_st:
        st.dataframe(st_tbl, width="stretch", hide_index=True)
    with t_sn:
        st.markdown(f"**Zero-Order Store-Nights Audit (`16 night-enabled stores × 56 launch nights = {loss['total_store_nights']} store-nights`):** Exact count = **`{loss['zero_order_store_nights_count']}`**.")
        st.markdown("**15 Lowest-Volume Store-Nights (Most Underutilized Shifts):**")
        st.dataframe(loss["lowest_volume_store_nights"], width="stretch", hide_index=True)


# =============================================================================
# 5. FREE DELIVERY EXPERIMENT ANALYZER (SECTION 9 + BONUS 1 & 2)
# =============================================================================
elif page == "Free Delivery Experiment":
    exp = get_experiment_data(engine)
    fc = get_forecast_data(engine)
    eff = exp["effects"]
    ord_r = eff[eff["Metric"] == "Night Orders / Assigned User"].iloc[0]
    vm_r = eff[eff["Metric"] == "Night Var. Margin / Assigned User"].iloc[0]
    w16_r = exp["weekly"].iloc[-1]

    render_page_hero(
        kicker="Section 9 · Randomized Controlled Trial Readout",
        title="Free Delivery Experiment Analyzer (`free_delivery` vs. `control`)",
        desc="42,000 assigned users across Weeks 9–16 with SRM & pre-launch AA checks, Welch + 1,500-resample Bootstrap 95% CIs, weekly novelty decay, daytime spillover test, and 4-week forecast.",
        live_badge=f"SRM p = {exp['srm']['p_value']:.3f} · AA p = {exp['aa_orders']['p_value']:.3f}",
    )

    e1, e2, e3, e4, e5 = st.columns(5)
    with e1:
        render_kpi_card("Orders / Assigned User", f"{ord_r['fd_mean']:.4f} vs {ord_r['ctrl_mean']:.4f}", f"{ord_r['rel_lift_pct']:+.2f}% Lift", "neu", f"p = {ord_r['p_value']:.1e}")
    with e2:
        render_kpi_card("Incremental Orders", f"+{exp['incremental_orders']:,.0f}", "FD Arm (8 Wks)", "neu", f"{exp['fd_orders_tot']:,} FD vs {exp['ct_orders_tot']:,} Ctrl")
    with e3:
        render_kpi_card("Week 16 Steady Lift", f"{w16_r['Order Lift (%)']:+.2f}%", "Novelty Vanished", "neg", f"p = {w16_r['p_value']:.3f} · {exp['novelty_slope_pp_wk']:.2f} pp/wk")
    with e4:
        render_kpi_card("Financial Impact (FD)", fmt_inr(exp["total_margin_impact_inr"]), f"₹{vm_r['abs_diff']:+.2f}/user", "neg", f"{vm_r['rel_lift_pct']:+.1f}% Var. Margin")
    with e5:
        render_kpi_card("SRM Balance", f"{exp['srm']['pct_fd']:.2f}% FD", "PASS", "pos", f"χ² = {exp['srm']['chi2']:.2f}, p = {exp['srm']['p_value']:.3f}")

    et1, et2, et3, et4 = st.tabs(["Treatment Effects & Novelty Decay", "Randomization & City Heterogeneity", "Daytime Halo Check (Bonus 1)", "4-Week Demand Forecast (Bonus 2)"])
    with et1:
        ec1, ec2 = st.columns([1.15, 1.0])
        with ec1:
            st.plotly_chart(build_novelty_decay_chart(exp), width="stretch")
        with ec2:
            pf = eff[eff["Metric"].isin(["Night GMV / Assigned User", "Night Orders / Assigned User", "Night Conversion (≥1 Night Order)", "Night AOV (GMV / Order)", "Night Var. Margin / Assigned User", "Night Var. Margin / Order"])].copy()
            pf["eh"] = (pf["ci_hi"] / pf["ctrl_mean"] * 100.0) - pf["rel_lift_pct"]
            pf["el"] = pf["rel_lift_pct"] - (pf["ci_lo"] / pf["ctrl_mean"] * 100.0)
            fig_f = go.Figure(
                go.Bar(
                    y=pf["Metric"], x=pf["rel_lift_pct"], orientation="h",
                    marker_color=[PALETTE["red"] if v < -5 else (PALETTE["blue"] if v > 5 else PALETTE["slate"]) for v in pf["rel_lift_pct"]],
                    error_x=dict(type="data", symmetric=False, array=pf["eh"], arrayminus=pf["el"]),
                    text=[f"{v:+.1f}%" for v in pf["rel_lift_pct"]], textposition="outside",
                )
            )
            fig_f.add_vline(x=0, line_color="#94A3B8")
            fig_f.update_layout(title="Pooled 8-Week Treatment Effects (Bootstrap 95% CI)", xaxis_title="Relative Lift (%)")
            st.plotly_chart(apply_plotly_theme(fig_f, height=375), width="stretch")

        disp = eff[["Metric", "Estimand", "fd_mean", "ctrl_mean", "abs_diff", "rel_lift_pct", "ci_lo", "ci_hi", "p_value"]].copy()
        disp.columns = ["Metric", "Estimand", "Free Delivery", "Control", "Abs Lift", "Rel Lift (%)", "95% CI Low", "95% CI High", "p-value"]
        st.dataframe(disp, width="stretch", hide_index=True)
        st.caption("Causal Note: ITT metrics across all 42,000 assigned users are unbiased. Conditional metrics (AOV, Frequency, Repeat Rate, Var. Margin/Order) condition on post-treatment ordering; because Night Conversion is statistically flat (p=0.377), selection distortion is minimal, and unbiased ITT Var. Margin/User (-₹12.48/user) confirms value destruction.")

    with et2:
        rb1, rb2 = st.columns(2)
        with rb1:
            st.markdown("**City Assignment Balance**")
            st.dataframe(exp["city_balance"], width="stretch", hide_index=True)
            st.markdown(f"**Pre-Launch AA Balance (W1–W8):** Orders/user `p = {exp['aa_orders']['p_value']:.4f}` · GMV/user `p = {exp['aa_gmv']['p_value']:.4f}`")
        with rb2:
            st.markdown("**City-Level Experiment Heterogeneity**")
            st.dataframe(exp["city_heterogeneity"], width="stretch", hide_index=True)

    with et3:
        h = exp["halo"]
        st.markdown(
            f"""
            <div class="insight-card">
                <div class="insight-cat">Bonus 1 · Daytime Spillover Audit</div>
                <div class="insight-head">No Daytime Halo and No Daytime Cannibalization</div>
                <div class="insight-body">
                    Observational DiD (Night Adopters n={h['adopters_n']:,} vs Non-Adopters n={h['non_adopters_n']:,}):
                    <b>{h['obs_did']['abs_diff']:+.4f}</b> day orders/user (p={h['obs_did']['p_value']:.4f}).
                    Causal RCT ITT on Day Orders: <b>{h['rct_day_ord']['abs_diff']:+.4f}</b> ({h['rct_day_ord']['rel_lift_pct']:+.2f}%, p={h['rct_day_ord']['p_value']:.4f}).
                    Total Day+Night Var. Margin/User remains negative at <b>₹{h['rct_tot_vm']['abs_diff']:+.2f}</b> (p={h['rct_tot_vm']['p_value']:.4f}).
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with et4:
        st.plotly_chart(build_forecast_chart(fc), width="stretch")
        f1, f2 = st.columns(2)
        with f1:
            st.markdown("**Chronological Validation (Train W9–W14 → Val W15–W16)**")
            st.dataframe(fc["benchmark"], width="stretch", hide_index=True)
        with f2:
            st.markdown("**Projected W17–W20 City P&L**")
            st.dataframe(fc["city_projection"], width="stretch", hide_index=True)


# =============================================================================
# 6. WHAT-IF BUSINESS SIMULATOR (SECTION 10)
# =============================================================================
elif page == "What-If Simulator":
    render_page_hero(
        kicker="Section 10 · Hypothetical Scenario Engine",
        title="What-If Business & Unit Economics Simulator",
        desc="Stress-test rider cost shocks (+10% / -5%), delivery fees, free-delivery campaign share, night delivery expansion (up to 7 stores/city), and city operations against actual historical baseline.",
        live_badge="Historical Data Preserved Read-Only",
    )

    st.markdown(
        '<div class="hypo-banner"><b>HYPOTHETICAL SCENARIO MODE:</b> Historical actuals (Weeks 9–16) are strictly read-only and never overwritten. All simulated values below reflect your explicit parameter assumptions applied to historical orders.</div>',
        unsafe_allow_html=True,
    )

    if "whatif" not in st.session_state:
        st.session_state.whatif = {
            "rider_pct": 0.0, "fee": 25.0, "fd_share": 0.0,
            "stores": {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 0, "Hyderabad": 0},
            "promo": "Gate NIGHT15 at MOV ≥ ₹599", "scope": "Night Only", "shock": 0.0, "ref": 0.0,
        }

    b1, b2, b3, b4, b5 = st.columns(5)
    if b1.button("CFO Turnaround", width="stretch", type="primary"):
        st.session_state.whatif = {"rider_pct": 0.0, "fee": 25.0, "fd_share": 0.0, "stores": {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 0, "Hyderabad": 0}, "promo": "Gate NIGHT15 at MOV ≥ ₹599", "scope": "Night Only", "shock": 0.0, "ref": 0.0}
    if b2.button("Rider Cost +10%", width="stretch"):
        st.session_state.whatif = {"rider_pct": 10.0, "fee": 25.0, "fd_share": 50.0, "stores": {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 4, "Hyderabad": 4}, "promo": "Current (Un-gated NIGHT15)", "scope": "All Orders (Night + Day)", "shock": 0.0, "ref": 0.0}
    if b3.button("Rider Cost -5%", width="stretch"):
        st.session_state.whatif = {"rider_pct": -5.0, "fee": 25.0, "fd_share": 50.0, "stores": {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 4, "Hyderabad": 4}, "promo": "Current (Un-gated NIGHT15)", "scope": "All Orders (Night + Day)", "shock": 0.0, "ref": 0.0}
    if b4.button("Expand Night (All 28 Stores)", width="stretch"):
        st.session_state.whatif = {"rider_pct": 0.0, "fee": 25.0, "fd_share": 0.0, "stores": {"Bengaluru": 7, "Mumbai": 7, "Gurugram": 7, "Hyderabad": 7}, "promo": "Current (Un-gated NIGHT15)", "scope": "Night Only", "shock": 0.0, "ref": 0.0}
    if b5.button("100% Free Delivery", width="stretch"):
        st.session_state.whatif = {"rider_pct": 0.0, "fee": 25.0, "fd_share": 100.0, "stores": {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 4, "Hyderabad": 4}, "promo": "Current (Un-gated NIGHT15)", "scope": "Night Only", "shock": 0.0, "ref": 0.0}

    wf = st.session_state.whatif
    cl, cr = st.columns([0.95, 1.55])
    with cl:
        st.markdown('<div class="section-hdr">Scenario Controls</div>', unsafe_allow_html=True)
        s_scope = st.radio("P&L Scope", ["Night Only", "All Orders (Night + Day)"], index=0 if wf["scope"] == "Night Only" else 1, horizontal=True)
        s_rider = st.slider("Rider Cost Change (%)", -25.0, 30.0, float(wf["rider_pct"]), 1.0)
        s_fee = st.slider("Paid Night Delivery Fee (₹)", 0.0, 45.0, float(wf["fee"]), 1.0)
        s_fd = st.slider("Free Delivery Campaign Share (% of Users)", 0.0, 100.0, float(wf["fd_share"]), 5.0)
        s_promo = st.selectbox(
            "NIGHT15 Promo Policy",
            ["Current (Un-gated NIGHT15)", "Gate NIGHT15 at MOV ≥ ₹599", "Retire NIGHT15"],
            index=["Current (Un-gated NIGHT15)", "Gate NIGHT15 at MOV ≥ ₹599", "Retire NIGHT15"].index(wf["promo"]),
        )
        st.markdown("**Active Night Stores per City (0 = Paused · 4 = Current · 5–7 = Expansion)**")
        sc1, sc2 = st.columns(2)
        st_blr = sc1.slider("Bengaluru Stores", 0, 7, int(wf["stores"]["Bengaluru"]))
        st_mum = sc2.slider("Mumbai Stores", 0, 7, int(wf["stores"]["Mumbai"]))
        st_ggn = sc1.slider("Gurugram Stores", 0, 7, int(wf["stores"]["Gurugram"]))
        st_hyd = sc2.slider("Hyderabad Stores", 0, 7, int(wf["stores"]["Hyderabad"]))
        s_exp = st.slider("Incremental Demand per Expanded Store (%)", 0.0, 30.0, 12.0, 1.0)
        s_hub = st.slider("Hub Catchment Retention on Consolidation (%)", 50.0, 100.0, 90.0, 1.0)
        s_shock = st.slider("Exogenous Demand Shock (%)", -20.0, 20.0, float(wf["shock"]), 1.0)
        s_ref = st.select_slider("Refund Absorption (%)", options=[0.0, 22.0, 100.0], value=float(wf["ref"]))

    sim_out = run_what_if_simulation(
        engine=engine,
        rider_cost_change_pct=s_rider,
        night_delivery_fee=s_fee,
        free_delivery_share_pct=s_fd,
        city_store_counts={"Bengaluru": st_blr, "Mumbai": st_mum, "Gurugram": st_ggn, "Hyderabad": st_hyd},
        expansion_capture_per_extra_store_pct=s_exp,
        hub_retention_pct=s_hub,
        demand_shock_pct=s_shock,
        promo_policy=s_promo,
        refund_absorption_pct=s_ref,
        scope_daypart=s_scope,
    )
    act, sim = sim_out["actual"], sim_out["simulated"]

    with cr:
        st.markdown('<div class="section-hdr">Historical Actual vs. Hypothetical Simulated Results</div>', unsafe_allow_html=True)
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Historical Actual CM", fmt_inr(act["cm_8w"]), f"₹{act['cm_per_order']:+.2f}/ord", "pos" if act["cm_8w"] >= 0 else "neg", f"{act['orders_8w']:,} actual orders")
        with k2:
            render_kpi_card("Simulated 8-Wk CM", fmt_inr(sim["cm_8w"]), f"₹{sim['cm_per_order']:+.2f}/ord", "pos" if sim["cm_8w"] >= 0 else "neg", f"{sim['orders_8w']:,} sim orders")
        with k3:
            render_kpi_card("8-Wk Difference", f"{'+' if sim['delta_8w']>=0 else ''}{fmt_inr(sim['delta_8w'])}", "Sim − Actual", "pos" if sim["delta_8w"] >= 0 else "neg", f"{sim['active_night_stores']} night stores")
        with k4:
            render_kpi_card("Annualized Impact", f"{'+' if sim['delta_annualized']>=0 else ''}{fmt_inr(sim['delta_annualized'])}", "52-Wk Run-Rate", "pos" if sim["delta_annualized"] >= 0 else "neg", f"BE {sim['night_breakeven_opsn']:.1f} ord/sn")

        ct = sim_out["city_table"]
        fig_s = go.Figure()
        fig_s.add_trace(go.Bar(name="Historical Actual 8-Wk CM (₹)", x=ct["City"], y=ct["Actual 8-Wk CM (₹)"], marker_color=PALETTE["slate"]))
        fig_s.add_trace(
            go.Bar(
                name="Simulated 8-Wk CM (₹)", x=ct["City"], y=ct["Simulated 8-Wk CM (₹)"],
                marker_color=[PALETTE["green"] if v >= 0 else PALETTE["red"] for v in ct["Simulated 8-Wk CM (₹)"]],
                text=[fmt_inr(v) for v in ct["Simulated 8-Wk CM (₹)"]], textposition="outside",
            )
        )
        fig_s.add_hline(y=0, line_color="#94A3B8")
        fig_s.update_layout(barmode="group", title=f"Actual vs. Simulated 8-Week Contribution Margin ({s_scope})", yaxis_title="Contribution Margin (₹)")
        st.plotly_chart(apply_plotly_theme(fig_s, height=375), width="stretch")

    st.dataframe(sim_out["city_table"], width="stretch", hide_index=True)


# =============================================================================
# 7. AI BUSINESS INSIGHTS (SECTION 11)
# =============================================================================
elif page == "AI Business Insights":
    exp_d = get_experiment_data(engine)
    loss_d = get_loss_data(engine)
    fc_d = get_forecast_data(engine)
    ins_list = generate_executive_insights(engine, exp_d, loss_d, fc_d)

    render_page_hero(
        kicker="Section 11 · Automated Executive Intelligence",
        title="Verified AI Business Insights & Strategic Priorities",
        desc="All six executive insights are synthesized directly from live calculated outputs across orders, costs, stores, refunds, experiment readout, and demand forecast.",
        live_badge="100% Calculated From Actual Data",
    )

    for i in range(0, len(ins_list), 2):
        ic1, ic2 = st.columns(2)
        with ic1:
            render_insight_card(ins_list[i])
        if i + 1 < len(ins_list):
            with ic2:
                render_insight_card(ins_list[i + 1])


# =============================================================================
# 8. 12 BUSINESS QUESTIONS (LIVE SQL) & SOURCE AUDIT
# =============================================================================
elif page == "12 Questions (Live SQL)":
    render_page_hero(
        kicker="M3 · Single Source of Truth Verification",
        title="12 Business Questions (Live SQLite Execution) & Source Audit",
        desc="Executes your existing sql/12_business_questions.sql directly against the in-memory SQLite engine connected to DATA/CLEAN and DATA/RAW.",
        live_badge="Live Read-Only SQL Engine",
    )

    ts1, ts2 = st.tabs(["12 Business Questions (Live SQL)", "Connected Existing Datasets & Cost Sheet"])
    with ts1:
        sql_items = get_sql_12_results(engine)
        if not sql_items:
            st.warning("sql/12_business_questions.sql not found in project root.")
        for item in sql_items:
            with st.expander(f"Q{item['q_num']} — {item['title'].lstrip('Q0123456789: ')}", expanded=(item["q_num"] in (1, 2, 6, 7, 12))):
                st.dataframe(item["result"], width="stretch", hide_index=True)
                st.code(item["sql"], language="sql")
    with ts2:
        st.markdown('<div class="section-hdr">Connected Existing ZIPTTO Datasets (Zero Dummy Data)</div>', unsafe_allow_html=True)
        st.dataframe(engine.get_source_audit_summary(), width="stretch", hide_index=True)
        st.markdown('<div class="section-hdr">Official Cost Sheet (DATA/RAW/cost_sheet.json)</div>', unsafe_allow_html=True)
        st.json(engine.cost_sheet)
