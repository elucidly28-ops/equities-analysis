"""Research page: investment case, DCF, sensitivity, comps, tear sheet."""

import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["ERT_PAGE"] = "research"

for _p in (str(ROOT / "01_research_terminal"), str(ROOT / "02_statement_engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

APP = ROOT / "01_research_terminal" / "app.py"
runpy.run_path(str(APP), run_name="__main__")