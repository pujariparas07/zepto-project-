"""Configuration, project-relative path discovery, and secure environment loader.

Zero machine-specific Windows paths. Works locally from ZIPTTO_PROJECT/M5_DASHBOARD/
and on cloud hosts (e.g., Streamlit Community Cloud).
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Dict, Optional

# Project-relative paths (POSIX-safe via pathlib)
DASHBOARD_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = DASHBOARD_DIR.parent


def _discover_dir_containing(filename: str, preferred_dirs: list[Path]) -> Path:
    """Locate the existing project directory containing a required file (skips .venv)."""
    for cand in preferred_dirs:
        if (cand / filename).exists():
            return cand
    # Dynamic project-relative discovery in case user reorganized M1..M7 folders
    for match in PROJECT_ROOT.rglob(filename):
        if ".venv" in match.parts or "__pycache__" in match.parts:
            continue
        return match.parent
    return preferred_dirs[0]


CLEAN_DIR = _discover_dir_containing(
    "Cleaned_orders_delivered.csv",
    [
        PROJECT_ROOT / "data" / "CLEAN",
        PROJECT_ROOT / "DATA" / "CLEAN",
        PROJECT_ROOT / "M1_Data_Quality" / "CLEAN",
        PROJECT_ROOT / "M1_DATA_QUALITY" / "CLEAN",
        PROJECT_ROOT / "M1_Data_Quality" / "DATA" / "CLEAN",
        DASHBOARD_DIR / "DATA" / "CLEAN",
    ],
)

RAW_DIR = _discover_dir_containing(
    "cost_sheet.json",
    [
        PROJECT_ROOT / "data" / "raw",
        PROJECT_ROOT / "DATA" / "RAW",
        PROJECT_ROOT / "M1_Data_Quality" / "RAW",
        PROJECT_ROOT / "M1_DATA_QUALITY" / "RAW",
        PROJECT_ROOT / "M1_Data_Quality" / "DATA" / "RAW",
        DASHBOARD_DIR / "DATA" / "RAW",
    ],
)

SQL_DIR = _discover_dir_containing(
    "12_business_questions.sql",
    [
        DASHBOARD_DIR / "sql",
        PROJECT_ROOT / "sql",
        PROJECT_ROOT / "M3_BUSINESS_QUESTIONS",
        PROJECT_ROOT / "M2_Unit_Economic",
    ],
)

# Official project timeline boundaries (verified from DATA/RAW/questions.md & README.md)
DATASET_START_DATE = date(2026, 8, 3)
LAUNCH_DATE = date(2026, 9, 28)
DATASET_END_DATE = date(2026, 11, 22)

# Exact discovered filenames inside DATA/CLEAN and DATA/RAW
CLEAN_FILENAMES: Dict[str, str] = {
    "orders_all": "Cleaned_orders.csv",
    "orders_delivered": "Cleaned_orders_delivered.csv",
    "refunds": "Cleaned_refunds.csv",
    "customers": "Cleaned_customers.csv",
    "stores": "cleaned_stores.csv",
    "riders": "Cleaned_riders.csv",
    "experiment_assignment": "Cleaned_experiment_assignment.csv",
    "cost_rider_by_hour": "Cleaned_cost_rider_by_hour.csv",
}

RAW_FILENAMES: Dict[str, str] = {
    "cost_sheet": "cost_sheet.json",
    "raw_orders": "orders.csv",
}

PALETTE: Dict[str, str] = {
    "bg": "#070B14",
    "surface": "#0F172A",
    "card": "#131C31",
    "border": "rgba(148, 163, 184, 0.16)",
    "text": "#F8FAFC",
    "muted": "#94A3B8",
    "blue": "#3B82F6",
    "cyan": "#06B6D4",
    "indigo": "#6366F1",
    "green": "#10B981",
    "red": "#EF4444",
    "amber": "#F59E0B",
    "slate": "#475569",
}


def _load_dotenv_file(env_path: Path) -> None:
    """Lightweight .env reader (only populates unset environment variables)."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ and v:
            os.environ[k] = v


def get_llm_config() -> Dict[str, Optional[str]]:
    """Read LLM API credentials securely from env vars, local .env, or st.secrets.

    Never hardcodes or logs API keys.
    """
    _load_dotenv_file(DASHBOARD_DIR / ".env")
    _load_dotenv_file(PROJECT_ROOT / ".env")

    def _get_secret(key: str) -> Optional[str]:
        val = os.environ.get(key)
        if val:
            return val.strip()
        try:
            import streamlit as st

            if key in st.secrets:
                sval = str(st.secrets[key]).strip()
                return sval if sval else None
        except Exception:
            pass
        return None

    gemini_key = _get_secret("GEMINI_API_KEY")
    openai_key = _get_secret("OPENAI_API_KEY")
    gemini_model = _get_secret("GEMINI_MODEL") or "gemini-2.5-flash"
    openai_model = _get_secret("OPENAI_MODEL") or "gpt-4o-mini"

    if gemini_key:
        return {"provider": "gemini", "api_key": gemini_key, "model": gemini_model}
    if openai_key:
        return {"provider": "openai", "api_key": openai_key, "model": openai_model}
    return {"provider": None, "api_key": None, "model": None}
