# ZIPTTO INTELLIGENCE — AI-Powered Business Decision Platform (`M5_DASHBOARD`)

Enterprise Streamlit + Plotly analytics platform, grounded AI CFO assistant, Night Loss Detector, Free Delivery Experiment Analyzer, and What-If Simulator powered exclusively by the existing **ZIPTTO_PROJECT** cleaned datasets.

## Architecture

```text
Existing ZIPTTO Data (DATA/CLEAN/*.csv + DATA/RAW/cost_sheet.json)
                          ↓
            M5_DASHBOARD/data_engine.py
           (Pandas + In-Memory SQLite Engine)
                          ↓
    ┌──────────┬──────────┼──────────┬──────────┐
    ↓          ↓          ↓          ↓          ↓
Dashboard  AI Chatbot  Loss Det.  Experiment  Simulator
 (app.py) (ai_assistant) (charts)  (data_eng) (simulator)
```

## Module Structure

- `app.py` — Main multi-module Streamlit web platform (`ZIPTTO INTELLIGENCE`)
- `config.py` — Project-relative path resolver (zero Windows-hardcoded paths) & secure `.env` / `st.secrets` loader
- `data_engine.py` — Single-source-of-truth Pandas + SQLite engine connected directly to `../DATA/CLEAN/` & `../DATA/RAW/cost_sheet.json`
- `ai_assistant.py` — Real LLM-backed CFO assistant (Google Gemini / OpenAI REST API grounded strictly on Python/SQL verified metrics, with deterministic 7-part fallback when no key is set)
- `simulator.py` — Order-level What-If Business Simulator (+10%/-5% rider cost, delivery fees, free-delivery share, night expansion up to 7 stores/city, promo guardrails)
- `insights.py` — Automated executive insights & calculated city-by-city recommendations
- `charts.py` — Dark navy SaaS CSS theme & reusable interactive Plotly chart builders
- `tests/test_suite.py` & `tests/TEST_REPORT.md` — Automated verification of 12+ business questions & calculations

## Run Locally

From the `ZIPTTO_PROJECT` root directory:

```powershell
# 1. (Optional) Enable Live LLM synthesis (Gemini or OpenAI)
Copy-Item M5_DASHBOARD\.env.example M5_DASHBOARD\.env
# Edit M5_DASHBOARD\.env and paste GEMINI_API_KEY or OPENAI_API_KEY

# 2. Launch the platform using the project's virtual environment
& ".\.venv\Scripts\streamlit.exe" run M5_DASHBOARD\app.py
```

Run automated verification tests:

```powershell
& ".\.venv\Scripts\python.exe" M5_DASHBOARD\tests\test_suite.py
```

## Public Deployment (Streamlit Community Cloud)

1. **Data Privacy Check First:** Confirm that the Zippto Night Owl v1.1 competition dataset is permitted to be published in your public GitHub repository (it is a synthetic competition dataset with anonymized IDs `C000000`–`C041999`; never commit private or PII data).
2. **File Size Note:** `DATA/CLEAN/Cleaned_orders_delivered.csv` (~47 MB) is under GitHub's 100 MB file limit. Keep `DATA/CLEAN/` and `DATA/RAW/cost_sheet.json` in your repo (you may optionally exclude `DATA/RAW/orders.csv` if desired; `data_engine.py` handles its optional absence gracefully on cloud).
3. **Push to GitHub:** Commit `ZIPTTO_PROJECT` (ensure `.env` and `.venv/` remain ignored via `.gitignore`).
4. **Deploy on [share.streamlit.io](https://share.streamlit.io):**
   - **Repository:** `<your-github-username>/ZIPTTO_PROJECT`
   - **Branch:** `main`
   - **Main file path:** `M5_DASHBOARD/app.py`
   - **Python version:** `3.11` or `3.13`
5. **Configure Secrets (Never Hardcode Keys):** In Streamlit Cloud → *App Settings → Secrets*, paste:
   ```toml
   GEMINI_API_KEY = "your-gemini-api-key"
   GEMINI_MODEL = "gemini-2.5-flash"
   ```
   *(Or `OPENAI_API_KEY = "sk-..."`.)*
6. **Verify Live URL:** Open the deployed public URL, verify KPI cards match `M3` ground truth (`316,981` delivered orders, `-₹21.52` night CM/order, `+₹97.17` day CM/order), and test at least 3 CFO questions in **Ask Zippto AI**.
