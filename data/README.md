# Zippto Night Owl Dataset — Data Directory

This folder stores the unmodified raw Zippto Night Owl (v1.1) dataset (`raw/`) alongside the cleaned, validated analytical datasets and SQLite database (`processed/`) built by [`prepare_data.py`](prepare_data.py).

## 1. Raw Files (`data/raw/`)

| File | Rows | Description |
|---|---:|---|
| `orders.csv` | 340,249 | Raw order event log across 16 weeks (3 Aug 2026 – 22 Nov 2026 IST), including `DELIVERED`, `REFUNDED`, and `CANCELLED` rows, mixed UTC/IST timestamps, duplicate `order_id`s, non-canonical city spellings, and QA test orders. |
| `customers.csv` | 42,000 | Customer dimension (`customer_id`, `city`, `signup_date`). |
| `stores.csv` | 28 | Store dimension (7 stores per city across Bengaluru, Mumbai, Gurugram, Hyderabad; 4 per city = 16 `night_enabled = True`). |
| `riders.csv` | 240 | Rider dimension (`rider_id`, `city`). |
| `experiment_assignment.csv` | 42,000 | Customer-level assignment (`free_delivery` vs `control`, all assigned on `2026-09-28`) for the night free-delivery experiment. |
| `cost_sheet.json` | — | Economic parameters: `gross_margin_on_goods = 0.22`, `packaging_cost_per_order = ₹7.00`, `night_store_cost_per_store_per_night_inr = ₹2,300.00`. |
| `cost_rider_by_hour.csv` | 24 | Hourly rider payout per order: `₹58` (00:00–03:59), `₹42` (04:00–05:59, 22:00–23:59), `₹34` (06:00–21:59). |
| `questions.md` | — | Official challenge definitions and 12 business questions. |
| `README.md` | — | Dataset v1.1 release notes. |

## 2. Processed Outputs (`data/processed/`)

Run `python data/prepare_data.py` to regenerate all files below deterministically from `data/raw/`:

| Output | Rows | Purpose |
|---|---:|---|
| `orders_cleaned.csv` | 335,647 | Deduplicated, non-test orders across all statuses (`316,981` DELIVERED, `10,005` REFUNDED, `8,661` CANCELLED) with IST timestamps and canonical cities. |
| `orders_delivered.csv` | 316,981 | Primary analytical table of cleaned delivered orders enriched with linked `refund_gmv`, `net_gmv`, `net_revenue`, rider/packaging/night-store costs, `contribution_margin`, `experiment_group`, and time flags. |
| `refunds_cleaned.csv` | 10,005 | Cleaned negative-GMV refund rows linked 1:1 via `base_order_id` to their parent delivered order (`parent_created_at_ist`, parent `is_night`, parent `since_launch`). |
| `store_nights_grid.csv` | 896 | Complete calendar cross-join of 16 night-enabled stores × 56 nights since launch (`2026-09-28` to `2026-11-22`) ensuring zero-order store-nights are structurally captured. |
| `zippto_night_owl.db` | 11 tables | SQLite database containing both raw tables (`raw_orders`, dimensions, cost tables) and cleaned analytical tables so every `.sql` file executes reproducibly. |
| `cleaning_summary.json` | — | Machine-readable audit summary of row counts and transformations. |

## 3. Essential Cleaning Rules & Assumptions

1. **Timezone Standardization (UTC → IST)**: Exactly `102,224` raw rows (`30.04%`, 100% corresponding to `source_system = 'legacy_pos'`) carry ISO-8601 UTC timestamps (`Z` suffix). All UTC timestamps are shifted by `+05:30` to IST prior to date/hour extraction and deduplication.
2. **City Standardization**: `102,359` raw rows with spelling/casing/whitespace variants (`Bangalore`, `BLR`, `bengaluru `, `Bombay`, `mumbai`, `Gurgaon`, `gurugram`, `Hyd`, `hyderabad `) are mapped to the 4 canonical cities (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`), verified 100% consistent with `stores.csv` and `riders.csv`.
3. **Deduplication**: `3,702` duplicate rows across `order_id` (`3,477` DELIVERED, `123` REFUNDED, `102` CANCELLED; `3,685` non-test + `17` test) are removed after confirming **zero business-field conflicts** post-normalization (deterministically preferring `source_system = 'app'` over `legacy_pos`).
4. **Test Order Exclusion**: `900` unique QA test orders (`917` raw rows; 100% identical across `is_test = True`, `order_id` prefix `T`, and `customer_id = 'C_TEST_QA'`) are excluded.
5. **Refund Parent Linking (6-Hour Offset Correction)**: Every `REFUNDED` row (`Oxxxxxxx-R`) is timestamped **exactly 6.0 hours after** its parent `DELIVERED` order. Therefore, attributing refunds to Night vs Day and Pre-Launch vs Since-Launch strictly joins on `base_order_id = REPLACE(order_id, '-R', '')` to inherit the parent order's timestamp and night/day classification.
6. **Night / Launch / Cost Definitions**:
   - **Night** = `00:00–03:59 IST` (`hour IN (0,1,2,3)`); **Day** = all other hours (`06:00–23:59 IST`; zero orders occur in hours 04–05).
   - **Since launch** = `created_at_ist >= '2026-09-28 00:00:00'` (Weeks 9–16, 56 days).
   - **Net Revenue** = `0.22 * (GMV - discount) + delivery_fee` (per `cost_sheet.json`).
   - **Night Store Cost** = `₹2,300` per night-enabled store per night across all `16 × 56 = 896` store-nights (`₹2,060,800` total; verified `0` zero-order store-nights at the store-night grain, and `55/3,584` zero-order store-night-hours).
