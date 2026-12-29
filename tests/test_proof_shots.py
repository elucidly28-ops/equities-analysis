"""Tests for the proof-shot readiness guard."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import capture_proof_shots as CPS  # noqa: E402


def test_page_ready_requires_no_loading_text_and_a_canvas():
    assert CPS.is_page_ready("all tiles loaded", 1) is True
    assert CPS.is_page_ready("Loading statements... please wait", 1) is False
    assert CPS.is_page_ready("all tiles loaded", 0) is False
