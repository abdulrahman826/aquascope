#!/usr/bin/env sh
# One-command test run (Linux/macOS/CI): backend tests + per-module coverage; fails if the Phase-2 (ops) modules are below 60 %.
set -e
cd "$(dirname "$0")/../backend"
PY=python; [ -x .venv/bin/python ] && PY=.venv/bin/python
$PY -m pytest tests -q --cov=aquascope --cov-report=term --cov-report=json:coverage.json
$PY ../scripts/check_coverage.py coverage.json 60
