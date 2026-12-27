# Zippto Night Owl (v1.1) — Analytical Methodology & Engineering Documentation

## 1. Scope & Architecture
This submission delivers a complete, reproducible analytics pipeline covering **M2 (Unit Economics)**, **M3 (12 Business Questions)**, **M4 (Experiment Readout)**, **M6 (One-Page CFO Decision Memo)**, **M7 (AI Judgment)**, and **Bonus Analysis (Bonus A & Bonus B)** inside `Desktop/OWL`. In accordance with project scope, separate M1 and M5 deliverables were strictly skipped, while all required data cleaning and validation logic is executed reproducibly inside `data/prepare_data.py` and documented below.

### Single Source of Truth Architecture
- **Raw Data (`data/raw/`):** Unmodified Zippto Night Owl v1.1 CSV/JSON source files (`340,249` raw order rows, `42,000` customers, `28` stores, `240` riders, `42,000` experiment assignments, `cost_sheet.json`, `cost_rider_by_hour.csv`).
- **Automated Cleaning & Database Build (`data/prepare_data.py`):** Deterministic Python script that cleans raw data, runs referential integrity and numerical assertions, exports cleaned CSVs (`data/processed/`), and builds a local **SQLite analytical database (`data/processed/zippto_night_owl.db`)** containing both raw and cleaned tables.
- **SQL-Pandas Reconciliation:** Every `.sql` file (`M2_Unit_Economics/unit_economics.sql`, `M3_Business_Questions/12_business_questions.sql`, `M4_Experiment_Readout/experiment_analysis.sql`) executes directly against `zippto_night_owl.db` inside its corresponding Jupyter notebook and is asserted to match independent Pandas calculations.

---

## 2. Internal Data Cleaning & Validation Pipeline

| Stage | Transformation / Check | Exact Observed Impact |
|---|---|---|
| **1. Raw Ingestion** | Load `orders.csv` as strings to prevent premature type coercion. | `340,249` raw rows spanning 16 weeks (`3 Aug 2026 – 22 Nov 2026 IST`). |
| **2. Timezone Normalization** | Identify ISO-8601 UTC rows (`created_at` ending in `'Z'`), shift by `+05:30` to IST, and parse local IST rows (`YYYY-MM-DD HH:MM:SS`). | **`102,224` raw UTC rows (`30.04%`)** converted to IST — matching `source_system = 'legacy_pos'` 1-to-1. |
| **3. City Standardization** | Trim whitespace, lowercase, and map 9 non-canonical variants (`Bangalore`, `BLR`, `bengaluru `, `Bombay`, `mumbai`, `Gurgaon`, `gurugram`, `Hyd`, `hyderabad `) to canonical cities. | **`102,359` raw rows** standardized to `Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`; 100% matched `stores.csv` and `riders.csv`. |
| **4. Deduplication** | Group by `order_id` post-normalization; verify **0 conflicts** across all business columns; collapse duplicates deterministically preferring `source_system = 'app'`. | **`3,702` duplicate rows removed** (`3,477` DELIVERED, `123` REFUNDED, `102` CANCELLED; `3,685` non-test + `17` test). |
| **5. Test Order Exclusion** | Remove QA test records (100% identical across `is_test = True`, `order_id` starting with `'T'`, and `customer_id = 'C_TEST_QA'`). | **`900` unique test orders removed** (`917` raw test rows: `870` DELIVERED, `30` CANCELLED). |
| **6. Status Split & Refund Parent Linking** | Split into `DELIVERED` (`316,981`), `REFUNDED` (`10,005`), and `CANCELLED` (`8,661`). Join every refund row (`Oxxxxxxx-R`) 1:1 to its parent delivered order via `base_order_id = REPLACE(order_id, '-R', '')`. | **Critical Discovery:** Every single refund row is stamped **exactly `+6.0` hours after its parent order**. Linking to parent order prevents `1,357` night refunds from misclassifying as daytime (`06:00–09:59 IST`), `1,459` evening refunds from bleeding into night hours, and `33` Sept 27 evening refunds from crossing into post-launch. |
| **7. Referential Integrity** | Assert zero orphan `customer_id`, `store_id`, `rider_id`, zero negative GMV on delivered orders, and `0 <= discount <= gmv`. | All assertions passed cleanly (`0` violations). |

---

## 3. Core Business Definitions & Economic Formulas

- **Night Window:** `00:00:00 – 03:59:59 IST` (`order_hour_ist IN (0, 1, 2, 3)`). Verified empirically: zero delivered orders occur at `04:00:00` or during `04:00–05:59 IST`; night hours align 1-to-1 with `promised_minutes = 15` and `rider_cost_per_order = ₹58`.
- **Day Window:** All other hours (`06:00:00 – 23:59:59 IST`; `promised_minutes = 10`, `delivery_fee = ₹15`, `rider_cost_per_order = ₹34` for 06:00–21:59 and `₹42` for 22:00–23:59).
- **Since Launch:** `created_at_ist >= '2026-09-28 00:00:00'` (Weeks 9–16, `56` calendar days through `2026-11-22 23:59:59 IST`).
- **On-Time Delivery:** `delivered_minutes <= promised_minutes`.
- **Net GMV:** `GMV - Refunded GMV` (linked via `base_order_id`).
- **Net Revenue after Discounts (`cost_sheet.json`):**
  $$\text{Net Revenue} = 0.22 \times (\text{GMV} - \text{Discount}) + \text{Delivery Fee}$$
  *(78% of post-discount GMV represents grocery COGS; Zippto retains a 22% gross margin on goods plus delivery fee).*
- **Variable Contribution Margin:**
  $$\text{Variable CM} = \text{Net Revenue} - \text{Rider Cost} - ₹7.00\text{ (Packaging)}$$
- **Fully-Loaded Contribution Margin:**
  $$\text{Contribution Margin} = \text{Variable CM} - \text{Night Store Cost}$$
- **Zero-Order Store-Night Accounting:** Both SQL (via recursive date-series `CROSS JOIN`) and Python construct the complete `16 night-enabled stores × 56 launch nights = 896 store-nights` calendar grid (`896 × ₹2,300 = ₹2,060,800` total fixed night store cost). Every store-night's `₹2,300` cost is included regardless of order volume. Empirical audit verified **`0` zero-order store-nights** (minimum = `10` orders/store-night in Gurugram), while **`55` of `3,584` store-night-hours** (44 in Hour 03:00–04:00 IST) recorded zero orders. For hourly analysis in M2, we report **both** the `cost_sheet.json` store-night spread (`₹2,300 / orders_in_store_night`) and the equal hourly capacity view (`₹575 / store-hour`) to highlight dead-hour margin drag.
- **Refund Margin Sensitivity:** Primary Contribution Margin adheres strictly to `cost_sheet.json` and `questions.md` Q6. As a financial sensitivity check, M2 also reports refund-adjusted CM at 22% goods-margin impact (`-₹24.36/night order` vs `-₹21.52/night order` primary) and 100% perishable write-off (`-₹34.44/night order`).

---

## 4. Experiment Inference Methodology (M4)
- **Unit of Analysis:** Assigned customer (`N = 42,000`: `21,098` `free_delivery`, `20,902` `control`) under Intention-to-Treat (ITT), using `LEFT JOIN` so non-ordering assigned users contribute `0`.
- **Randomization Verification:** Sample Ratio Mismatch (Chi-square goodness-of-fit), City Chi-square contingency test, and pre-launch (Weeks 1–8) Standardized Mean Differences (SMD) + Welch t-tests across 7 behavioral/tenure covariates. All `|SMD| <= 0.031` (well within strict `< 0.05` balance bands). Minor high-power differences in `pre_active` (`p = 0.0017`) and `tenure_days` (`p = 0.0088`) are stress-tested via HC3-robust OLS covariate adjustment controlling for all pre-launch covariates and city fixed effects.
- **Hypothesis Tests & Confidence Intervals:**
  - *Binary rates (Conversion):* Two-proportion z-test + unpooled 95% Wald CI.
  - *Per-user continuous/count metrics (Orders, Net Revenue, CM per assigned user):* Welch's two-sample t-test (unequal variances) + 95% CI.
  - *Ratio metrics (AOV, CM per order):* **User-Clustered Delta-Method z-test & 95% CI**, accounting for within-user correlation across repeat orders:
    $$\widehat{\text{Var}}\!\left(\frac{\bar{Y}}{\bar{X}}\right) = \frac{1}{n\bar{X}^2}\left(s_Y^2 - 2\hat{r}\,s_{XY} + \hat{r}^2 s_X^2\right)$$
- **Novelty Effect Test:** Separate week-by-week (Weeks 9–16) user-level lift & 95% CI estimation plus OLS trend test on weekly lift decay (`-4.26 pp/week, R² = 0.814, p = 0.0022`).

---

## 5. Bonus Analyses Methodology (Bonus A & Bonus B)
- **Bonus A (Night Users & Daytime Behavior):** Combines cross-sectional cohort comparisons (`8,968` night users vs `33,032` non-night users) with pre-vs-post Difference-in-Differences (Weeks 1–8 vs Weeks 9–16), night-frequency dose-response tiers (`0`, `1`, `2–3`, `4+`), and city stratification using Welch's t-test and Mann-Whitney U robustness checks. Strictly observational — no causal claims made.
- **Bonus B (Four-Week Night Demand Forecast):** Follows strict chronological validation with **zero future leakage**: Train = Weeks 9–14 (Days 1–42), Validation Holdout = Weeks 15–16 (Days 43–56). Evaluates Day-of-Week ANOVA and Augmented Dickey-Fuller (ADF) stationarity, compares 5 models (**3-Week Moving Average**, **Simple Exponential Smoothing**, **Holt's Damped Linear Trend**, **Daily ARIMA(1,0,0) → Weekly**, and **Weekly ARIMA(0,1,1)**) on holdout MAE/RMSE/MAPE, retrains the winning model on all 8 observed weeks (Weeks 9–16), and forecasts **Weeks 17–20 (`23 Nov – 20 Dec 2026`)** with conservative Student-$t$ (`df = 6`) 80% and 95% prediction intervals.
