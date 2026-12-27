# ZIPTTO INTELLIGENCE — Automated Verification & Test Report

- **Generated:** 2026-12-27 17:50:53
- **Total Checks Executed:** `35` (`35` PASSED, `0` FAILED)
- **Source Integrity:** Connected read-only to existing `DATA/CLEAN` & `DATA/RAW/cost_sheet.json` (0 dummy records).

## 1. Connected Dataset Validation

| Dataset | Path | Records Loaded | Columns | Status |
| --- | --- | ---: | ---: | --- |
| `Cleaned_orders_delivered.csv` | `data/CLEAN/Cleaned_orders_delivered.csv` | `316,981` | `21` | Connected (Read-Only) |
| `Cleaned_refunds.csv` | `data/CLEAN/Cleaned_refunds.csv` | `10,005` | `22` | Connected (Read-Only) |
| `Cleaned_orders.csv` | `data/CLEAN/Cleaned_orders.csv` | `335,647` | `21` | Connected (Read-Only) |
| `Cleaned_customers.csv` | `data/CLEAN/Cleaned_customers.csv` | `42,000` | `3` | Connected (Read-Only) |
| `cleaned_stores.csv` | `data/CLEAN/cleaned_stores.csv` | `28` | `3` | Connected (Read-Only) |
| `Cleaned_riders.csv` | `data/CLEAN/Cleaned_riders.csv` | `240` | `2` | Connected (Read-Only) |
| `Cleaned_experiment_assignment.csv` | `data/CLEAN/Cleaned_experiment_assignment.csv` | `42,000` | `3` | Connected (Read-Only) |
| `Cleaned_cost_rider_by_hour.csv` | `data/CLEAN/Cleaned_cost_rider_by_hour.csv` | `24` | `2` | Connected (Read-Only) |
| `cost_sheet.json (RAW)` | `data/raw/cost_sheet.json` | `1` | `4` | Connected (Read-Only) |
| `orders.csv (RAW audit)` | `data/raw/orders.csv` | `340,249` | `15` | Connected (Read-Only) |

## 2. Core Engine, Metrics, Experiment & Simulator Tests

| Test Case | Status | Verified Result |
| --- | --- | --- |
| Data loading: delivered orders (Q1) | **PASS** | 316,981 rows |
| Data loading: linked refunds | **PASS** | 10,005 rows |
| Data loading: customers & experiment | **PASS** | 42,000 rows each |
| Data loading: stores & riders | **PASS** | 28 stores, 240 riders |
| Data loading: cost sheet parameters | **PASS** | GM=22%, Pkg=₹7, NightStore=₹2,300 |
| Data validation: zero null keys | **PASS** | 0 nulls in core fields |
| Live SQL execution (12 queries) | **PASS** | 12/12 queries executed |
| SQLite Q6 & Q7 exact numerical parity with Pandas | **PASS** | SQL Q6 Night=₹-21.52, Day=₹+97.17; Q7 #1=Hyderabad (₹-52.14) |
| Night vs Day orders since launch (Q3) | **PASS** | Night 29,343 / 173,726 (16.89%) |
| AOV Night vs Day (Q4) | **PASS** | Night ₹475.08 vs Day ₹575.30 |
| On-Time % Night vs Day (Q5) | **PASS** | Night 80.31% vs Day 66.58% |
| Contribution Margin / Order (Q6) | **PASS** | Night ₹-21.52 vs Day ₹+97.17 |
| City-wise Net GMV & Worst Night CM (Q2/Q7) | **PASS** | #1 BLR ₹32,123,771.74 · Worst HYD ₹-52.14/ord |
| Night Repeat Rate (Q8) | **PASS** | 85.72% |
| Refund Rate Night vs Day (Q9) | **PASS** | Night 2.72% vs Day 1.81% |
| Loss Detector: 896 store-nights & zero-order audit | **PASS** | 896 audited, 0 zero-order |
| Experiment: SRM, pooled lift & W16 novelty decay | **PASS** | SRM p=0.339, pooled +14.85%, W16 -0.03% |
| 4-Week Demand Forecast | **PASS** | W17-W20 = 14,254 orders |
| City Recommendations & Executive Insights | **PASS** | 4 city recs, 6 executive insights |
| Simulator: Rider cost +10% lowers CM | **PASS** | Delta 8-wk = ₹-646,099 |
| Simulator: Rider cost -5% improves CM | **PASS** | Delta 8-wk = ₹+363,058 |
| Simulator: CFO turnaround turns Night profitable | **PASS** | Sim 8-wk CM = +₹105,772 |
| Simulator: Broad 28-store expansion worsens loss | **PASS** | 28-store CM = ₹-1,298,348 |

## 3. AI Business Assistant Verification (12 Questions Tested)

| # | Question Asked | Data Retrieved | Python / SQL Calculated Result | AI Response (Direct Conclusion) | Verification Status |
| ---: | --- | --- | --- | --- | --- |
| 1 | Should we continue night delivery in Mumbai? | Cleaned_orders_delivered + cleaned_stores + simulator | Mumbai actual Night CM -₹9.41/ord; ₹25-fee counterfactual -₹0.74/ord; W17–W20 forecast +₹15,517 | **1. Direct Conclusion:** **RETAIN + END FREE DELIVERY + GATE PROMOS in Mumbai** — Density (40.1 ord/sn) sits right at the ₹25-fee break-even (37.1 ord/... | **PASS** |
| 2 | Which city is losing the most money? | Cleaned_orders_delivered + cleaned_stores + cost_sheet (Q7) | Hyderabad worst/ord (-₹52.14); Gurugram worst total (-₹2,65,380); HYD+GGN = 83.8% of night losses | **1. Direct Conclusion:** **Per night order:** **Hyderabad** is the most negative at **`₹-52.14/order`** (Q7). **In total rupees lost:** **Gurugram** lo... | **PASS** |
| 3 | Why is night delivery unprofitable? | Cleaned_orders_delivered + cost_rider_by_hour + cost_sheet (Q6) | Night CM -₹21.52/ord (Var. Margin +₹48.71 − Store Cost ₹70.23; Rider ₹58 vs ₹34.81 day; AOV -₹100.22) | **1. Direct Conclusion:** Night delivery loses **`₹-21.52/order`** (**`₹-631,513`** over 8 weeks vs Day **`+₹97.17/order`**) due to **four compounding l... | **PASS** |
| 4 | Which hour has the highest rider cost? | Cleaned_cost_rider_by_hour + Cleaned_orders_delivered | Hours 00–03 IST = ₹58.00/order (+70.6% vs ₹34.00 day; 29,343 night orders = ₹17,01,894 spend) | **1. Direct Conclusion:** Hours **00:00–03:59 IST** (hours `[0, 1, 2, 3]`) tie for the highest rider cost at **`₹58.00/order`**, which is **`+70.6%`** a... | **PASS** |
| 5 | Is free delivery increasing customer retention? | Cleaned_experiment_assignment + Cleaned_orders_delivered (Q12) | Pooled repeat +4.85 pp (88.11% vs 83.26%), but W16 lift = -0.03% (p=0.994); ITT margin -₹12.48/user | **1. Direct Conclusion:** **Only temporarily (novelty effect) — and at severe margin loss.** Pooled night repeat rate rose `+4.85 pp` (`88.11%` vs `83.2... | **PASS** |
| 6 | Which city has the highest repeat rate? | Cleaned_orders_delivered (since launch, Q8 by city) | Overall & Night repeat computed live across all 4 cities (platform night repeat 85.72%) | **1. Direct Conclusion:** Since launch, **Mumbai** has the highest overall repeat rate (**`85.02%`**), while **Mumbai** has the highest **night** repeat... | **PASS** |
| 7 | How much contribution margin are we making per order? | Cleaned_orders_delivered + cost_rider_by_hour + cost_sheet (Q6) | Blended +₹77.12/ord; Night -₹21.52/ord vs Day +₹97.17/ord | **1. Direct Conclusion:** Blended contribution margin is **`₹+77.13/order`** (`₹1.34 Cr` total), masking a sharp split between profitable **Day orders (... | **PASS** |
| 8 | What happens if rider costs increase by 10%? | Cleaned_orders_delivered + Cleaned_cost_rider_by_hour + simulator | Night CM shifts -₹21.52 -> -₹27.32/ord (-₹1,70,189); Day +₹97.17 -> +₹93.69/ord; Total -₹6,72,775/8 wks | **1. Direct Conclusion:** A **+10.0% rider cost change** alters total 8-week contribution margin by **`-₹6.73 L`** (`-₹43.85 L` annualized), shifting Ni... | **PASS** |
| 9 | Should we expand night delivery? | Cleaned_orders_delivered + cleaned_stores + simulator (28 stores) | No — expanding 16 -> 28 stores worsens 8-wk night CM; selective 8-store BLR+MUM flips profitable | **1. Direct Conclusion:** **No — do NOT expand night delivery broadly right now.** Expanding from 16 to all 28 stores worsens 8-week losses to **`-₹12.9... | **PASS** |
| 10 | Which business area needs immediate attention? | Full Night Loss Detector + Experiment + Simulator | Free delivery (-₹2.63L), Gurugram/Hyderabad (83.8% loss), NIGHT15 promo & 2.72% night refund rate | **1. Direct Conclusion:** Night delivery loses **`₹-21.52/order`** (**`₹-631,513`** over 8 weeks vs Day **`+₹97.17/order`**) due to **four compounding l... | **PASS** |
| 11 | What is our dark-store warehouse rent and competitor pricing? | Schema & column availability audit (missing-data test) | Explicitly states warehouse rent & competitor pricing are NOT in existing ZIPTTO datasets (no fabrication) | **1. Direct Conclusion:** The existing ZIPTTO datasets cannot answer this question because **dark-store lease/rent breakdown beyond the flat ₹2,300/stor... | **PASS** |
| 12 | SELECT city, COUNT(*) AS night_orders FROM orders_delivered WHERE is_night='True' GROUP BY city ORDER BY night_orders DESC | In-memory SQLite orders_delivered table | Bengaluru 10,070 · Mumbai 8,973 · Gurugram 5,239 · Hyderabad 5,061 | **1. Direct Conclusion:** Executed live read-only SQL against the verified ZIPTTO SQLite database (4 rows × 2 columns). | **PASS** |
