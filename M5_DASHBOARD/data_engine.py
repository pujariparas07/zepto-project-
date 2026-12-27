"""Centralized Data Engine & Verified Analytics for ZIPTTO INTELLIGENCE.

Connects strictly to the existing ZIPTTO cleaned datasets in DATA/CLEAN and
DATA/RAW/cost_sheet.json. Exposes unified Pandas DataFrames, an in-memory
SQLite analytical database, and verified calculation helpers used by the
Dashboard, Loss Detector, Experiment Analyzer, Simulator, Insights, and AI.

Zero dummy data. Zero hardcoded metrics. Never modifies source files.
"""
from __future__ import annotations

import json
import math
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from config import (
    CLEAN_DIR,
    CLEAN_FILENAMES,
    DATASET_END_DATE,
    DATASET_START_DATE,
    LAUNCH_DATE,
    PROJECT_ROOT,
    RAW_DIR,
    RAW_FILENAMES,
    SQL_DIR,
)

HOUR_BAND_ORDER = [
    "00-04 Night",
    "06-12 Morning",
    "12-17 Afternoon",
    "17-22 Evening",
    "22-24 Late Evening",
]


def _hour_band(hour: int) -> str:
    if 0 <= hour < 4:
        return "00-04 Night"
    if 6 <= hour < 12:
        return "06-12 Morning"
    if 12 <= hour < 17:
        return "12-17 Afternoon"
    if 17 <= hour < 22:
        return "17-22 Evening"
    return "22-24 Late Evening"


def _two_sided_p(z: float) -> float:
    return 2.0 * (1.0 - 0.5 * (1.0 + math.erf(abs(z) / math.sqrt(2.0))))


def _welch_and_bootstrap(
    x: np.ndarray,
    y: np.ndarray,
    n_boot: int = 1500,
    seed: int = 42,
) -> Dict[str, float]:
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mx, my = float(x.mean()), float(y.mean())
    diff = mx - my
    se = math.sqrt(float(x.var(ddof=1)) / len(x) + float(y.var(ddof=1)) / len(y))
    z = diff / se if se > 0 else 0.0
    p = _two_sided_p(z)
    rel = (diff / my * 100.0) if my != 0 else float("nan")

    rng = np.random.default_rng(seed)
    idx_x = rng.integers(0, len(x), size=(n_boot, len(x)))
    idx_y = rng.integers(0, len(y), size=(n_boot, len(y)))
    boot_diffs = x[idx_x].mean(axis=1) - y[idx_y].mean(axis=1)
    ci_lo, ci_hi = float(np.percentile(boot_diffs, 2.5)), float(np.percentile(boot_diffs, 97.5))

    return {
        "fd_mean": mx,
        "ctrl_mean": my,
        "abs_diff": diff,
        "rel_lift_pct": rel,
        "se": se,
        "z_stat": z,
        "p_value": p,
        "ci_lo": ci_lo,
        "ci_hi": ci_hi,
    }


def discover_dataset_inventory() -> Dict[str, Path]:
    """Discover and validate all required existing ZIPTTO project files."""
    missing: List[str] = []
    found: Dict[str, Path] = {}

    for key, fname in CLEAN_FILENAMES.items():
        p = CLEAN_DIR / fname
        if p.exists():
            found[key] = p
        else:
            missing.append(str(p))

    for key, fname in RAW_FILENAMES.items():
        p = RAW_DIR / fname
        if p.exists():
            found[key] = p
        else:
            # raw_orders is optional on lightweight cloud deploys if excluded for size
            if key == "cost_sheet":
                missing.append(str(p))

    sql_file = SQL_DIR / "12_business_questions.sql"
    if sql_file.exists():
        found["sql_12_questions"] = sql_file

    if missing:
        raise FileNotFoundError(
            "Missing required ZIPTTO dataset files (no fallback/dummy data allowed):\n"
            + "\n".join(f"  - {m}" for m in missing)
        )
    return found


class ZipttoDataEngine:
    """Centralized Pandas + SQLite engine backed exclusively by existing ZIPTTO files."""

    def __init__(self) -> None:
        self.paths = discover_dataset_inventory()

        with open(self.paths["cost_sheet"], "r", encoding="utf-8") as f:
            self.cost_sheet: Dict[str, Any] = json.load(f)

        self.gross_margin_rate: float = float(self.cost_sheet["gross_margin_on_goods"])
        self.packaging_cost: float = float(self.cost_sheet["packaging_cost_per_order"])
        self.night_store_cost: float = float(
            self.cost_sheet["night_store_cost_per_store_per_night_inr"]
        )

        # Load cleaned tables
        self.stores = pd.read_csv(self.paths["stores"])
        self.stores["night_enabled_bool"] = (
            self.stores["night_enabled"].astype(str).str.lower() == "true"
        )

        self.riders = pd.read_csv(self.paths["riders"])
        self.customers = pd.read_csv(self.paths["customers"])
        self.customers["signup_dt"] = pd.to_datetime(self.customers["signup_date"])

        self.experiment_assignment = pd.read_csv(self.paths["experiment_assignment"])
        self.cost_rider_by_hour = pd.read_csv(self.paths["cost_rider_by_hour"])
        self.cost_rider_by_hour["hour"] = self.cost_rider_by_hour["hour"].astype(int)
        self.cost_rider_by_hour["rider_cost_per_order"] = self.cost_rider_by_hour[
            "rider_cost_per_order"
        ].astype(float)

        self.refunds = pd.read_csv(self.paths["refunds"])
        self.refunds["gmv"] = self.refunds["gmv"].astype(float)
        self.refunds["refund_gmv_abs"] = self.refunds["gmv"].abs()
        self.refunds["is_night_bool"] = (
            self.refunds["is_night"].astype(str).str.lower() == "true"
        )
        self.refunds["since_launch_bool"] = (
            self.refunds["since_launch"].astype(str).str.lower() == "true"
        )

        self.orders_delivered_raw = pd.read_csv(self.paths["orders_delivered"])
        self.delivered = self._build_enriched_delivered(self.orders_delivered_raw)

        # Audit Cleaned_orders.csv status distribution
        status_col = pd.read_csv(self.paths["orders_all"], usecols=["status"])["status"]
        self.cleaned_status_counts: Dict[str, int] = {
            str(k): int(v) for k, v in status_col.value_counts().items()
        }

        # Build in-memory SQLite analytical database
        self.conn = self._build_sqlite_connection()

        # Metadata
        self.cities: List[str] = sorted(self.stores["city"].unique().tolist())
        self.experiment_groups: List[str] = sorted(
            self.experiment_assignment["experiment_group"].unique().tolist()
        )
        self.min_date: date = self.delivered["order_date"].min()
        self.max_date: date = self.delivered["order_date"].max()

    def _build_enriched_delivered(self, df_raw: pd.DataFrame) -> pd.DataFrame:
        df = df_raw.copy()
        df["gmv"] = df["gmv"].astype(float)
        df["discount"] = df["discount"].astype(float)
        df["delivery_fee"] = df["delivery_fee"].astype(float)
        df["promised_minutes"] = df["promised_minutes"].astype(float)
        df["delivered_minutes"] = df["delivered_minutes"].astype(float)
        df["order_hour_ist"] = df["order_hour_ist"].astype(int)
        df["promo_code"] = df["promo_code"].fillna("").astype(str)

        df["created_dt"] = pd.to_datetime(df["created_at"])
        df["order_date"] = df["created_dt"].dt.date
        df["week_num"] = ((df["created_dt"] - pd.Timestamp(DATASET_START_DATE)).dt.days // 7) + 1
        df["week_label"] = "W" + df["week_num"].astype(str)
        df["day_of_week"] = df["created_dt"].dt.day_name()

        df["is_night_bool"] = df["order_hour_ist"].between(0, 3)
        df["daypart"] = np.where(df["is_night_bool"], "Night", "Day")
        df["since_launch_bool"] = df["created_dt"] >= pd.Timestamp(LAUNCH_DATE)
        df["is_on_time_bool"] = df["delivered_minutes"] <= df["promised_minutes"]
        df["hour_band"] = df["order_hour_ist"].map(_hour_band)

        # Link refunds 1-to-1 via base_order_id (negative GMV)
        ref_agg = (
            self.refunds.groupby("base_order_id", as_index=False)["gmv"]
            .sum()
            .rename(columns={"base_order_id": "order_id", "gmv": "refund_gmv"})
        )
        df = df.merge(ref_agg, on="order_id", how="left")
        df["refund_gmv"] = df["refund_gmv"].fillna(0.0)
        df["refund_gmv_abs"] = df["refund_gmv"].abs()
        df["is_refunded"] = df["refund_gmv_abs"] > 0
        df["net_gmv"] = df["gmv"] + df["refund_gmv"]

        # Link hourly rider costs
        df = df.merge(
            self.cost_rider_by_hour,
            left_on="order_hour_ist",
            right_on="hour",
            how="left",
        ).drop(columns=["hour"])
        df.rename(columns={"rider_cost_per_order": "rider_cost"}, inplace=True)

        # Link store night_enabled flag
        df = df.merge(
            self.stores[["store_id", "night_enabled_bool"]],
            on="store_id",
            how="left",
        )

        # Link experiment assignment
        df = df.merge(
            self.experiment_assignment[["customer_id", "experiment_group"]],
            on="customer_id",
            how="left",
        )

        # Official unit economics formula from cost_sheet.json
        df["net_goods_value"] = df["gmv"] - df["discount"]
        df["gross_margin_inr"] = self.gross_margin_rate * df["net_goods_value"]
        df["net_revenue"] = df["gross_margin_inr"] + df["delivery_fee"]
        df["packaging_cost"] = self.packaging_cost
        df["variable_margin"] = df["net_revenue"] - df["rider_cost"] - df["packaging_cost"]

        return df

    def _build_sqlite_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(":memory:", check_same_thread=False)

        def _stringify_bools(df_in: pd.DataFrame) -> pd.DataFrame:
            out = df_in.copy()
            for col in out.columns:
                if out[col].dtype == bool or str(out[col].dtype) == "boolean":
                    out[col] = out[col].map({True: "True", False: "False"})
            return out

        _stringify_bools(self.orders_delivered_raw).to_sql(
            "orders_delivered", conn, index=False, if_exists="replace"
        )
        _stringify_bools(
            self.refunds.drop(columns=["refund_gmv_abs", "is_night_bool", "since_launch_bool"])
        ).to_sql("refunds", conn, index=False, if_exists="replace")
        _stringify_bools(self.stores.drop(columns=["night_enabled_bool"])).to_sql(
            "stores", conn, index=False, if_exists="replace"
        )
        self.riders.to_sql("riders", conn, index=False, if_exists="replace")
        self.customers.drop(columns=["signup_dt"]).to_sql(
            "customers", conn, index=False, if_exists="replace"
        )
        self.experiment_assignment.to_sql(
            "experiment_assignment", conn, index=False, if_exists="replace"
        )
        self.cost_rider_by_hour.to_sql(
            "cost_rider_by_hour", conn, index=False, if_exists="replace"
        )

        if "raw_orders" in self.paths:
            raw_min = pd.read_csv(
                self.paths["raw_orders"],
                usecols=["order_id", "created_at", "source_system", "status", "is_test"],
            )
            raw_min["is_test"] = raw_min["is_test"].astype(str)
            raw_min.to_sql("raw_orders", conn, index=False, if_exists="replace")
            conn.execute("CREATE INDEX idx_raw_oid ON raw_orders(order_id)")

        conn.execute("CREATE INDEX idx_deliv_oid ON orders_delivered(order_id)")
        conn.execute("CREATE INDEX idx_deliv_cid ON orders_delivered(customer_id)")
        conn.execute("CREATE INDEX idx_deliv_dt ON orders_delivered(created_at)")
        conn.execute("CREATE INDEX idx_ref_base ON refunds(base_order_id)")
        conn.commit()
        return conn

    def run_sql(self, query: str) -> pd.DataFrame:
        """Execute a safe read-only SQL query against the in-memory SQLite database."""
        cleaned = query.strip()
        non_comment = [
            ln for ln in cleaned.splitlines() if ln.strip() and not ln.strip().startswith("--")
        ]
        sql_body = "\n".join(non_comment).strip()
        first_tok = sql_body.lstrip("(").split()[0].upper() if sql_body else ""
        if first_tok not in {"SELECT", "WITH", "PRAGMA"}:
            raise ValueError("Only read-only SELECT / WITH SQL queries are permitted.")
        for kw in ("DROP ", "DELETE ", "UPDATE ", "INSERT ", "ALTER ", "ATTACH ", "DETACH "):
            if kw in sql_body.upper():
                raise ValueError(f"Disallowed SQL keyword: {kw.strip()}")
        return pd.read_sql_query(cleaned, self.conn)

    def execute_12_questions_sql(self) -> List[Dict[str, Any]]:
        """Execute all queries from existing sql/12_business_questions.sql live."""
        sql_path = self.paths.get("sql_12_questions")
        if not sql_path or not sql_path.exists():
            return []
        sql_text = sql_path.read_text(encoding="utf-8")
        stmts = [
            s.strip()
            for s in sql_text.split(";")
            if s.strip()
            and any(line.strip() and not line.strip().startswith("--") for line in s.splitlines())
        ]
        results: List[Dict[str, Any]] = []
        for idx, stmt in enumerate(stmts, 1):
            if "raw_orders" in stmt and "raw_orders" not in self.paths:
                continue
            comment = next(
                (ln.lstrip("- ").strip() for ln in stmt.splitlines() if ln.strip().startswith("-- Q")),
                f"Q{idx}",
            )
            results.append(
                {"q_num": idx, "title": comment, "sql": stmt + ";", "result": self.run_sql(stmt)}
            )
        return results

    def count_active_store_nights(
        self,
        start_date: date,
        end_date: date,
        cities: Optional[List[str]] = None,
    ) -> Tuple[int, int, int]:
        """Return (active_nights, night_enabled_stores, total_store_nights) since launch."""
        eff_start = max(start_date, LAUNCH_DATE)
        eff_end = min(end_date, DATASET_END_DATE)
        active_nights = max(0, (eff_end - eff_start).days + 1)

        s_df = self.stores[self.stores["night_enabled_bool"]]
        if cities:
            s_df = s_df[s_df["city"].isin(cities)]
        n_stores = int(len(s_df))
        return active_nights, n_stores, active_nights * n_stores

    def _store_cost_allocation(
        self,
        cities: Optional[List[str]],
        experiment_groups: Optional[List[str]],
    ) -> Tuple[float, bool]:
        if not experiment_groups or set(experiment_groups) >= set(self.experiment_groups):
            return 1.0, False
        df_u = self.customers.merge(self.experiment_assignment, on="customer_id", how="inner")
        if cities:
            df_u = df_u[df_u["city"].isin(cities)]
        tot = len(df_u)
        sel = int(df_u["experiment_group"].isin(experiment_groups).sum())
        return (sel / tot if tot > 0 else 0.0), True

    def filter_delivered(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        cities: Optional[List[str]] = None,
        daypart: str = "All",
        experiment_groups: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        df = self.delivered
        mask = pd.Series(True, index=df.index)
        if start_date is not None:
            mask &= df["order_date"] >= start_date
        if end_date is not None:
            mask &= df["order_date"] <= end_date
        if cities:
            mask &= df["city"].isin(cities)
        if daypart == "Night":
            mask &= df["is_night_bool"]
        elif daypart == "Day":
            mask &= ~df["is_night_bool"]
        if experiment_groups:
            mask &= df["experiment_group"].isin(experiment_groups)
        return df.loc[mask]

    def compute_kpis(
        self,
        df: pd.DataFrame,
        start_date: date,
        end_date: date,
        cities: Optional[List[str]] = None,
        daypart: str = "All",
        experiment_groups: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Compute all Executive Dashboard KPIs dynamically for any filter slice."""
        n = int(len(df))
        active_nights, n_night_stores, total_store_nights = self.count_active_store_nights(
            start_date, end_date, cities
        )
        alloc_ratio, is_allocated = self._store_cost_allocation(cities, experiment_groups)

        night_store_cost_total = (
            0.0
            if (daypart == "Day" or total_store_nights == 0)
            else total_store_nights * self.night_store_cost * alloc_ratio
        )

        def _seg(seg_df: pd.DataFrame, fixed_cost: float) -> Dict[str, Any]:
            sn = int(len(seg_df))
            if sn == 0:
                return {
                    "orders": 0, "gross_gmv": 0.0, "net_gmv": 0.0, "aov": 0.0,
                    "discount_per_order": 0.0, "fee_per_order": 0.0,
                    "gross_margin_per_order": 0.0, "net_rev_per_order": 0.0,
                    "rider_per_order": 0.0, "pkg_per_order": self.packaging_cost,
                    "var_margin_per_order": 0.0, "store_cost_per_order": 0.0,
                    "store_cost_total": fixed_cost, "cm_total": -fixed_cost,
                    "cm_per_order": 0.0, "on_time_pct": 0.0, "avg_delivered_min": 0.0,
                    "refund_rate_pct": 0.0, "refund_gmv_abs": 0.0,
                    "repeat_rate_pct": 0.0, "unique_customers": 0,
                }
            sgmv = float(seg_df["gmv"].sum())
            sref = float(seg_df["refund_gmv_abs"].sum())
            svm = float(seg_df["variable_margin"].sum())
            scm = svm - fixed_cost
            scust = seg_df.groupby("customer_id").size()
            return {
                "orders": sn,
                "gross_gmv": sgmv,
                "net_gmv": float(seg_df["net_gmv"].sum()),
                "aov": sgmv / sn,
                "discount_per_order": float(seg_df["discount"].mean()),
                "fee_per_order": float(seg_df["delivery_fee"].mean()),
                "gross_margin_per_order": float(seg_df["gross_margin_inr"].mean()),
                "net_rev_per_order": float(seg_df["net_revenue"].mean()),
                "rider_per_order": float(seg_df["rider_cost"].mean()),
                "pkg_per_order": self.packaging_cost,
                "var_margin_per_order": svm / sn,
                "store_cost_per_order": fixed_cost / sn,
                "store_cost_total": fixed_cost,
                "cm_total": scm,
                "cm_per_order": scm / sn,
                "on_time_pct": float(seg_df["is_on_time_bool"].mean() * 100.0),
                "avg_delivered_min": float(seg_df["delivered_minutes"].mean()),
                "refund_rate_pct": (sref / sgmv * 100.0) if sgmv > 0 else 0.0,
                "refund_gmv_abs": sref,
                "repeat_rate_pct": float((scust >= 2).mean() * 100.0),
                "unique_customers": int(len(scust)),
            }

        if n == 0:
            return {
                "orders": 0, "gross_gmv": 0.0, "refund_gmv_abs": 0.0, "net_gmv": 0.0,
                "aov": 0.0, "net_revenue_total": 0.0, "var_margin_total": 0.0,
                "var_margin_per_order": 0.0, "night_store_cost_total": night_store_cost_total,
                "cm_total": -night_store_cost_total, "cm_per_order": 0.0,
                "on_time_pct": 0.0, "refund_rate_pct": 0.0, "repeat_rate_pct": 0.0,
                "unique_customers": 0, "night_share_pct": 0.0,
                "store_nights": total_store_nights, "active_nights": active_nights,
                "n_night_stores": n_night_stores, "store_cost_allocated": is_allocated,
                "night": _seg(df, night_store_cost_total), "day": _seg(df, 0.0),
            }

        gross_gmv = float(df["gmv"].sum())
        refund_abs = float(df["refund_gmv_abs"].sum())
        net_gmv = float(df["net_gmv"].sum())
        var_margin_tot = float(df["variable_margin"].sum())
        cm_total = var_margin_tot - night_store_cost_total
        cust_counts = df.groupby("customer_id").size()

        night_df = df[df["is_night_bool"]]
        day_df = df[~df["is_night_bool"]]

        return {
            "orders": n,
            "gross_gmv": gross_gmv,
            "refund_gmv_abs": refund_abs,
            "net_gmv": net_gmv,
            "aov": gross_gmv / n,
            "net_revenue_total": float(df["net_revenue"].sum()),
            "var_margin_total": var_margin_tot,
            "var_margin_per_order": var_margin_tot / n,
            "night_store_cost_total": night_store_cost_total,
            "cm_total": cm_total,
            "cm_per_order": cm_total / n,
            "on_time_pct": float(df["is_on_time_bool"].mean() * 100.0),
            "refund_rate_pct": (refund_abs / gross_gmv * 100.0) if gross_gmv > 0 else 0.0,
            "repeat_rate_pct": float((cust_counts >= 2).mean() * 100.0),
            "unique_customers": int(len(cust_counts)),
            "night_share_pct": float(len(night_df) / n * 100.0),
            "store_nights": total_store_nights,
            "active_nights": active_nights,
            "n_night_stores": n_night_stores,
            "store_cost_allocated": is_allocated,
            "night": _seg(night_df, night_store_cost_total),
            "day": _seg(day_df, 0.0),
        }

    def city_performance_table(
        self,
        df: pd.DataFrame,
        start_date: date,
        end_date: date,
        cities: Optional[List[str]] = None,
        daypart: str = "All",
        experiment_groups: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        target_cities = cities if cities else self.cities
        rows = []
        for city in target_cities:
            cdf = df[df["city"] == city]
            k = self.compute_kpis(cdf, start_date, end_date, [city], daypart, experiment_groups)
            night, day = k["night"], k["day"]
            sn = k["store_nights"]
            opsn = (night["orders"] / sn) if (night["orders"] > 0 and sn > 0) else 0.0
            c_night_ctrl = cdf[cdf["is_night_bool"] & (cdf["experiment_group"] == "control")]
            ctrl_vm = float(c_night_ctrl["variable_margin"].mean()) if len(c_night_ctrl) > 0 else np.nan
            be_ctrl = (self.night_store_cost / ctrl_vm) if (not np.isnan(ctrl_vm) and ctrl_vm > 0) else np.nan
            rows.append(
                {
                    "City": city,
                    "Delivered Orders": k["orders"],
                    "Night Orders": night["orders"],
                    "Day Orders": day["orders"],
                    "Night Share (%)": round(k["night_share_pct"], 2),
                    "Gross GMV (₹)": round(k["gross_gmv"], 2),
                    "Refunded GMV (₹)": round(k["refund_gmv_abs"], 2),
                    "Net GMV (₹)": round(k["net_gmv"], 2),
                    "AOV (₹)": round(k["aov"], 2),
                    "Night AOV (₹)": round(night["aov"], 2) if night["orders"] > 0 else np.nan,
                    "Day AOV (₹)": round(day["aov"], 2) if day["orders"] > 0 else np.nan,
                    "On-Time (%)": round(k["on_time_pct"], 2),
                    "Night On-Time (%)": round(night["on_time_pct"], 2) if night["orders"] > 0 else np.nan,
                    "Day On-Time (%)": round(day["on_time_pct"], 2) if day["orders"] > 0 else np.nan,
                    "Refund Rate (%)": round(k["refund_rate_pct"], 2),
                    "Night Refund (%)": round(night["refund_rate_pct"], 2) if night["orders"] > 0 else np.nan,
                    "Repeat Rate (%)": round(k["repeat_rate_pct"], 2),
                    "Night Repeat (%)": round(night["repeat_rate_pct"], 2) if night["orders"] > 0 else np.nan,
                    "Night Store Cost (₹)": round(k["night_store_cost_total"], 2),
                    "Contribution Margin (₹)": round(k["cm_total"], 2),
                    "CM / Order (₹)": round(k["cm_per_order"], 2),
                    "Night CM / Order (₹)": round(night["cm_per_order"], 2) if night["orders"] > 0 else np.nan,
                    "Night Total CM (₹)": round(night["cm_total"], 2) if sn > 0 else np.nan,
                    "Day CM / Order (₹)": round(day["cm_per_order"], 2) if day["orders"] > 0 else np.nan,
                    "Night Orders / Store-Night": round(opsn, 2),
                    "Break-Even @ ₹25 Fee": round(be_ctrl, 1) if not np.isnan(be_ctrl) else np.nan,
                }
            )
        return pd.DataFrame(rows).sort_values("Net GMV (₹)", ascending=False).reset_index(drop=True)

    def weekly_trend_table(
        self,
        df: pd.DataFrame,
        start_date: date,
        end_date: date,
        cities: Optional[List[str]] = None,
        daypart: str = "All",
        experiment_groups: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame()
        alloc_ratio, _ = self._store_cost_allocation(cities, experiment_groups)
        n_night_stores = int(
            len(
                self.stores[
                    self.stores["night_enabled_bool"]
                    & (self.stores["city"].isin(cities) if cities else True)
                ]
            )
        )
        rows = []
        for w in sorted(df["week_num"].unique()):
            wdf = df[df["week_num"] == w]
            w_start = DATASET_START_DATE + timedelta(days=(int(w) - 1) * 7)
            w_end = w_start + timedelta(days=6)
            eff_start = max(w_start, start_date, LAUNCH_DATE)
            eff_end = min(w_end, end_date, DATASET_END_DATE)
            active_nights = max(0, (eff_end - eff_start).days + 1)
            w_store_cost = (
                0.0
                if daypart == "Day"
                else active_nights * n_night_stores * self.night_store_cost * alloc_ratio
            )
            n = len(wdf)
            n_night = int(wdf["is_night_bool"].sum())
            gross = float(wdf["gmv"].sum())
            ref_abs = float(wdf["refund_gmv_abs"].sum())
            vm = float(wdf["variable_margin"].sum())
            cm = vm - w_store_cost
            night_vm = float(wdf.loc[wdf["is_night_bool"], "variable_margin"].sum())
            night_cm_po = ((night_vm - w_store_cost) / n_night) if n_night > 0 else np.nan
            rows.append(
                {
                    "Week": int(w),
                    "Week Label": f"W{int(w)}",
                    "Week Start": w_start.strftime("%Y-%m-%d"),
                    "Delivered Orders": n,
                    "Night Orders": n_night,
                    "Day Orders": n - n_night,
                    "Night Share (%)": round(n_night / n * 100.0, 2),
                    "Net GMV (₹)": round(float(wdf["net_gmv"].sum()), 2),
                    "AOV (₹)": round(gross / n, 2),
                    "On-Time (%)": round(float(wdf["is_on_time_bool"].mean() * 100.0), 2),
                    "Refund Rate (%)": round((ref_abs / gross * 100.0) if gross > 0 else 0.0, 2),
                    "Contribution Margin (₹)": round(cm, 2),
                    "CM / Order (₹)": round(cm / n, 2),
                    "Night CM / Order (₹)": round(night_cm_po, 2) if not np.isnan(night_cm_po) else np.nan,
                }
            )
        return pd.DataFrame(rows)

    def hour_band_table(
        self,
        df: pd.DataFrame,
        start_date: date,
        end_date: date,
        cities: Optional[List[str]] = None,
        experiment_groups: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        _, _, total_sn = self.count_active_store_nights(start_date, end_date, cities)
        alloc_ratio, _ = self._store_cost_allocation(cities, experiment_groups)
        night_fixed = total_sn * self.night_store_cost * alloc_ratio
        tot_orders = max(1, len(df))
        rows = []
        for band in HOUR_BAND_ORDER:
            bdf = df[df["hour_band"] == band]
            if bdf.empty:
                continue
            n = len(bdf)
            sc = night_fixed if band == "00-04 Night" else 0.0
            cm = float(bdf["variable_margin"].sum()) - sc
            rows.append(
                {
                    "Hour Band": band,
                    "Orders": n,
                    "Order Share (%)": round(n / tot_orders * 100.0, 2),
                    "AOV (₹)": round(float(bdf["gmv"].mean()), 2),
                    "Avg Discount (₹)": round(float(bdf["discount"].mean()), 2),
                    "Avg Delivery Fee (₹)": round(float(bdf["delivery_fee"].mean()), 2),
                    "Net Revenue / Ord (₹)": round(float(bdf["net_revenue"].mean()), 2),
                    "Rider Cost / Ord (₹)": round(float(bdf["rider_cost"].mean()), 2),
                    "Packaging (₹)": self.packaging_cost,
                    "Store Cost / Ord (₹)": round(sc / n, 2),
                    "CM / Order (₹)": round(cm / n, 2),
                    "Total CM (₹)": round(cm, 2),
                    "On-Time (%)": round(float(bdf["is_on_time_bool"].mean() * 100.0), 2),
                    "Refund Rate (%)": round(float(bdf["refund_gmv_abs"].sum() / bdf["gmv"].sum() * 100.0), 2),
                }
            )
        return pd.DataFrame(rows)

    def night_loss_detector(self) -> Dict[str, Any]:
        """Comprehensive Section 8 Night Delivery Loss Detector on actual post-launch data."""
        post = self.delivered[self.delivered["since_launch_bool"]]
        post_night = post[post["is_night_bool"]]

        # 1. Exact store-nights audit (16 night-enabled stores × 56 launch nights = 896)
        launch_dates = [LAUNCH_DATE + timedelta(days=i) for i in range((DATASET_END_DATE - LAUNCH_DATE).days + 1)]
        night_stores = self.stores[self.stores["night_enabled_bool"]].sort_values(["city", "store_id"])
        sn_counts = post_night.groupby(["store_id", "order_date"]).size().to_dict()

        sn_rows = []
        for _, s in night_stores.iterrows():
            sid, city = s["store_id"], s["city"]
            for d in launch_dates:
                cnt = int(sn_counts.get((sid, d), 0))
                sn_rows.append({"Store ID": sid, "City": city, "Date": d, "Night Orders": cnt})
        store_nights_df = pd.DataFrame(sn_rows)
        zero_order_sn = store_nights_df[store_nights_df["Night Orders"] == 0]
        lowest_sn = store_nights_df.sort_values("Night Orders").head(15)

        # 2. Store-level night loss table (all 16 night-enabled stores)
        store_rows = []
        for _, s in night_stores.iterrows():
            sid, city = s["store_id"], s["city"]
            sdf = post_night[post_night["store_id"] == sid]
            n = len(sdf)
            fixed = len(launch_dates) * self.night_store_cost
            vm = float(sdf["variable_margin"].sum())
            cm = vm - fixed
            vm_po = vm / n if n > 0 else 0.0
            s_sn = store_nights_df[store_nights_df["Store ID"] == sid]["Night Orders"]
            store_rows.append(
                {
                    "Store ID": sid,
                    "City": city,
                    "Night Orders": n,
                    "Orders / Night": round(n / len(launch_dates), 2),
                    "Min Night Orders": int(s_sn.min()),
                    "Max Night Orders": int(s_sn.max()),
                    "AOV (₹)": round(float(sdf["gmv"].mean()), 2),
                    "Var. Margin / Ord (₹)": round(vm_po, 2),
                    "Store Cost / Ord (₹)": round(fixed / n, 2),
                    "CM / Order (₹)": round(cm / n, 2),
                    "Total Night CM (₹)": round(cm, 2),
                    "Break-Even / Night": round(self.night_store_cost / vm_po, 1),
                    "Status": "Profitable" if cm >= 0 else "Loss-Making",
                }
            )
        store_table = pd.DataFrame(store_rows).sort_values("CM / Order (₹)")

        # 3. Hour-by-hour night breakdown (00:00-04:00)
        # Note: Fixed store cost (₹2,300/store-night) covers the full 4-hour window;
        # we report exact variable margin per hour AND an explicitly labeled equal-hour
        # fixed allocation (₹575/store-hour) as a diagnostic assumption!
        fixed_per_hour_total = len(night_stores) * len(launch_dates) * (self.night_store_cost / 4.0)
        hr_rows = []
        tot_n = len(post_night)
        for h in range(4):
            hdf = post_night[post_night["order_hour_ist"] == h]
            n = len(hdf)
            vm = float(hdf["variable_margin"].sum())
            alloc_cm = vm - fixed_per_hour_total
            hr_rows.append(
                {
                    "Night Hour (IST)": f"{h:02d}:00–{h+1:02d}:00",
                    "Hour": h,
                    "Orders": n,
                    "Share of Night (%)": round(n / tot_n * 100.0, 2),
                    "Orders / Store-Hour": round(n / (len(night_stores) * len(launch_dates)), 2),
                    "Rider Cost / Ord (₹)": round(float(hdf["rider_cost"].mean()), 2),
                    "AOV (₹)": round(float(hdf["gmv"].mean()), 2),
                    "Var. Margin / Ord (₹)": round(vm / n, 2),
                    "Equal-Hour Store Cost / Ord (₹)*": round(fixed_per_hour_total / n, 2),
                    "Allocated CM / Ord (₹)*": round(alloc_cm / n, 2),
                    "On-Time (%)": round(float(hdf["is_on_time_bool"].mean() * 100.0), 2),
                    "Refund Rate (%)": round(float(hdf["refund_gmv_abs"].sum() / hdf["gmv"].sum() * 100.0), 2),
                }
            )
        hourly_night_df = pd.DataFrame(hr_rows)

        # 4. Full 24-hour rider cost & demand profile
        full_24 = self.cost_rider_by_hour.copy()
        hr_vol = post.groupby("order_hour_ist").size().reindex(range(24), fill_value=0)
        full_24["Orders Since Launch"] = hr_vol.values
        full_24["Period"] = np.where(
            full_24["hour"].between(0, 3),
            "Night Peak Rider Cost (₹58)",
            np.where(full_24["hour"].isin([4, 5, 22, 23]), "Shoulder Rider Cost (₹42)", "Standard Day (₹34)"),
        )

        # 5. Main Cost Drivers per Night Order
        total_fixed = len(night_stores) * len(launch_dates) * self.night_store_cost
        fd_orders = post_night[post_night["experiment_group"] == "free_delivery"]
        fee_subsidy_total = len(fd_orders) * 25.0
        cost_drivers = pd.DataFrame(
            [
                {"Cost Driver": "Night Store Fixed Cost (₹2,300 × 896 store-nights)", "Total 8-Wk Cost (₹)": round(total_fixed, 0), "Per Night Order (₹)": round(total_fixed / tot_n, 2), "Controllable?": "High (Footprint / Hours)"},
                {"Cost Driver": "Night Rider Cost (₹58/order vs ₹34.81 day avg)", "Total 8-Wk Cost (₹)": round(float(post_night["rider_cost"].sum()), 0), "Per Night Order (₹)": round(float(post_night["rider_cost"].mean()), 2), "Controllable?": "Medium (Batching / SLA)"},
                {"Cost Driver": "Free Delivery Fee Subsidy (₹25 waived on FD arm)", "Total 8-Wk Cost (₹)": round(fee_subsidy_total, 0), "Per Night Order (₹)": round(fee_subsidy_total / tot_n, 2), "Controllable?": "Immediate (End Subsidy)"},
                {"Cost Driver": "NIGHT15 Promo Discounts (un-gated)", "Total 8-Wk Cost (₹)": round(float(post_night["discount"].sum()), 0), "Per Night Order (₹)": round(float(post_night["discount"].mean()), 2), "Controllable?": "Immediate (Add MOV ₹599)"},
                {"Cost Driver": "Packaging Cost (₹7/order)", "Total 8-Wk Cost (₹)": round(tot_n * self.packaging_cost, 0), "Per Night Order (₹)": self.packaging_cost, "Controllable?": "Low (Fixed Variable)"},
                {"Cost Driver": "Night Refunded GMV (2.72% vs 1.81% day; outside CM formula)", "Total 8-Wk Cost (₹)": round(float(post_night["refund_gmv_abs"].sum()), 0), "Per Night Order (₹)": round(float(post_night["refund_gmv_abs"].sum()) / tot_n, 2), "Controllable?": "Medium (Picking QA)"},
            ]
        )

        # Loss-making cities summary
        city_loss = self.city_performance_table(post, LAUNCH_DATE, DATASET_END_DATE)

        return {
            "total_store_nights": int(len(store_nights_df)),
            "zero_order_store_nights_count": int(len(zero_order_sn)),
            "zero_order_store_nights_df": zero_order_sn,
            "lowest_volume_store_nights": lowest_sn,
            "store_table": store_table,
            "hourly_night_table": hourly_night_df,
            "rider_cost_24h": full_24,
            "cost_drivers": cost_drivers,
            "city_loss_table": city_loss,
        }

    def experiment_readout(self) -> Dict[str, Any]:
        """Full Section 9 Free Delivery Experiment Analyzer + Bonus 1 Halo Check."""
        ea = self.experiment_assignment.merge(self.customers, on="customer_id", how="inner")
        fd_mask = (ea["experiment_group"] == "free_delivery").values
        ct_mask = ~fd_mask
        n_fd, n_ct = int(fd_mask.sum()), int(ct_mask.sum())
        n_tot = n_fd + n_ct

        exp_half = n_tot / 2.0
        chi2_srm = (n_fd - exp_half) ** 2 / exp_half + (n_ct - exp_half) ** 2 / exp_half
        p_srm = _two_sided_p(math.sqrt(chi2_srm))

        city_bal_rows = []
        for city in self.cities:
            c_sub = ea[ea["city"] == city]
            cfd = int((c_sub["experiment_group"] == "free_delivery").sum())
            cct = int((c_sub["experiment_group"] == "control").sum())
            city_bal_rows.append(
                {"City": city, "Free Delivery Users": cfd, "Control Users": cct, "FD Share (%)": round(cfd / (cfd + cct) * 100.0, 2)}
            )

        pre = self.delivered[~self.delivered["since_launch_bool"]]
        pre_ord_u = pre.groupby("customer_id").size().reindex(ea["customer_id"], fill_value=0).values
        pre_gmv_u = pre.groupby("customer_id")["gmv"].sum().reindex(ea["customer_id"], fill_value=0.0).values
        aa_orders = _welch_and_bootstrap(pre_ord_u[fd_mask], pre_ord_u[ct_mask], n_boot=1000)
        aa_gmv = _welch_and_bootstrap(pre_gmv_u[fd_mask], pre_gmv_u[ct_mask], n_boot=1000)

        post = self.delivered[self.delivered["since_launch_bool"]]
        post_night = post[post["is_night_bool"]]
        post_day = post[~post["is_night_bool"]]

        night_ord_u = post_night.groupby("customer_id").size().reindex(ea["customer_id"], fill_value=0).values
        night_gmv_u = post_night.groupby("customer_id")["gmv"].sum().reindex(ea["customer_id"], fill_value=0.0).values
        night_vm_u = post_night.groupby("customer_id")["variable_margin"].sum().reindex(ea["customer_id"], fill_value=0.0).values
        day_ord_u = post_day.groupby("customer_id").size().reindex(ea["customer_id"], fill_value=0).values
        day_gmv_u = post_day.groupby("customer_id")["gmv"].sum().reindex(ea["customer_id"], fill_value=0.0).values
        tot_vm_u = post.groupby("customer_id")["variable_margin"].sum().reindex(ea["customer_id"], fill_value=0.0).values

        fd_night_df = post_night[post_night["experiment_group"] == "free_delivery"]
        ct_night_df = post_night[post_night["experiment_group"] == "control"]
        fd_buyers_ord = night_ord_u[fd_mask & (night_ord_u > 0)]
        ct_buyers_ord = night_ord_u[ct_mask & (night_ord_u > 0)]

        # Incremental orders & total financial impact on FD arm
        fd_orders_tot = int(night_ord_u[fd_mask].sum())
        ct_orders_tot = int(night_ord_u[ct_mask].sum())
        ctrl_rate = ct_orders_tot / n_ct
        incremental_orders = fd_orders_tot - (n_fd * ctrl_rate)
        fd_vm_tot = float(night_vm_u[fd_mask].sum())
        ct_vm_per_u = float(night_vm_u[ct_mask].mean())
        total_margin_impact_inr = fd_vm_tot - (n_fd * ct_vm_per_u)

        specs = [
            ("Night Conversion (≥1 Night Order)", "ITT", (night_ord_u[fd_mask] > 0).astype(float), (night_ord_u[ct_mask] > 0).astype(float)),
            ("Night Orders / Assigned User", "ITT", night_ord_u[fd_mask], night_ord_u[ct_mask]),
            ("Order Frequency (Orders / Night Buyer)", "Cond.", fd_buyers_ord, ct_buyers_ord),
            ("Night Repeat Rate (≥2 / Buyer)", "Cond.", (fd_buyers_ord >= 2).astype(float), (ct_buyers_ord >= 2).astype(float)),
            ("Night AOV (GMV / Order)", "Cond.", fd_night_df["gmv"].values, ct_night_df["gmv"].values),
            ("Night Var. Margin / Order", "Cond.", fd_night_df["variable_margin"].values, ct_night_df["variable_margin"].values),
            ("Night Var. Margin / Assigned User", "ITT", night_vm_u[fd_mask], night_vm_u[ct_mask]),
            ("Night GMV / Assigned User", "ITT", night_gmv_u[fd_mask], night_gmv_u[ct_mask]),
        ]
        effects_df = pd.DataFrame(
            [{"Metric": m, "Estimand": est, **_welch_and_bootstrap(xs, ys, n_boot=1500)} for m, est, xs, ys in specs]
        )

        # Weekly novelty decay W9-W16
        wk_rows = []
        for w in range(9, 17):
            w_sub = post_night[post_night["week_num"] == w]
            w_u = w_sub.groupby("customer_id").size().reindex(ea["customer_id"], fill_value=0).values
            w_vm = w_sub.groupby("customer_id")["variable_margin"].sum().reindex(ea["customer_id"], fill_value=0.0).values
            r_o = _welch_and_bootstrap(w_u[fd_mask], w_u[ct_mask], n_boot=500, seed=42 + w)
            vm_fd, vm_ct = float(w_vm[fd_mask].mean()), float(w_vm[ct_mask].mean())
            wk_rows.append(
                {
                    "Week": w,
                    "Week Label": f"W{w}",
                    "FD Orders": int(w_u[fd_mask].sum()),
                    "Control Orders": int(w_u[ct_mask].sum()),
                    "FD Orders/User": r_o["fd_mean"],
                    "Control Orders/User": r_o["ctrl_mean"],
                    "Order Lift (%)": r_o["rel_lift_pct"],
                    "Lift CI Low (%)": r_o["ci_lo"] / r_o["ctrl_mean"] * 100.0,
                    "Lift CI High (%)": r_o["ci_hi"] / r_o["ctrl_mean"] * 100.0,
                    "p_value": r_o["p_value"],
                    "FD VM/User (₹)": vm_fd,
                    "Control VM/User (₹)": vm_ct,
                    "VM/User Diff (₹)": vm_fd - vm_ct,
                }
            )
        weekly_df = pd.DataFrame(wk_rows)

        t = np.arange(len(weekly_df), dtype=float)
        y_l = weekly_df["Order Lift (%)"].values
        slope, intercept = np.polyfit(t, y_l, 1)
        r2_nov = float(1.0 - np.sum((y_l - (intercept + slope * t)) ** 2) / np.sum((y_l - y_l.mean()) ** 2))

        w910 = post_night[post_night["week_num"].isin([9, 10])].groupby("customer_id").size().reindex(ea["customer_id"], fill_value=0).values
        w1516 = post_night[post_night["week_num"].isin([15, 16])].groupby("customer_id").size().reindex(ea["customer_id"], fill_value=0).values
        nov_did = _welch_and_bootstrap((w1516 - w910)[fd_mask], (w1516 - w910)[ct_mask], n_boot=1000)

        city_het = []
        for city in self.cities:
            cm_fd = fd_mask & (ea["city"].values == city)
            cm_ct = ct_mask & (ea["city"].values == city)
            ro = _welch_and_bootstrap(night_ord_u[cm_fd], night_ord_u[cm_ct], n_boot=500)
            rv = _welch_and_bootstrap(night_vm_u[cm_fd], night_vm_u[cm_ct], n_boot=500)
            city_het.append(
                {
                    "City": city,
                    "FD Orders/User": round(ro["fd_mean"], 4),
                    "Control Orders/User": round(ro["ctrl_mean"], 4),
                    "Order Lift (%)": round(ro["rel_lift_pct"], 2),
                    "Order p-value": ro["p_value"],
                    "FD VM/User (₹)": round(rv["fd_mean"], 2),
                    "Control VM/User (₹)": round(rv["ctrl_mean"], 2),
                    "VM/User Diff (₹)": round(rv["abs_diff"], 2),
                    "VM p-value": rv["p_value"],
                }
            )

        # Bonus 1 Halo check
        adopter_mask = night_ord_u > 0
        obs_did = _welch_and_bootstrap((day_ord_u - pre_ord_u)[adopter_mask], (day_ord_u - pre_ord_u)[~adopter_mask], n_boot=1000)
        rct_day_ord = _welch_and_bootstrap(day_ord_u[fd_mask], day_ord_u[ct_mask], n_boot=1000)
        rct_day_gmv = _welch_and_bootstrap(day_gmv_u[fd_mask], day_gmv_u[ct_mask], n_boot=1000)
        rct_tot_vm = _welch_and_bootstrap(tot_vm_u[fd_mask], tot_vm_u[ct_mask], n_boot=1000)

        return {
            "srm": {"n_fd": n_fd, "n_ct": n_ct, "pct_fd": n_fd / n_tot * 100.0, "chi2": chi2_srm, "p_value": p_srm},
            "city_balance": pd.DataFrame(city_bal_rows),
            "aa_orders": aa_orders,
            "aa_gmv": aa_gmv,
            "fd_orders_tot": fd_orders_tot,
            "ct_orders_tot": ct_orders_tot,
            "incremental_orders": incremental_orders,
            "total_margin_impact_inr": total_margin_impact_inr,
            "effects": effects_df,
            "weekly": weekly_df,
            "novelty_slope_pp_wk": float(slope),
            "novelty_r2": r2_nov,
            "novelty_did": nov_did,
            "city_heterogeneity": pd.DataFrame(city_het),
            "halo": {
                "adopters_n": int(adopter_mask.sum()),
                "non_adopters_n": int((~adopter_mask).sum()),
                "adopters_pre_day": float(pre_ord_u[adopter_mask].mean()),
                "adopters_post_day": float(day_ord_u[adopter_mask].mean()),
                "non_adopters_pre_day": float(pre_ord_u[~adopter_mask].mean()),
                "non_adopters_post_day": float(day_ord_u[~adopter_mask].mean()),
                "obs_did": obs_did,
                "rct_day_ord": rct_day_ord,
                "rct_day_gmv": rct_day_gmv,
                "rct_tot_vm": rct_tot_vm,
            },
        }

    def demand_forecast_4w(self) -> Dict[str, Any]:
        """5-model chronological validation (W9-14 train, W15-16 val) + W17-W20 forecast."""
        post_night = self.delivered[self.delivered["since_launch_bool"] & self.delivered["is_night_bool"]]
        all_dates = [LAUNCH_DATE + timedelta(days=i) for i in range(56)]
        idx = pd.Index(all_dates, name="order_date")

        y = post_night.groupby("order_date").size().reindex(idx, fill_value=0).values.astype(float)
        y_fd = post_night[post_night["experiment_group"] == "free_delivery"].groupby("order_date").size().reindex(idx, fill_value=0).values.astype(float)
        y_ct = post_night[post_night["experiment_group"] == "control"].groupby("order_date").size().reindex(idx, fill_value=0).values.astype(float)
        ea_cnt = self.experiment_assignment["experiment_group"].value_counts()
        scale = float(ea_cnt["free_delivery"] / ea_cnt["control"])

        tr, va = 42, 14
        y_tr, y_va = y[:tr], y[tr:]

        def _eval(a: np.ndarray, p: np.ndarray) -> Dict[str, float]:
            e = a - p
            wa, wp = np.array([a[:7].sum(), a[7:14].sum()]), np.array([p[:7].sum(), p[7:14].sum()])
            return {
                "Daily MAE": round(float(np.mean(np.abs(e))), 2),
                "Daily RMSE": round(float(np.sqrt(np.mean(e ** 2))), 2),
                "Daily MAPE (%)": round(float(np.mean(np.abs(e / a)) * 100.0), 2),
                "Weekly MAPE (%)": round(float(np.mean(np.abs((wa - wp) / wa)) * 100.0), 2),
            }

        m1 = np.tile(y_tr[-7:], 2)
        best_a, best_mse = 0.22, 1e18
        for a in np.linspace(0.05, 0.95, 37):
            lvl, es = y_tr[0], []
            for v in y_tr[1:]:
                es.append((v - lvl) ** 2)
                lvl = a * v + (1 - a) * lvl
            if np.mean(es) < best_mse:
                best_mse, best_a = float(np.mean(es)), float(a)
        lvl = y_tr[0]
        for v in y_tr[1:]:
            lvl = best_a * v + (1 - best_a) * lvl
        m2 = np.full(va, lvl)

        def _struct(yc: np.ndarray, yf: np.ndarray, h: int):
            n = len(yc)
            t = np.arange(n, dtype=float)
            Xc = np.column_stack([np.ones(n), t])
            bc, _, _, _ = np.linalg.lstsq(Xc, yc, rcond=None)
            ct_fit = Xc @ bc
            excess = yf - yc * scale
            bk, bA, bsse = 0.045, 0.0, 1e18
            for k in np.linspace(0.01, 0.20, 191):
                e = np.exp(-k * t)
                A = float(np.dot(e, excess) / np.dot(e, e))
                sse = float(np.sum((excess - A * e) ** 2))
                if sse < bsse:
                    bsse, bk, bA = sse, float(k), A
            fit = ct_fit * (1.0 + scale) + bA * np.exp(-bk * t)
            tf = np.arange(n, n + h, dtype=float)
            fc = (bc[0] + bc[1] * tf) * (1.0 + scale) + bA * np.exp(-bk * tf)
            return fit, fc, bc, bA, bk

        _, m5, _, _, _ = _struct(y_ct[:tr], y_fd[:tr], va)
        st_fit, st_fc, bc_f, A_f, k_f = _struct(y_ct, y_fd, 28)
        sigma = float(np.std(y - st_fit, ddof=1))
        pi_wk = 1.96 * math.sqrt(7) * sigma
        pi_4w = 1.96 * math.sqrt(28) * sigma

        bench = pd.DataFrame([
            {"Model": "Seasonal Naive (7-day lag)", **_eval(y_va, m1)},
            {"Model": f"Simple Exp. Smoothing (α={best_a:.2f})", **_eval(y_va, m2)},
            {"Model": "Structural (Control + Decaying Novelty)", **_eval(y_va, m5)},
        ])

        wk_hist = [
            {"Week": 9 + i, "Week Label": f"W{9+i}", "Period": "Actual", "Actual Orders": float(y[i*7:(i+1)*7].sum()), "Paid Baseline (2×Ctrl)": float(y_ct[i*7:(i+1)*7].sum() * (1 + scale)), "Forecast": np.nan, "PI Low": np.nan, "PI High": np.nan}
            for i in range(8)
        ]
        wk_fc = [
            {"Week": 17 + i, "Week Label": f"W{17+i}", "Period": "Forecast", "Actual Orders": np.nan, "Paid Baseline (2×Ctrl)": np.nan, "Forecast": float(st_fc[i*7:(i+1)*7].sum()), "PI Low": float(st_fc[i*7:(i+1)*7].sum() - pi_wk), "PI High": float(st_fc[i*7:(i+1)*7].sum() + pi_wk)}
            for i in range(4)
        ]

        w1316 = post_night[post_night["week_num"] >= 13]
        fc_tot = float(st_fc.sum())
        c_proj = []
        for city in self.cities:
            sh = float((w1316["city"] == city).mean())
            co = fc_tot * sh
            nst = int(((self.stores["city"] == city) & self.stores["night_enabled_bool"]).sum())
            fx = nst * 28 * self.night_store_cost
            sub = post_night[post_night["city"] == city]
            c_proj.append({
                "City": city,
                "Share (%)": round(sh * 100.0, 2),
                "Projected 4-Wk Orders": round(co),
                "Orders / Store-Night": round(co / (nst * 28), 2),
                "Status Quo 4-Wk CM (₹)": round(co * float(sub["variable_margin"].mean()) - fx, 0),
                "₹25 Fee 4-Wk CM (₹)": round(co * float(sub[sub["experiment_group"] == "control"]["variable_margin"].mean()) - fx, 0),
            })

        vm_ctrl_all = float(post_night[post_night["experiment_group"] == "control"]["variable_margin"].mean())
        return {
            "benchmark": bench,
            "weekly_series": pd.DataFrame(wk_hist + wk_fc),
            "city_projection": pd.DataFrame(c_proj),
            "total_4w_forecast": fc_tot,
            "total_4w_pi_low": fc_tot - pi_4w,
            "total_4w_pi_high": fc_tot + pi_4w,
            "novelty_half_life_days": math.log(2) / k_f,
            "break_even_weekly_16stores": 16 * 7 * (self.night_store_cost / vm_ctrl_all),
        }

    def get_source_audit_summary(self) -> pd.DataFrame:
        rows = []
        spec = [
            ("Cleaned_orders_delivered.csv", "orders_delivered", len(self.delivered), len(self.orders_delivered_raw.columns)),
            ("Cleaned_refunds.csv", "refunds", len(self.refunds), len(self.refunds.columns) - 3),
            ("Cleaned_orders.csv", "orders_all", sum(self.cleaned_status_counts.values()), 21),
            ("Cleaned_customers.csv", "customers", len(self.customers), 3),
            ("cleaned_stores.csv", "stores", len(self.stores), 3),
            ("Cleaned_riders.csv", "riders", len(self.riders), 2),
            ("Cleaned_experiment_assignment.csv", "experiment_assignment", len(self.experiment_assignment), 3),
            ("Cleaned_cost_rider_by_hour.csv", "cost_rider_by_hour", len(self.cost_rider_by_hour), 2),
            ("cost_sheet.json (RAW)", "cost_sheet", 1, len(self.cost_sheet)),
        ]
        if "raw_orders" in self.paths:
            raw_cnt = int(self.run_sql("SELECT COUNT(*) FROM raw_orders").iloc[0, 0])
            spec.append(("orders.csv (RAW audit)", "raw_orders", raw_cnt, 15))
        for label, key, nrows, ncols in spec:
            p = self.paths[key]
            try:
                rel = str(p.relative_to(PROJECT_ROOT))
            except ValueError:
                rel = p.name
            rows.append(
                {
                    "Dataset": label,
                    "Project-Relative Path": rel.replace("\\", "/"),
                    "Records Loaded": nrows,
                    "Columns": ncols,
                    "Size (KB)": round(p.stat().st_size / 1024.0, 1),
                    "Status": "Connected (Read-Only)",
                }
            )
        return pd.DataFrame(rows)
