"""Zippto Night Owl (v1.1) — Reproducible Data Cleaning & SQLite Builder.

Reads raw files from `OWL/data/raw/` and generates:
  - `OWL/data/processed/orders_cleaned.csv`     (335,647 non-test unique rows)
  - `OWL/data/processed/orders_delivered.csv`   (316,981 delivered orders with enriched metrics)
  - `OWL/data/processed/refunds_cleaned.csv`    (10,005 refund rows linked to parent orders)
  - `OWL/data/processed/store_nights_grid.csv`  (896 night-enabled store-nights since launch)
  - `OWL/data/processed/zippto_night_owl.db`    (SQLite DB for SQL reproducibility)

All business definitions strictly follow `questions.md`, `cost_sheet.json`, and
`cost_rider_by_hour.csv`.
"""

import json
import os
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw"
PROC_DIR = BASE_DIR / "processed"
PROC_DIR.mkdir(parents=True, exist_ok=True)

LAUNCH_IST = pd.Timestamp("2026-09-28 00:00:00")
WEEK1_START = pd.Timestamp("2026-08-03 00:00:00")
LAST_DATE = pd.Timestamp("2026-11-22")

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def build_datasets() -> dict:
    # 1. Load raw tables
    orders_raw = pd.read_csv(RAW_DIR / "orders.csv", dtype=str, keep_default_na=False)
    customers = pd.read_csv(RAW_DIR / "customers.csv")
    stores = pd.read_csv(RAW_DIR / "stores.csv")
    riders = pd.read_csv(RAW_DIR / "riders.csv")
    experiment = pd.read_csv(RAW_DIR / "experiment_assignment.csv")
    rider_cost = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv")
    with open(RAW_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    total_raw_rows = len(orders_raw)

    # 2. Standardize city spellings & parse mixed UTC / IST timestamps
    df = orders_raw.copy()
    raw_city_norm = df["city"].str.strip().str.lower()
    unmapped = set(raw_city_norm) - set(CITY_MAP.keys())
    if unmapped:
        raise ValueError(f"Unmapped city values found: {unmapped}")
    df["city_clean"] = raw_city_norm.map(CITY_MAP)
    raw_city_fixed = int((df["city"] != df["city_clean"]).sum())

    ends_z = df["created_at"].str.strip().str.endswith("Z")
    raw_utc_rows = int(ends_z.sum())
    assert (ends_z == (df["source_system"].str.strip() == "legacy_pos")).all(), (
        "Expected 1:1 mapping between UTC 'Z' suffix and legacy_pos"
    )

    dt_utc = pd.to_datetime(df.loc[ends_z, "created_at"], format="%Y-%m-%dT%H:%M:%SZ") + pd.Timedelta(
        hours=5, minutes=30
    )
    dt_ist = pd.to_datetime(df.loc[~ends_z, "created_at"], format="%Y-%m-%d %H:%M:%S")
    df["created_at_ist"] = pd.NaT
    df.loc[ends_z, "created_at_ist"] = dt_utc
    df.loc[~ends_z, "created_at_ist"] = dt_ist
    assert df["created_at_ist"].isna().sum() == 0, "Timestamp parsing produced nulls"

    # 3. Verify zero business-field conflicts among duplicate order_ids, then deduplicate
    df["city"] = df["city_clean"]
    df.drop(columns=["city_clean"], inplace=True)
    df["created_at_raw"] = orders_raw["created_at"]
    df["was_utc"] = ends_z.astype(int)
    df["created_at"] = df["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")

    dup_mask = df.duplicated(subset=["order_id"], keep=False)
    check_cols = [
        "customer_id", "store_id", "rider_id", "city", "created_at",
        "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test",
    ]
    conflicts = (df.loc[dup_mask].groupby("order_id")[check_cols].nunique() > 1).any(axis=1).sum()
    assert conflicts == 0, f"Found {conflicts} conflicting duplicate order_ids!"

    # Deterministic tie-breaker: prefer app over legacy_pos
    df["src_rank"] = (df["source_system"] != "app").astype(int)
    df_dedup = (
        df.sort_values(["order_id", "src_rank"])
        .drop_duplicates(subset=["order_id"], keep="first")
        .drop(columns=["src_rank"])
        .copy()
    )
    duplicate_rows_removed = total_raw_rows - len(df_dedup)

    # 4. Exclude test orders (verified 100% consistent across is_test, order_id prefix 'T', customer_id 'C_TEST_QA')
    is_test_bool = df_dedup["is_test"].str.lower() == "true"
    assert (is_test_bool == df_dedup["order_id"].str.startswith("T")).all()
    assert (is_test_bool == (df_dedup["customer_id"] == "C_TEST_QA")).all()
    unique_test_removed = int(is_test_bool.sum())

    df_clean = df_dedup.loc[~is_test_bool].copy()
    for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
        df_clean[col] = pd.to_numeric(df_clean[col], errors="coerce")
    df_clean["is_test"] = False

    # Referential integrity checks
    assert set(df_clean["customer_id"]).issubset(set(customers["customer_id"]))
    assert set(df_clean["store_id"]).issubset(set(stores["store_id"]))
    assert set(df_clean["rider_id"]).issubset(set(riders["rider_id"]))

    # 5. Split DELIVERED, REFUNDED, CANCELLED & link refunds to parent delivered orders
    # CRITICAL: Every refund row is stamped exactly +6.0 hours after its parent order.
    # Therefore, refund time-of-day (night/day) and since_launch MUST inherit from parent order_id.
    deliv = df_clean.loc[df_clean["status"] == "DELIVERED"].copy()
    ref = df_clean.loc[df_clean["status"] == "REFUNDED"].copy()
    canc = df_clean.loc[df_clean["status"] == "CANCELLED"].copy()

    assert ref["order_id"].str.endswith("-R").all(), "Unexpected refund order_id format"
    ref["base_order_id"] = ref["order_id"].str.slice(0, -2)
    assert set(ref["base_order_id"]).issubset(set(deliv["order_id"])), "Orphan refund found!"
    assert ref["base_order_id"].is_unique, "Multiple refund rows for one parent order!"

    parent_lookup = deliv[
        ["order_id", "created_at", "created_at_ist", "city", "store_id", "gmv"]
    ].rename(
        columns={
            "order_id": "base_order_id",
            "created_at": "parent_created_at_ist",
            "created_at_ist": "parent_dt_ist",
            "city": "parent_city",
            "store_id": "parent_store_id",
            "gmv": "parent_gmv",
        }
    )
    ref = ref.merge(parent_lookup, on="base_order_id", how="left")
    assert (ref["city"] == ref["parent_city"]).all()
    assert (ref["store_id"] == ref["parent_store_id"]).all()

    ref["order_date_ist"] = ref["parent_dt_ist"].dt.strftime("%Y-%m-%d")
    ref["order_hour_ist"] = ref["parent_dt_ist"].dt.hour
    ref["is_night"] = ref["order_hour_ist"].isin([0, 1, 2, 3]).astype(int)
    ref["since_launch"] = (ref["parent_dt_ist"] >= LAUNCH_IST).astype(int)
    ref["refund_gmv_abs"] = -ref["gmv"]

    # Helper fields on delivered and cancelled
    for frame in (deliv, canc):
        frame["base_order_id"] = frame["order_id"]
        frame["order_date_ist"] = frame["created_at_ist"].dt.strftime("%Y-%m-%d")
        frame["order_hour_ist"] = frame["created_at_ist"].dt.hour
        frame["is_night"] = frame["order_hour_ist"].isin([0, 1, 2, 3]).astype(int)
        frame["since_launch"] = (frame["created_at_ist"] >= LAUNCH_IST).astype(int)

    deliv["week_num"] = ((deliv["created_at_ist"] - WEEK1_START).dt.days // 7) + 1
    deliv["is_on_time"] = (deliv["delivered_minutes"] <= deliv["promised_minutes"]).astype(int)
    canc["week_num"] = ((canc["created_at_ist"] - WEEK1_START).dt.days // 7) + 1
    canc["is_on_time"] = np.nan
    ref["week_num"] = ((ref["parent_dt_ist"] - WEEK1_START).dt.days // 7) + 1
    ref["is_on_time"] = np.nan

    # 6. Enrich delivered orders with linked refund GMV, costs, store-night grid & experiment group
    deliv = deliv.merge(
        ref[["base_order_id", "refund_gmv_abs"]].rename(
            columns={"base_order_id": "order_id", "refund_gmv_abs": "refund_gmv"}
        ),
        on="order_id",
        how="left",
    )
    deliv["refund_gmv"] = deliv["refund_gmv"].fillna(0.0)
    deliv["is_refunded"] = (deliv["refund_gmv"] > 0).astype(int)
    deliv["net_gmv"] = deliv["gmv"] - deliv["refund_gmv"]

    # Join rider cost, store night_enabled, customer signup, experiment group
    deliv = deliv.merge(
        rider_cost.rename(columns={"hour": "order_hour_ist"}),
        on="order_hour_ist",
        how="left",
    )
    deliv = deliv.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
    deliv["night_enabled"] = deliv["night_enabled"].astype(int)
    deliv = deliv.merge(experiment[["customer_id", "experiment_group"]], on="customer_id", how="left")

    # Build complete night-enabled store-night calendar grid since launch (explicitly catches 0-order store-nights)
    launch_dates = pd.date_range(LAUNCH_IST.normalize(), LAST_DATE, freq="D").strftime("%Y-%m-%d")
    night_stores = stores.loc[stores["night_enabled"] == True, ["store_id", "city"]].copy()
    grid = (
        night_stores.assign(_k=1)
        .merge(pd.DataFrame({"order_date_ist": launch_dates, "_k": 1}), on="_k")
        .drop(columns=["_k"])
    )

    sn_orders = (
        deliv.loc[(deliv["since_launch"] == 1) & (deliv["is_night"] == 1)]
        .groupby(["store_id", "order_date_ist"])
        .size()
        .reset_index(name="night_orders")
    )
    grid = grid.merge(sn_orders, on=["store_id", "order_date_ist"], how="left")
    grid["night_orders"] = grid["night_orders"].fillna(0).astype(int)
    grid["night_store_cost_inr"] = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    grid["cost_per_order_inr"] = np.where(
        grid["night_orders"] > 0, grid["night_store_cost_inr"] / grid["night_orders"], np.nan
    )
    grid["week_num"] = ((pd.to_datetime(grid["order_date_ist"]) - WEEK1_START).dt.days // 7) + 1

    # Financial metrics per cost_sheet.json
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])

    deliv = deliv.merge(
        grid[["store_id", "order_date_ist", "night_orders", "cost_per_order_inr"]],
        on=["store_id", "order_date_ist"],
        how="left",
    )
    deliv["gmv_after_discount"] = deliv["gmv"] - deliv["discount"]
    deliv["gross_margin_goods"] = gm_rate * deliv["gmv_after_discount"]
    deliv["net_revenue"] = deliv["gross_margin_goods"] + deliv["delivery_fee"]
    deliv["packaging_cost"] = pkg_cost
    deliv["night_store_cost"] = np.where(
        (deliv["since_launch"] == 1) & (deliv["is_night"] == 1),
        deliv["cost_per_order_inr"].fillna(0.0),
        0.0,
    )
    deliv["variable_cm"] = deliv["net_revenue"] - deliv["rider_cost_per_order"] - deliv["packaging_cost"]
    deliv["contribution_margin"] = deliv["variable_cm"] - deliv["night_store_cost"]
    deliv["contribution_margin_ref22"] = (
        gm_rate * (deliv["net_gmv"] - deliv["discount"])
        + deliv["delivery_fee"]
        - deliv["rider_cost_per_order"]
        - deliv["packaging_cost"]
        - deliv["night_store_cost"]
    )
    deliv.drop(columns=["night_orders", "cost_per_order_inr"], inplace=True)

    # Hour band classification for M2
    def hour_band(h: int) -> str:
        if 0 <= h < 4:
            return "Night (00:00-04:00)"
        if 6 <= h < 12:
            return "Morning (06:00-12:00)"
        if 12 <= h < 17:
            return "Afternoon (12:00-17:00)"
        if 17 <= h < 22:
            return "Evening Peak (17:00-22:00)"
        return "Late Evening (22:00-24:00)"

    deliv["hour_band"] = deliv["order_hour_ist"].map(hour_band)

    # Sort deterministically
    clean_cols = [
        "order_id", "base_order_id", "customer_id", "store_id", "rider_id", "city",
        "created_at", "source_system", "was_utc", "status", "gmv", "discount",
        "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes",
        "is_test", "order_date_ist", "order_hour_ist", "week_num", "is_night",
        "since_launch", "is_on_time",
    ]
    orders_cleaned = pd.concat(
        [deliv[clean_cols], ref[clean_cols], canc[clean_cols]], ignore_index=True
    ).sort_values(["created_at", "order_id"])

    deliv_export_cols = clean_cols + [
        "hour_band", "night_enabled", "experiment_group",
        "refund_gmv", "is_refunded", "net_gmv",
        "gmv_after_discount", "gross_margin_goods", "net_revenue",
        "rider_cost_per_order", "packaging_cost", "night_store_cost",
        "variable_cm", "contribution_margin", "contribution_margin_ref22",
    ]
    deliv = deliv.sort_values(["created_at", "order_id"])

    ref_export_cols = clean_cols + ["parent_created_at_ist", "parent_gmv", "refund_gmv_abs"]
    ref = ref.sort_values(["created_at", "order_id"])

    # 7. Export processed CSVs
    orders_cleaned.to_csv(PROC_DIR / "orders_cleaned.csv", index=False)
    deliv[deliv_export_cols].to_csv(PROC_DIR / "orders_delivered.csv", index=False)
    ref[ref_export_cols].to_csv(PROC_DIR / "refunds_cleaned.csv", index=False)
    grid.to_csv(PROC_DIR / "store_nights_grid.csv", index=False)

    # 8. Build SQLite database (contains BOTH raw & cleaned tables so every SQL query is 100% reproducible)
    db_path = PROC_DIR / "zippto_night_owl.db"
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        orders_raw.to_sql("raw_orders", conn, index=False, if_exists="replace")
        customers.to_sql("customers", conn, index=False, if_exists="replace")
        stores_sql = stores.copy()
        stores_sql["night_enabled"] = stores_sql["night_enabled"].astype(int)
        stores_sql.to_sql("stores", conn, index=False, if_exists="replace")
        riders.to_sql("riders", conn, index=False, if_exists="replace")
        experiment.to_sql("experiment_assignment", conn, index=False, if_exists="replace")
        rider_cost.to_sql("cost_rider_by_hour", conn, index=False, if_exists="replace")
        pd.DataFrame([cost_sheet]).to_sql("cost_sheet", conn, index=False, if_exists="replace")

        orders_cleaned.to_sql("orders_cleaned", conn, index=False, if_exists="replace")
        deliv[deliv_export_cols].to_sql("orders_delivered", conn, index=False, if_exists="replace")
        ref[ref_export_cols].to_sql("refunds_cleaned", conn, index=False, if_exists="replace")
        grid.to_sql("store_nights_grid", conn, index=False, if_exists="replace")

        # Create helpful indexes for fast SQL queries
        cur = conn.cursor()
        cur.execute("CREATE INDEX idx_raw_oid ON raw_orders(order_id);")
        cur.execute("CREATE INDEX idx_deliv_sl_night ON orders_delivered(since_launch, is_night, city);")
        cur.execute("CREATE INDEX idx_deliv_cust ON orders_delivered(customer_id);")
        cur.execute("CREATE INDEX idx_deliv_store_dt ON orders_delivered(store_id, order_date_ist);")
        cur.execute("CREATE INDEX idx_ref_base ON refunds_cleaned(base_order_id);")
        cur.execute("CREATE INDEX idx_exp_cust ON experiment_assignment(customer_id);")
        conn.commit()
    finally:
        conn.close()

    # Reconciliation assertions
    expected_nsc = len(grid) * float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    actual_nsc = deliv["night_store_cost"].sum()
    assert abs(expected_nsc - actual_nsc) < 1e-6, f"Store cost mismatch: {expected_nsc} vs {actual_nsc}"

    summary = {
        "raw_rows": total_raw_rows,
        "raw_utc_rows": raw_utc_rows,
        "raw_city_standardized": raw_city_fixed,
        "duplicate_rows_removed": duplicate_rows_removed,
        "unique_test_orders_removed": unique_test_removed,
        "cleaned_total_rows": len(orders_cleaned),
        "cleaned_delivered": len(deliv),
        "cleaned_refunded": len(ref),
        "cleaned_cancelled": len(canc),
        "store_nights_total": len(grid),
        "store_nights_zero_orders": int((grid["night_orders"] == 0).sum()),
        "total_night_store_cost_inr": expected_nsc,
    }
    with open(PROC_DIR / "cleaning_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("=== DATA PREPARATION COMPLETE ===")
    for k, v in summary.items():
        print(f"  {k:30s}: {v:,.2f}" if isinstance(v, float) else f"  {k:30s}: {v:,}")
    print(f"SQLite DB written to: {db_path}")
    return summary


if __name__ == "__main__":
    build_datasets()
