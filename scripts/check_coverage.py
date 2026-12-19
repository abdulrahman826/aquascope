"""Fail unless every Phase-2 module (aquascope/ops/*) meets the coverage floor. Reports per-module coverage; no aggregate is hidden."""
import json
import sys

data, floor = json.load(open(sys.argv[1])), float(sys.argv[2])
ops = {f: v["summary"]["percent_covered"] for f, v in data["files"].items() if f.replace("\\", "/").startswith("aquascope/ops/") and v["summary"]["num_statements"]}
for f, pc in sorted(ops.items()):
    print(f"{f:34s} {pc:5.1f} %")
tot = sum(v["summary"]["covered_lines"] for f, v in data["files"].items() if f.replace("\\", "/").startswith("aquascope/ops/"))
n = sum(v["summary"]["num_statements"] for f, v in data["files"].items() if f.replace("\\", "/").startswith("aquascope/ops/"))
print(f"ops total: {100 * tot / n:.1f} % ({tot}/{n} statements); floor {floor:.0f} %")
sys.exit(0 if ops and all(p >= floor for p in ops.values()) else 1)
