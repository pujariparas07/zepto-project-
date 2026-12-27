"""Section 10 — What-If Business Simulator built strictly on historical ZIPTTO actuals.

Supports:
  - Rider cost change % (+10% increase, -5% decrease, or custom)
  - Delivery fee changes (₹0 to ₹45)
  - Free delivery campaign share (0% to 100% of users)
  - Night delivery expansion / contraction (0 to 7 stores per city)
  - Selected city operations
  - NIGHT15 promo guardrails & refund absorption sensitivity

Never mutates or overwrites historical data. Explicitly separates Actual vs Hypothetical.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd

from data_engine import ZipttoDataEngine


def run_what_if_simulation(
    engine: ZipttoDataEngine,
    rider_cost_change_pct: float = 0.0,
    night_delivery_fee: float = 25.0,
    free_delivery_share_pct: float = 0.0,
    city_store_counts: Optional[Dict[str, int]] = None,
    expansion_capture_per_extra_store_pct: float = 12.0,
    hub_retention_pct: float = 90.0,
    demand_shock_pct: float = 0.0,
    promo_policy: str = "Current (Un-gated NIGHT15)",
    store_cost_per_night: Optional[float] = None,
    refund_absorption_pct: float = 0.0,
    scope_daypart: str = "Night Only",
) -> Dict[str, Any]:
    """Run order-level what-if simulation against actual post-launch (Weeks 9–16) baseline."""
    post = engine.delivered[engine.delivered["since_launch_bool"]].copy()
    post_night = post[post["is_night_bool"]].copy()
    post_day = post[~post["is_night_bool"]].copy()

    n_nights = 56  # Weeks 9–16 exact post-launch window
    annual_mult = 365.0 / n_nights
    sc_per_night = engine.night_store_cost if store_cost_per_night is None else float(store_cost_per_night)

    if city_store_counts is None:
        city_store_counts = {c: 4 for c in engine.cities}

    # --- 1. HISTORICAL ACTUALS (NEVER MODIFIED) ---
    base_night_orders = int(len(post_night))
    base_day_orders = int(len(post_day))
    base_fixed = 16 * n_nights * engine.night_store_cost
    base_night_ref = float(post_night["refund_gmv_abs"].sum()) * (refund_absorption_pct / 100.0)
    base_day_ref = float(post_day["refund_gmv_abs"].sum()) * (refund_absorption_pct / 100.0)
    base_night_cm = float(post_night["variable_margin"].sum()) - base_night_ref - base_fixed
    base_day_cm = float(post_day["variable_margin"].sum()) - base_day_ref

    # --- 2. ORDER-LEVEL HYPOTHETICAL NIGHT ECONOMICS ---
    sim_disc = post_night["discount"].copy()
    if promo_policy == "Gate NIGHT15 at MOV ≥ ₹599":
        below = (post_night["promo_code"] == "NIGHT15") & (post_night["gmv"] < 599.0)
        sim_disc = sim_disc.where(~below, 0.0)
    elif promo_policy == "Retire NIGHT15":
        sim_disc = sim_disc.where(post_night["promo_code"] != "NIGHT15", 0.0)

    # Effective average delivery fee = paid_fee * (1 - free_delivery_share)
    fd_share = max(0.0, min(1.0, free_delivery_share_pct / 100.0))
    eff_night_fee = float(night_delivery_fee) * (1.0 - fd_share)

    rider_mult = 1.0 + (rider_cost_change_pct / 100.0)
    sim_night_rider = post_night["rider_cost"] * rider_mult
    sim_night_net_rev = engine.gross_margin_rate * (post_night["gmv"] - sim_disc) + eff_night_fee
    sim_night_vm = (
        sim_night_net_rev
        - sim_night_rider
        - engine.packaging_cost
        - post_night["refund_gmv_abs"] * (refund_absorption_pct / 100.0)
    )
    post_night["sim_net_rev"] = sim_night_net_rev
    post_night["sim_rider"] = sim_night_rider
    post_night["sim_vm"] = sim_night_vm

    # Optional Day rider-cost sensitivity (when scope_daypart == "All Orders (Night + Day)")
    sim_day_rider = post_day["rider_cost"] * rider_mult
    sim_day_vm_tot = float(
        (
            post_day["net_revenue"]
            - sim_day_rider
            - engine.packaging_cost
            - post_day["refund_gmv_abs"] * (refund_absorption_pct / 100.0)
        ).sum()
    )

    ea_city = engine.customers.merge(engine.experiment_assignment, on="customer_id", how="inner")

    city_rows = []
    tot_sim_night_orders = 0.0
    tot_sim_night_vm = 0.0
    tot_sim_night_fixed = 0.0
    tot_sim_night_rider = 0.0

    for city in engine.cities:
        c_df = post_night[post_night["city"] == city]
        c_ctrl = c_df[c_df["experiment_group"] == "control"]
        c_fd = c_df[c_df["experiment_group"] == "free_delivery"]

        u_city = ea_city[ea_city["city"] == city]
        n_u_tot = len(u_city)
        n_u_ctrl = int((u_city["experiment_group"] == "control").sum())
        n_u_fd = int((u_city["experiment_group"] == "free_delivery").sum())

        ctrl_orders_100 = len(c_ctrl) * (n_u_tot / n_u_ctrl)
        fd_orders_100 = len(c_fd) * (n_u_tot / n_u_fd)

        # Blend demand rate between paid control rate & free-delivery campaign rate
        # (Note: at 50% FD + ₹25 fee, reproduces actual blended volume exactly!)
        if night_delivery_fee <= 0:
            paid_rate_orders = fd_orders_100
        elif night_delivery_fee >= 25.0:
            paid_rate_orders = ctrl_orders_100
        else:
            w = night_delivery_fee / 25.0
            paid_rate_orders = fd_orders_100 * (1.0 - w) + ctrl_orders_100 * w

        raw_city_orders = fd_orders_100 * fd_share + paid_rate_orders * (1.0 - fd_share)

        orig_stores = int(((engine.stores["city"] == city) & engine.stores["night_enabled_bool"]).sum())
        active_stores = int(city_store_counts.get(city, orig_stores))

        if active_stores == 0:
            store_mult = 0.0
        elif active_stores == orig_stores:
            store_mult = 1.0
        elif active_stores < orig_stores:
            # Store consolidation (e.g., 4 -> 2 hubs)
            removed_frac = (orig_stores - active_stores) / orig_stores
            max_loss = 1.0 - (hub_retention_pct / 100.0)
            store_mult = max(0.0, 1.0 - max_loss * (removed_frac / 0.5))
        else:
            # Night expansion beyond 4 stores (activating remaining 1-3 non-night stores per city)
            extra = active_stores - orig_stores
            store_mult = 1.0 + extra * (expansion_capture_per_extra_store_pct / 100.0)

        sim_orders = raw_city_orders * store_mult * (1.0 + demand_shock_pct / 100.0)
        avg_sim_vm = float(c_df["sim_vm"].mean())
        avg_sim_rider = float(c_df["sim_rider"].mean())

        sim_vm_tot = sim_orders * avg_sim_vm
        sim_fixed = active_stores * n_nights * sc_per_night
        sim_cm = sim_vm_tot - sim_fixed

        act_fixed = orig_stores * n_nights * engine.night_store_cost
        act_cm = (
            float(c_df["variable_margin"].sum())
            - float(c_df["refund_gmv_abs"].sum()) * (refund_absorption_pct / 100.0)
            - act_fixed
        )

        # Include day impact if user chose "All Orders (Night + Day)"
        c_day = post_day[post_day["city"] == city]
        c_day_act_cm = float(c_day["variable_margin"].sum()) - float(c_day["refund_gmv_abs"].sum()) * (refund_absorption_pct / 100.0)
        c_day_sim_cm = float(
            (
                c_day["net_revenue"]
                - c_day["rider_cost"] * rider_mult
                - engine.packaging_cost
                - c_day["refund_gmv_abs"] * (refund_absorption_pct / 100.0)
            ).sum()
        )

        opsn = (sim_orders / (active_stores * n_nights)) if active_stores > 0 else 0.0
        be_opsn = (sc_per_night / avg_sim_vm) if (active_stores > 0 and avg_sim_vm > 0) else 0.0

        tot_sim_night_orders += sim_orders
        tot_sim_night_vm += sim_vm_tot
        tot_sim_night_fixed += sim_fixed
        tot_sim_night_rider += sim_orders * avg_sim_rider

        if scope_daypart == "All Orders (Night + Day)":
            act_disp_cm = act_cm + c_day_act_cm
            sim_disp_cm = sim_cm + c_day_sim_cm
            disp_orders_act = int(len(c_df) + len(c_day))
            disp_orders_sim = round(sim_orders + len(c_day))
        else:
            act_disp_cm = act_cm
            sim_disp_cm = sim_cm
            disp_orders_act = int(len(c_df))
            disp_orders_sim = round(sim_orders)

        city_rows.append(
            {
                "City": city,
                "Active Night Stores": active_stores,
                "Actual 8-Wk Orders": disp_orders_act,
                "Simulated 8-Wk Orders": disp_orders_sim,
                "Night Ord / Store-Night": round(opsn, 2),
                "Break-Even / Store-Night": round(be_opsn, 1),
                "Sim Night VM / Ord (₹)": round(avg_sim_vm, 2),
                "Sim Night Store Cost (₹)": round(sim_fixed, 0),
                "Actual 8-Wk CM (₹)": round(act_disp_cm, 0),
                "Simulated 8-Wk CM (₹)": round(sim_disp_cm, 0),
                "Sim CM / Order (₹)": round(sim_disp_cm / disp_orders_sim, 2) if disp_orders_sim > 0 else 0.0,
                "Delta (Sim − Actual) (₹)": round(sim_disp_cm - act_disp_cm, 0),
            }
        )

    tot_sim_night_cm = tot_sim_night_vm - tot_sim_night_fixed

    if scope_daypart == "All Orders (Night + Day)":
        act_orders_out = base_night_orders + base_day_orders
        sim_orders_out = round(tot_sim_night_orders + base_day_orders)
        act_cm_out = base_night_cm + base_day_cm
        sim_cm_out = tot_sim_night_cm + sim_day_vm_tot
    else:
        act_orders_out = base_night_orders
        sim_orders_out = round(tot_sim_night_orders)
        act_cm_out = base_night_cm
        sim_cm_out = tot_sim_night_cm

    avg_night_vm = (tot_sim_night_vm / tot_sim_night_orders) if tot_sim_night_orders > 0 else 0.0

    return {
        "scope_daypart": scope_daypart,
        "assumptions": {
            "rider_cost_change_pct": rider_cost_change_pct,
            "night_delivery_fee": night_delivery_fee,
            "free_delivery_share_pct": free_delivery_share_pct,
            "eff_night_fee": eff_night_fee,
            "promo_policy": promo_policy,
            "store_cost_per_night": sc_per_night,
            "refund_absorption_pct": refund_absorption_pct,
            "demand_shock_pct": demand_shock_pct,
            "hub_retention_pct": hub_retention_pct,
            "expansion_capture_per_extra_store_pct": expansion_capture_per_extra_store_pct,
        },
        "city_table": pd.DataFrame(city_rows),
        "actual": {
            "orders_8w": act_orders_out,
            "cm_8w": act_cm_out,
            "cm_per_order": act_cm_out / act_orders_out if act_orders_out > 0 else 0.0,
            "cm_annualized": act_cm_out * annual_mult,
            "night_cm_8w": base_night_cm,
            "day_cm_8w": base_day_cm,
        },
        "simulated": {
            "orders_8w": sim_orders_out,
            "cm_8w": sim_cm_out,
            "cm_per_order": sim_cm_out / sim_orders_out if sim_orders_out > 0 else 0.0,
            "cm_annualized": sim_cm_out * annual_mult,
            "delta_8w": sim_cm_out - act_cm_out,
            "delta_annualized": (sim_cm_out - act_cm_out) * annual_mult,
            "night_cm_8w": tot_sim_night_cm,
            "day_cm_8w": sim_day_vm_tot,
            "active_night_stores": sum(int(city_store_counts.get(c, 4)) for c in engine.cities),
            "night_breakeven_opsn": (sc_per_night / avg_night_vm) if avg_night_vm > 0 else float("nan"),
        },
    }
