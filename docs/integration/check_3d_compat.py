"""Reproduce COMPATIBILITY_REPORT_3D.md §1: run AquaScope 3D's own validator, canonical-JSON parser and truth checker,
and its section JSON Schemas, against Main 1.1.0 packages. Reads the 3D repository; writes nothing.

  py -3.12 -I docs/integration/check_3d_compat.py <Aquascope-3D repo> <package dir> [<package dir> ...]

Needs `jsonschema` importable (not a Main dependency; e.g. pip install --target <tmp> jsonschema and add it to PYTHONPATH).
"""
import json
import sys
from pathlib import Path

import jsonschema

d3 = Path(sys.argv[1])
sys.path.insert(0, str(d3 / "tools" / "extract-interim"))
import canonical as K  # noqa: E402  (3D code)
import extract as X  # noqa: E402  (3D code)

for pkg in map(Path, sys.argv[2:]):
    print(f"##### {pkg.name}")
    try:
        print("verify_package:", X.verify_package(pkg, X.read_registry(d3 / "registry" / "ROOTS.txt")))
    except Exception as e:  # report, not hide
        print("verify_package: REJECTED", type(e).__name__, e)
    for f in sorted((pkg / "operator").glob("*.json")) + [pkg / "manifest.json"]:
        raw = f.read_bytes()
        try:
            K.parse(raw)
            canon = "canonical"
        except Exception:
            canon = "non-canonical"
        try:
            X.assert_no_truth(json.loads(raw), "\0", f.name)
            truth = "no truth keys"
        except Exception as e:
            truth = f"TRUTH: {e}"
        print(f"  {f.parent.name}/{f.name:20s} {canon:14s} {truth}")
    op = lambda n: json.loads((pkg / "operator" / f"{n}.json").read_text())
    rv = lambda n: json.loads((pkg / "reveal" / f"{n}.json").read_text())
    t = op("telemetry")
    mapped = {
        "network": op("network"),
        "observed": {"telemetry": t["telemetry"], "units": t["units"], "reference_period_s": t["reference_period_s"]},
        "nominal": {"nominal_model": t["nominal_model"]},
        "decisions": {k: op(k) for k in ("diagnosis", "investigation", "confirmation", "plan")},
        "measurement": {"measurement": op("measurement")},
        "truth": {"scenario_id": t["scenario_id"], "scenario": None, "ground_truth": rv("ground_truth"),
                  "hidden_state": {"pressure": (t.get("all_junction_pressures_m") or {}).get("values")}},
        "verification": {"verification": rv("verification")},
    }
    for name, data in mapped.items():
        schema = json.loads((d3 / "schemas" / "sections" / f"{name}.schema.json").read_text())
        errs = sorted({f"{'/'.join(map(str, e.absolute_path)) or '$'}: {e.message[:100]}"
                       for e in jsonschema.Draft202012Validator(schema).iter_errors(data)})
        print(f"  schema {name:12s} {'VALID' if not errs else 'INVALID ' + '; '.join(errs[:3])}")
