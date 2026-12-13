#!/usr/bin/env python
"""
AquaScope scenario package exporter — first vertical slice.

Runs one scenario end-to-end via an in-process TestClient (no live server
required), then writes a versioned package with physically separate operator/
and reveal/ sections.

Usage (from repo root or backend/):
    cd backend
    python scripts/export_package.py
    python scripts/export_package.py --out /tmp/aquascope-packages
    python scripts/export_package.py --spec '{"event_class":"abrupt_leak","seed":1000062,"severity":0.110265,"mismatch":0.0,"location":"121"}'

Output:
    <out>/<package_id>/
        manifest.json               schema_version, source_commit, section hashes, root_hash
        operator/                   information available to the operator at decision time
            network.json            Net1 topology
            telemetry.json          sensor time-series + nominal model
            diagnosis.json          fault classification, hypotheses, abstention status
            investigation.json      measurement recommendation (noise-aware separation)
            measurement.json        simulated reading + posterior update (null if no candidates)
            confirmation.json       confirmation gate result
            plan.json               ranked interventions + before/after predictions
        reveal/                     simulator truth — only load after operator decision is locked
            ground_truth.json       injected fault class, location, severity
            verification.json       actual post-intervention outcomes

Limitations (also embedded in manifest.json):
  - All results are simulated on EPyT-Flow / EPANET Net1; not field-validated.
  - Deployed model is Random Forest with temperature scaling on simulated Net1 data only.
  - root_hash proves byte-level integrity against the manifest; it does not prove
    authorship, physical correctness, or model validity.
  - generation_latency_s is volatile and excluded from root_hash.
  - No OS-level filesystem isolation enforced; isolation is source-commit + model-hash
    cross-check only.
  - Scenario JSON is written to backend/data/scenarios/ (gitignored) as a side effect.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

SCHEMA_VERSION = "1.0.0"
EXPORTER_VERSION = "1.0.0"

# Default: investigation-first vertical slice (abrupt leak on pipe 121).
# act-now and investigate-first diverge on this case; selected deliberately.
DEFAULT_SPEC: dict = {
    "event_class": "abrupt_leak",
    "seed": 1000062,
    "severity": 0.110265,
    "mismatch": 0.0,
    "location": "121",
}

# Top-level keys that are excluded from the section hash (volatile at runtime).
# The values are still written to the section file; only the hash is stable.
VOLATILE_SECTION_FIELDS: dict[str, list[str]] = {
    "operator/diagnosis": ["latency_ms"],
}

LIMITATIONS = [
    "All results are simulated on EPyT-Flow / EPANET Net1 — not field-validated.",
    "Deployed model is Random Forest with temperature scaling on simulated Net1 test data only.",
    "root_hash covers section file bytes and non-volatile manifest metadata; it does not "
    "prove authorship, physical correctness, or model validity.",
    "generation_latency_s is volatile and excluded from root_hash.",
    "No OS-level filesystem isolation enforced; isolation is source-commit + model-hash "
    "cross-check only. Scenario JSON written to backend/data/scenarios/ as a side effect.",
    "Net1 has no actual valves; valve_disturbance intervention may return INSUFFICIENT_EVIDENCE.",
    "Investigation v2 (EXPERIMENTAL decision-value planner) is not included in this package.",
]


# ------------------------------------------------------------------ utilities

def _git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=BACKEND, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "unknown"


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _bytes_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_hash(section_hashes: dict[str, str], non_volatile_meta: dict) -> str:
    """Deterministic root hash over section file bytes and non-volatile manifest fields.

    Volatile fields (generation_latency_s, generated_at) are excluded so the
    hash is stable across re-exports from the same commit with the same spec.
    """
    payload = {
        "meta": {k: non_volatile_meta[k] for k in sorted(non_volatile_meta)},
        "sections": {k: section_hashes[k] for k in sorted(section_hashes)},
    }
    return _bytes_sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    )


def _artifact_hash(name: str) -> str:
    p = BACKEND / "data" / "artifacts" / name
    return _file_sha256(p) if p.exists() else "file_not_found"


# ------------------------------------------------------------------ pipeline

def run_pipeline(spec: dict) -> dict:
    """Execute the full 9-step pipeline in-process via TestClient.

    Uses the shared SIM_LOCK and _SCENARIOS dict from aquascope.api — identical
    to live operation except no HTTP server is started.
    """
    from fastapi.testclient import TestClient
    from aquascope.api import app  # noqa: F401 — imports app + registers routers

    with TestClient(app, raise_server_exceptions=True) as client:

        def get(path: str) -> dict:
            r = client.get(path)
            if not r.is_success:
                raise RuntimeError(f"GET {path} → {r.status_code}: {r.text}")
            return r.json()

        def post(path: str, body: dict | None = None) -> dict:
            r = client.post(path, json=body or {})
            if not r.is_success:
                raise RuntimeError(f"POST {path} → {r.status_code}: {r.text}")
            return r.json()

        # Step 1 — topology (not scenario-specific)
        network = get("/api/network")

        # Step 2 — run scenario
        summary = post("/api/scenarios/run", spec)
        sid = summary["scenario_id"]
        print(f"  scenario_id : {sid}")

        # Step 3 — telemetry
        telemetry = get(f"/api/telemetry/{sid}")

        # Step 4 — ground truth (simulator truth → reveal/)
        ground_truth = get(f"/api/scenarios/{sid}/ground_truth")

        # Step 5 — diagnosis
        diagnosis = post(f"/api/diagnosis/{sid}", {})
        print(f"  diagnosis   : {diagnosis['status']}  "
              f"top={diagnosis['hypotheses'][0]['event_class'] if diagnosis['hypotheses'] else 'n/a'}")

        # Step 6 — measurement recommendation (also stores _last_recommendation in-memory)
        investigation = post(f"/api/investigation/{sid}", {})
        rec_node = investigation.get("recommended_node")
        print(f"  recommended : junction {rec_node or '(none)'}")

        # Step 7 — simulated field reading (null if no candidates)
        measurement: dict | None = None
        if rec_node:
            measurement = post(f"/api/investigation/{sid}/measure", {"node": rec_node})
            print(f"  measurement : {measurement.get('reading_m', '?'):.3f} m  "
                  f"consistent={measurement.get('consistent_with_a_hypothesis')}")

        # Step 8 — confirmation gate (auto mode; internally re-runs recommendation + reading)
        confirmation = post(f"/api/remediation/{sid}/confirm", {"mode": "auto"})
        print(f"  confirmation: {confirmation['status']}")

        # Step 9a — intervention plan (requires confirmation in memory)
        plan = post(f"/api/remediation/{sid}/plan")
        rec = plan.get("recommendation", {})
        print(f"  plan        : {rec.get('kind','?')} on {rec.get('target','?')}")

        # Step 9b — verify against true simulator state (→ reveal/)
        verification = post(f"/api/remediation/{sid}/verify")
        print(f"  verify      : {verification.get('actual_verdict','?')}")

    return {
        "scenario_id": sid,
        "measure_node": rec_node,
        "network": network,
        "telemetry": telemetry,
        "diagnosis": diagnosis,
        "investigation": investigation,
        "measurement": measurement,
        "confirmation": confirmation,
        "plan": plan,
        "ground_truth": ground_truth,
        "verification": verification,
    }


# ------------------------------------------------------------------ package writer

def export_package(spec: dict, out_dir: Path) -> Path:
    source_commit = _git_sha()
    model_hash = _artifact_hash("models.joblib")
    physics_hash = _artifact_hash("physics_params.json")

    print(f"Source commit : {source_commit}")
    print(f"Model hash    : {model_hash[:20]}...")
    print(f"Running pipeline...")

    t0 = time.perf_counter()
    data = run_pipeline(spec)
    elapsed = round(time.perf_counter() - t0, 2)

    print(f"Pipeline done in {elapsed}s")

    # --- directory layout
    package_id = f"pkg_{uuid.uuid4().hex[:12]}"
    pkg_dir = out_dir / package_id
    op_dir = pkg_dir / "operator"
    rv_dir = pkg_dir / "reveal"
    op_dir.mkdir(parents=True)
    rv_dir.mkdir(parents=True)

    # --- write sections and collect hashes
    operator_sections = {
        "network": data["network"],
        "telemetry": data["telemetry"],
        "diagnosis": data["diagnosis"],
        "investigation": data["investigation"],
        "measurement": data["measurement"],   # may be null
        "confirmation": data["confirmation"],
        "plan": data["plan"],
    }
    reveal_sections = {
        "ground_truth": data["ground_truth"],
        "verification": data["verification"],
    }

    section_hashes: dict[str, str] = {}
    section_volatile: dict[str, list[str]] = {}

    def _write_section(section_key: str, dir_: Path, name: str, payload) -> None:
        p = dir_ / f"{name}.json"
        content = json.dumps(payload, indent=2, sort_keys=True, default=str).encode()
        p.write_bytes(content)
        volatile = VOLATILE_SECTION_FIELDS.get(section_key, [])
        if volatile and isinstance(payload, dict):
            stripped = {k: v for k, v in payload.items() if k not in volatile}
            hash_content = json.dumps(stripped, indent=2, sort_keys=True, default=str).encode()
        else:
            hash_content = content
        section_hashes[section_key] = _bytes_sha256(hash_content)
        if volatile:
            section_volatile[section_key] = volatile

    for name, payload in operator_sections.items():
        _write_section(f"operator/{name}", op_dir, name, payload)

    for name, payload in reveal_sections.items():
        _write_section(f"reveal/{name}", rv_dir, name, payload)

    # --- manifest
    non_volatile_meta = {
        "schema_version": SCHEMA_VERSION,
        "exporter_version": EXPORTER_VERSION,
        "source_commit": source_commit,
        "scenario_id": data["scenario_id"],
        "package_id": package_id,
        "session_id": None,
        "spec": spec,
        "model_hash": model_hash,
        "physics_params_hash": physics_hash,
        "measure_node_used": data["measure_node"],
    }

    root_hash = _canonical_hash(section_hashes, non_volatile_meta)

    manifest = {
        **non_volatile_meta,
        # volatile fields — excluded from root_hash
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "generation_latency_s": elapsed,
        # integrity
        "sections": {
            key: {"hash": h, "volatile": False,
                  **({"volatile_fields_excluded_from_hash": section_volatile[key]} if key in section_volatile else {})}
            for key, h in sorted(section_hashes.items())
        },
        "root_hash": root_hash,
        "limitations": LIMITATIONS,
    }

    manifest_bytes = json.dumps(manifest, indent=2, sort_keys=True).encode()
    (pkg_dir / "manifest.json").write_bytes(manifest_bytes)

    return pkg_dir


# ------------------------------------------------------------------ validation

def validate_package(pkg_dir: Path) -> bool:
    """Re-derive root_hash from section files and compare to manifest. Returns True if OK."""
    manifest_path = pkg_dir / "manifest.json"
    if not manifest_path.exists():
        print(f"FAIL: manifest.json not found in {pkg_dir}")
        return False

    manifest = json.loads(manifest_path.read_bytes())
    errors: list[str] = []

    # Check each section file exists and hash matches (stripping declared volatile fields, same as export)
    for section, info in manifest["sections"].items():
        section_path = pkg_dir / Path(section).with_suffix(".json")
        if not section_path.exists():
            errors.append(f"missing section file: {section}.json")
            continue
        raw = section_path.read_bytes()
        volatile = info.get("volatile_fields_excluded_from_hash", [])
        if volatile:
            payload = json.loads(raw)
            stripped = {k: v for k, v in payload.items() if k not in volatile}
            hash_content = json.dumps(stripped, indent=2, sort_keys=True, default=str).encode()
        else:
            hash_content = raw
        actual_hash = _bytes_sha256(hash_content)
        if actual_hash != info["hash"]:
            errors.append(f"hash mismatch: {section}  expected={info['hash'][:12]}  got={actual_hash[:12]}")

    # Re-derive root_hash
    non_volatile_keys = {
        "schema_version", "exporter_version", "source_commit", "scenario_id",
        "package_id", "session_id", "spec", "model_hash", "physics_params_hash",
        "measure_node_used",
    }
    non_volatile_meta = {k: manifest[k] for k in non_volatile_keys}
    section_hashes = {k: v["hash"] for k, v in manifest["sections"].items()}
    expected_root = _canonical_hash(section_hashes, non_volatile_meta)

    if expected_root != manifest["root_hash"]:
        errors.append(f"root_hash mismatch  expected={expected_root[:20]}  got={manifest['root_hash'][:20]}")

    if errors:
        for e in errors:
            print(f"  FAIL: {e}")
        return False

    print(f"  OK  root_hash verified: {manifest['root_hash'][:20]}...")
    return True


# ------------------------------------------------------------------ main

def main():
    parser = argparse.ArgumentParser(description="Export an AquaScope versioned scenario package.")
    parser.add_argument(
        "--out", default=str(BACKEND.parent / "packages"),
        help="Output directory (default: <repo-root>/packages/)",
    )
    parser.add_argument(
        "--spec", default=None,
        help="JSON scenario spec; overrides built-in default.",
    )
    args = parser.parse_args()

    spec = json.loads(args.spec) if args.spec else DEFAULT_SPEC
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("AquaScope Package Exporter")
    print(f"Schema: {SCHEMA_VERSION}  Exporter: {EXPORTER_VERSION}")
    print(f"Spec  : {spec}")
    print("=" * 60)

    pkg_dir = export_package(spec, out_dir)

    print("-" * 60)
    print("Validating package...")
    ok = validate_package(pkg_dir)

    print("=" * 60)
    if ok:
        print(f"SUCCESS  {pkg_dir}")
    else:
        print(f"EXPORT COMPLETE but validation FAILED  {pkg_dir}")
        sys.exit(1)

    manifest = json.loads((pkg_dir / "manifest.json").read_bytes())
    print(f"  package_id    : {manifest['package_id']}")
    print(f"  scenario_id   : {manifest['scenario_id']}")
    print(f"  source_commit : {manifest['source_commit']}")
    print(f"  root_hash     : {manifest['root_hash']}")
    print(f"  operator/     : {list((pkg_dir / 'operator').iterdir())!r}")
    print(f"  reveal/       : {list((pkg_dir / 'reveal').iterdir())!r}")


if __name__ == "__main__":
    main()
