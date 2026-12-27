# Zippto Night Owl — Analytics & Strategic Decision Project

**Challenge:** India AI Open 2026 — Data Analyst (Gen AI) Internship Challenge (AccioJob)  
**Scope Completed:** M2 (Unit Economics), M3 (12 Business Questions), M4 (Experiment Readout), M6 (One-Page CFO Memo), M7 (AI Judgment), and Bonus Analysis (Bonus A & Bonus B). *(Separate M1 and M5 deliverables are intentionally skipped per project scope; internal data cleaning & validation are automated and documented in [`data/prepare_data.py`](data/prepare_data.py) and [`Final_Submission/methodology.md`](Final_Submission/methodology.md).)*

---

## 1. Executive Headline
- **Are Night Orders Margin-Positive?** **No.** Across Weeks 9–16 (`28 Sep – 22 Nov 2026`), `29,343` delivered night orders (`16.89%` of volume) generated **`-₹21.52/order`** (`-₹6,31,513` total loss) vs. **`+₹97.17/order`** (`+₹1.40 Cr` profit) for daytime orders.
- **Root Causes:** Lower night AOV (`₹475.08` vs. `₹575.30`), higher night rider payout (`₹58` vs. `₹34.81`), fixed dark-store overhead (`₹2,300/store-night` = `₹70.23/order`), and the margin-destroying free-delivery subsidy (`₹0` vs. `₹25` fee).
- **City Concentration:** **Hyderabad (`-₹52.14/order`)** and **Gurugram (`-₹50.65/order`)** account for **`83.8%` (`-₹5.29L`)** of total night losses due to sub-scale density (`22.6–23.4` vs. `~37` breakeven orders/store-night). In the Control group (`₹25` fee), **Bengaluru (`+₹10.58/order`)** and **Mumbai (`+₹4.31/order`)** are already margin-positive.
- **Experiment Verdict (M4):** **STOP Free Delivery Immediately.** Pooled `+14.85%` night-order lift was a **novelty effect** that decayed monotonically from **`+36.57%` (Week 9)** to **`-0.03%` (Week 16, `p = 0.994`)**, produced zero conversion lift (`p = 0.377`) or AOV lift (`p = 0.708`), reduced Net Revenue/user by `-₹6.20` (`-7.51%`, `p = 0.0005`), and burned `-₹4.04L` in contribution margin.
- **CFO Decision (M6):** **LIMIT & RESTRUCTURE** — Immediately reinstate the `₹25` night delivery fee, pause/consolidate night dark stores in Hyderabad and Gurugram, and retain profitable Tier-1 operations in Bengaluru (and optimized Mumbai `00:00–02:00 IST`, which captures `71.8%` of night demand).
- **Bonus Findings:** Night customers do **not** place more daytime orders (`3.439` vs. `3.437`, `p = 0.960`, ruling out a daytime LTV halo). Weekly night demand has stabilized at a steady-state plateau forecast for Weeks 17–20 (`23 Nov – 20 Dec 2026`).

---

## 2. Dataset Contents (`data/raw/`)
Source: Zippto Night Owl Dataset v1.1 (`orders.csv` `340,249` raw rows over 16 weeks from `3 Aug 2026`; `customers.csv` `42,000` users; `stores.csv` `28` stores / `16` night-enabled; `riders.csv` `240` riders; `experiment_assignment.csv` `42,000` users; `cost_sheet.json`; `cost_rider_by_hour.csv`; `questions.md`; `README.md`).

---

## 3. Folder Structure

```text
OWL/
├── data/
│   ├── raw/                                  # Unmodified Zippto Night Owl v1.1 source files
│   ├── processed/                            # Cleaned CSVs + zippto_night_owl.db (SQLite)
│   ├── prepare_data.py                       # Reproducible data cleaning & SQLite build script
│   └── README.md                             # Data dictionary & cleaning rules
│
├── M2_Unit_Economics/
│   ├── unit_economics.sql                    # Executable SQLite margin queries (incl. 896 store-night grid)
│   ├── unit_economics_analysis.ipynb         # Reproducible M2 notebook with inline charts
│   ├── margin_analysis_by_city.csv           # City-wise Night vs Day margin export
│   ├── margin_analysis_by_hour.csv           # Hourly margin export (store-night spread & equal-hr)
│   ├── night_vs_day_margin.csv               # Complete Night vs Day waterfall export
│   └── M2_Unit_Economics_Report.pdf          # Executive M2 PDF report
│
├── M3_Business_Questions/
│   ├── 12_business_questions.sql             # All 12 executable SQLite queries (Q1–Q12)
│   ├── business_questions_analysis.ipynb     # SQL execution, Pandas reconciliation & Excel generator
│   ├── answers_with_queries.xlsx             # 4-sheet formatted workbook (Final Answers, SQL, Supporting, Definitions)
│   └── M3_Business_Questions_Report.pdf      # Complete 12-question PDF report
│
├── M4_Experiment_Readout/
│   ├── experiment_analysis.sql               # Randomization, user-level metrics & weekly novelty SQL
│   ├── experiment_analysis.ipynb             # Full statistical readout (Delta-method, Welch, CUPED, novelty)
│   ├── experiment_results.csv                # Complete 7-metric statistical summary with 95% CIs & p-values
│   └── M4_Experiment_Readout.pdf             # Executive M4 statistical readout PDF
│
├── M6_CFO_Memo/
│   └── CFO_Memo.pdf                          # Strictly one-page CFO Decision Memo
│
├── M7_AI_Judgment/
│   └── AI_Judgment.pdf                       # Honest AI verification, real catches & human judgment log
│
├── Bonus_Analysis/
│   ├── night_user_daytime_analysis.ipynb     # Bonus A: Night users vs daytime orders & DiD analysis
│   ├── night_demand_forecast.ipynb           # Bonus B: 4-week demand forecast & chronological holdout
│   ├── bonus_results.csv                     # Combined Bonus A & Bonus B tabular outputs
│   └── Bonus_Analysis_Report.pdf             # Combined Bonus A & Bonus B PDF report
│
├── Final_Submission/
│   ├── Final_Executive_Report.pdf            # Master consolidated executive submission report
│   ├── methodology.md                        # Complete cleaning, SQL, statistical & forecasting methodology
│   └── submission_checklist.md               # Verified end-to-end submission checklist
│
├── requirements.txt
└── README.md
```

---

## 4. How to Install Dependencies & Reproduce Every Result

### Option A: Using a Fresh Virtual Environment
```powershell
cd "C:\Users\Kashish Rathod\OneDrive\Desktop\OWL"
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

### Option B: Using Existing Anaconda Python (`python 3.13`)
All dependencies listed in `requirements.txt` are pure standard scientific Python packages (`pandas`, `numpy`, `scipy`, `matplotlib`, `seaborn`, `openpyxl`, `jupyter`, `nbclient`, `nbformat`).

### Step-by-Step Reproducibility
1. **Build cleaned CSVs & SQLite database from raw data:**
   ```powershell
   python data/prepare_data.py
   ```
2. **Execute all notebooks end-to-end** (each notebook runs its `.sql` queries against `data/processed/zippto_night_owl.db`, reconciles with Pandas, displays charts, and exports CSV/Excel deliverables):
   - `M2_Unit_Economics/unit_economics_analysis.ipynb`
   - `M3_Business_Questions/business_questions_analysis.ipynb`
   - `M4_Experiment_Readout/experiment_analysis.ipynb`
   - `Bonus_Analysis/night_user_daytime_analysis.ipynb`
   - `Bonus_Analysis/night_demand_forecast.ipynb`

---

## 5. Deliverable Quick-Index
| Deliverable | Location |
|---|---|
| Unit Economics Report & Tables | `M2_Unit_Economics/M2_Unit_Economics_Report.pdf`, `*.csv`, `unit_economics.sql` |
| 12 Business Questions Excel & Report | `M3_Business_Questions/answers_with_queries.xlsx`, `M3_Business_Questions_Report.pdf` |
| Experiment Readout & Statistical Table | `M4_Experiment_Readout/M4_Experiment_Readout.pdf`, `experiment_results.csv` |
| One-Page CFO Decision Memo | `M6_CFO_Memo/CFO_Memo.pdf` |
| AI Judgment Reflection | `M7_AI_Judgment/AI_Judgment.pdf` |
| Bonus A & B Report & Forecast | `Bonus_Analysis/Bonus_Analysis_Report.pdf`, `bonus_results.csv` |
| Master Executive Report & Checklist | `Final_Submission/Final_Executive_Report.pdf`, `methodology.md`, `submission_checklist.md` |
