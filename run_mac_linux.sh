#!/usr/bin/env bash
# One-click start for macOS and Linux: bash run_mac_linux.sh
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is not installed. Install it from https://www.python.org/downloads/"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "Creating the virtual environment..."
  python3 -m venv .venv
fi

echo "Installing requirements..."
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt

echo "Starting the Equity Research Terminal at http://localhost:8501"
.venv/bin/python -m streamlit run 01_research_terminal/app.py --server.port 8501
