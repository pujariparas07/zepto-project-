# Zippto Night Owl — Submission Verification Checklist

**Project Location:** `Desktop/OWL` (`C:\Users\Kashish Rathod\OneDrive\Desktop\OWL`)  
**Challenge Scope:** M2, M3, M4, M6, M7, and Bonus Analysis (A & B). Separate M1 & M5 deliverables strictly skipped.

---

## 1. Deliverable Inventory Checklist

| Component | Deliverable File | Status |
|---|---|---|
| **Data** | `data/raw/*` (all 9 unmodified v1.1 source files) | Verified |
| **Data** | `data/prepare_data.py`, `data/README.md`, `data/processed/*` (incl. `zippto_night_owl.db`) | Verified |
| **M2 – Unit Economics** | `M2_Unit_Economics/unit_economics_analysis.ipynb` (executed end-to-end) | Verified |
| **M2 – Unit Economics** | `M2_Unit_Economics/unit_economics.sql` (5 executable SQLite queries) | Verified |
| **M2 – Unit Economics** | `M2_Unit_Economics/margin_analysis_by_city.csv` | Verified |
| **M2 – Unit Economics** | `M2_Unit_Economics/margin_analysis_by_hour.csv` | Verified |
| **M2 – Unit Economics** | `M2_Unit_Economics/night_vs_day_margin.csv` | Verified |
| **M2 – Unit Economics** | `M2_Unit_Economics/M2_Unit_Economics_Report.pdf` | Verified |
| **M3 – 12 Business Questions** | `M3_Business_Questions/12_business_questions.sql` (all 12 executable queries) | Verified |
| **M3 – 12 Business Questions** | `M3_Business_Questions/business_questions_analysis.ipynb` (executed end-to-end) | Verified |
| **M3 – 12 Business Questions** | `M3_Business_Questions/answers_with_queries.xlsx` (4 required sheets, styled) | Verified |
| **M3 – 12 Business Questions** | `M3_Business_Questions/M3_Business_Questions_Report.pdf` | Verified |
| **M4 – Experiment Readout** | `M4_Experiment_Readout/experiment_analysis.ipynb` (executed end-to-end) | Verified |
| **M4 – Experiment Readout** | `M4_Experiment_Readout/experiment_analysis.sql` (4 executable queries) | Verified |
| **M4 – Experiment Readout** | `M4_Experiment_Readout/experiment_results.csv` (all 7 metrics + CIs + p-values) | Verified |
| **M4 – Experiment Readout** | `M4_Experiment_Readout/M4_Experiment_Readout.pdf` | Verified |
| **M6 – CFO Memo** | `M6_CFO_Memo/CFO_Memo.pdf` (**strictly 1 page**, visually verified) | Verified |
| **M7 – AI Judgment** | `M7_AI_Judgment/AI_Judgment.pdf` (honest real catches & validation log) | Verified |
| **Bonus Analysis** | `Bonus_Analysis/night_user_daytime_analysis.ipynb` (Bonus A, executed) | Verified |
| **Bonus Analysis** | `Bonus_Analysis/night_demand_forecast.ipynb` (Bonus B, executed) | Verified |
| **Bonus Analysis** | `Bonus_Analysis/bonus_results.csv` (combined Bonus A & B outputs) | Verified |
| **Bonus Analysis** | `Bonus_Analysis/Bonus_Analysis_Report.pdf` | Verified |
| **Final Submission** | `Final_Submission/Final_Executive_Report.pdf` | Verified |
| **Final Submission** | `Final_Submission/methodology.md` | Verified |
| **Final Submission** | `Final_Submission/submission_checklist.md` | Verified |
| **Root Docs** | `requirements.txt`, `README.md` | Verified |

---

## 2. Mandatory Technical & Analytical Validation Gates

- [x] **1. Every notebook executed end-to-end:** All 5 `.ipynb` notebooks ran cleanly via `nbclient` with zero cell errors and embedded inline charts.
- [x] **2. All SQL queries executed cleanly:** All 21 queries (`unit_economics.sql`: 5, `12_business_questions.sql`: 12, `experiment_analysis.sql`: 4) executed directly against `data/processed/zippto_night_owl.db`.
- [x] **3. All 12 business answers verified:** 100% SQL-vs-Pandas decimal reconciliation passed programmatically across Q1–Q12.
- [x] **4. Summary totals reconciled with detailed breakdowns:** City & hourly CSV sums match Night (`29,343` orders; `-₹6,31,513.43` CM) and Day (`1,44,383` orders; `+₹1,40,30,313.76` CM) totals exactly.
- [x] **5. Zero duplicate orders counted twice:** `3,702` duplicate rows removed; `316,981` unique delivered `order_id`s verified; `900` unique test orders excluded.
- [x] **6. Timezone handling & night definition verified:** `102,224` UTC (`legacy_pos`) timestamps converted `+05:30` to IST; Night strictly `00:00–03:59 IST`; refunds linked via `base_order_id` to resolve the `+6.0`-hour refund lag.
- [x] **7. Zero-order store-nights included structurally:** Full recursive calendar cross-join (`16 night-enabled stores × 56 nights = 896 store-nights = ₹20,60,800`) enforced in SQL & Python (verified `0` zero-order store-nights; `55/3,584` zero-order store-night-hours).
- [x] **8. Experiment denominators use assigned users:** All `42,000` assigned users (`21,098` `free_delivery`, `20,902` `control`) preserved via `LEFT JOIN`.
- [x] **9. Statistical inference, CIs & significance verified:** SRM (`p = 0.339`), Love plot SMDs (`|SMD| < 0.05`), HC3 OLS covariate adjustment, Welch t-tests, two-proportion z-tests, and user-clustered Delta-method CIs verified.
- [x] **10. Every PDF & Excel file verified readable:** All 7 PDFs visually inspected (confirming `CFO_Memo.pdf` = 1 page); `answers_with_queries.xlsx` verified via `openpyxl` with all 4 required sheets.
- [x] **11. M1 and M5 strictly skipped:** Zero M1 or M5 deliverables created (pre-existing folders untouched).
- [x] **12. All deliverables inside `Desktop/OWL`:** Confirmed zero files scattered outside `Desktop/OWL`.
