"""Entry point for Streamlit Community Cloud.

Run: streamlit run streamlit_app.py

The app itself lives in ``01_research_terminal/app.py``. This small file runs
it, so the cloud service needs only one clear main file at the repo root.
"""

from __future__ import annotations

import runpy
from pathlib import Path

APP = Path(__file__).resolve().parent / "01_research_terminal" / "app.py"

runpy.run_path(str(APP), run_name="__main__")
