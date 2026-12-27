"""Join render-harness results into docs/proof/company_test_results.csv."""
from __future__ import annotations

import glob
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    latest: dict[str, dict] = {}
    for path in sorted(glob.glob("/tmp/r*.jsonl")):
        if Path(path).name.startswith("r_"):
            continue
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except Exception:
                continue
            latest[rec["ticker"]] = rec
    rerun = Path("/tmp/rerun.jsonl")
    if rerun.exists():
        for line in rerun.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except Exception:
                continue
            latest[rec["ticker"]] = rec

    companies = pd.read_csv(ROOT / "data" / "companies_us.csv", dtype=str)
    rows = []
    for _, c in companies.iterrows():
        tk = c["ticker"]
        rec = latest.get(tk)
        if rec is None:
            rows.append({"ticker": tk, "list": c["sources"], "result": "not tested", "reason": "snapshot/render missing"})
        else:
            rows.append({
                "ticker": tk,
                "list": c["sources"],
                "result": rec["result"],
                "reason": rec["reason"],
            })
    out = pd.DataFrame(rows, columns=["ticker", "list", "result", "reason"])
    out_path = ROOT / "docs" / "proof" / "company_test_results.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_path, index=False)
    counts = out["result"].value_counts().to_dict()
    print(f"Wrote {out_path} with {len(out)} rows")
    print("Counts:", counts)
    bad = out[out["result"] == "unexpected error"]
    for _, r in bad.iterrows():
        print("UNEXPECTED", r["ticker"], r["reason"][:180])
    missing = out[out["result"] == "not tested"]
    for _, r in missing.head(20).iterrows():
        print("MISSING", r["ticker"])


if __name__ == "__main__":
    main()
