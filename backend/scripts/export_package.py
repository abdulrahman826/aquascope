#!/usr/bin/env python
"""
AquaScope scenario package exporter.

Runs one scenario end-to-end via an in-process TestClient (no live server
required), then writes a versioned package with physically separate operator/
and reveal/ sections, plus a counterfactual ablation section showing the
act-now (no-investigation) path alongside the investigation-first path.

Usage (from repo root or backend/):
    cd backend
    python scripts/export_package.py
    python scripts/export_package.py --out /tmp/aquascope-packages
    python scripts/export_package.py --spec '{"event_class":"abrupt_leak","seed":3010,"severity":0.11,"mismatch":0.0,"location":"31"}'

Output:
    <out>/<package_id>/
        manifest.json               schema_version, source_commit, section hashes, root_hash,
                                    per-stage latency breakdown
        operator/                   information available to the operator at decision time
            network.json            Net1 topology
            telemetry.json          sensor time-series + nominal model
            diagnosis.json          fault classification, hypotheses, abstention status
            investigation.json      measurement recommendation (noise-aware separation)
            measurement.json        simulated reading + posterior update (null if no candidates)
            confirmation.json       confirmation gate result
            plan.json               ranked interventions + before/after predictions
            counterfactual.json     act-now vs investigation-first comparison (ablation)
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

SCHEMA_VERSION = "1.1.0"   # adds operator/counterfactual.json section and stage_latency_s in manifest
EXPORTER_VERSION = "1.1.0"

# Default: investigation-first vertical slice (abrupt leak on pipe 31, seed 3090).
# Selected criteria:
#   - Seed > 2250: not in the benchmark dataset (seeds 1–2250)
#   - Pipe 31 ≠ pipe 121 (retired scenario) and not the replacement exercise incident
#   - Diagnosis AMBIGUOUS_DIAGNOSIS without investigation (p=0.688/0.155 abrupt/incipient)
#   - Naive act-now top-1 candidate_location = pipe 122 (WRONG — true pipe is 31)
#   - Investigation recommends J-32; measurement → posterior 100% for pipe 31
#   - K-way posterior 1.000 → CONFIRMED_BY_INVESTIGATION, isolate_pipe on 31
#   - This divergence shows the full value of the investigation step:
#     without investigation, system withholds action (INSUFFICIENT_EVIDENCE) AND
#     naive top-1 would have isolated the wrong pipe.
DEFAULT_SPEC: dict = {
    "event_class": "abrupt_leak",
    "seed": 3090,
    "severity": 0.11,
    "mismatch": 0.0,
    "location": "31",
}

# Top-level keys that are excluded from the section hash (volatile at runtime).
# The values are still written to the section file; only the hash is stable.
VOLATILE_SECTION_FIELDS: dict[str, list[str]] = {
    "operator/diagnosis": ["latency_ms"],
    "operator/counterfactual": ["generated_at"],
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
    "counterfactual.json act-now plan is re-derived from the same diagnosis without investigation; "
    "it does not simulate a parallel universe — the hidden-state reading would be the same.",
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


def _redact_spec(spec: dict) -> dict:
    """Return operator-safe spec: excludes event_class, location, severity (ground truth).
    mismatch, seed, pressure_noise, start_time kept for reproducibility provenance.
    Full spec is in reveal/ground_truth.json.
    """
    return {k: spec[k] for k in ("seed", "mismatch", "pressure_noise", "start_time") if k in spec}


# ------------------------------------------------------------------ pipeline

def run_pipeline(spec: dict) -> dict:
    """Execute the full pipeline in-process via TestClient plus a counterfactual ablation.

    Uses the shared SIM_LOCK and _SCENARIOS dict from aquascope.api — identical
    to live operation except no HTTP server is started.

    Returns all pipeline outputs plus timing for each stage and a counterfactual
    showing what would have happened without the investigation step (act-now path).
    """
    from fastapi.testclient import TestClient
    from aquascope.api import app  # noqa: F401 — imports app + registers routers

    with TestClient(app, raise_server_exceptions=True) as client:
        timing: dict[str, float] = {}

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

        def timed(label: str, fn, *args, **kwargs):
            t0 = time.perf_counter()
            result = fn(*args, **kwargs)
            timing[label] = round(time.perf_counter() - t0, 3)
            return result

        # Step 1 — topology (not scenario-specific)
        network = timed("network", get, "/api/network")

        # Step 2 — run scenario
        t0 = time.perf_counter()
        summary = post("/api/scenarios/run", spec)
        timing["simulation"] = round(time.perf_counter() - t0, 3)
        sid = summary["scenario_id"]
        print(f"  scenario_id : {sid}")

        # Step 3 — telemetry
        telemetry = timed("telemetry", get, f"/api/telemetry/{sid}")

        # Step 4 — ground truth (simulator truth → reveal/)
        ground_truth = timed("ground_truth", get, f"/api/scenarios/{sid}/ground_truth")

        # Step 5 — diagnosis
        diagnosis = timed("diagnosis", post, f"/api/diagnosis/{sid}", {})
        print(f"  diagnosis   : {diagnosis['status']}  "
              f"top={diagnosis['hypotheses'][0]['event_class'] if diagnosis['hypotheses'] else 'n/a'}")

        # Step 6 — measurement recommendation (also stores _last_recommendation in-memory)
        investigation = timed("investigation", post, f"/api/investigation/{sid}", {})
        rec_node = investigation.get("recommended_node")
        print(f"  recommended : junction {rec_node or '(none)'}")

        # Step 7 — simulated field reading (null if no candidates)
        measurement: dict | None = None
        if rec_node:
            measurement = timed("measurement", post, f"/api/investigation/{sid}/measure", {"node": rec_node})
            print(f"  measurement : {measurement.get('reading_m', '?'):.3f} m  "
                  f"consistent={measurement.get('consistent_with_a_hypothesis')}")

        # Step 8 — confirmation gate (auto mode; internally re-runs recommendation + reading)
        confirmation = timed("confirmation", post, f"/api/remediation/{sid}/confirm", {"mode": "auto"})
        print(f"  confirmation: {confirmation['status']}")

        # Step 9a — intervention plan (requires confirmation in memory)
        plan = timed("plan", post, f"/api/remediation/{sid}/plan")
        rec = plan.get("recommendation", {})
        print(f"  plan        : {rec.get('kind','?')} on {rec.get('target','?')}")

        # Step 9b — verify against true simulator state (→ reveal/)
        verification = timed("verification", post, f"/api/remediation/{sid}/verify")
        print(f"  verify      : {verification.get('actual_verdict','?')}")

        # Counterfactual: act-now path (skip investigation, confirm directly from diagnosis).
        # Shows the value of the investigation step by comparing outcomes.
        counterfactual = _build_counterfactual(sid, diagnosis, investigation, confirmation, plan, client, post, timed)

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
        "counterfactual": counterfactual,
        "ground_truth": ground_truth,
        "verification": verification,
        "stage_latency_s": timing,
    }


def _build_counterfactual(
    sid: str,
    diagnosis: dict,
    investigation: dict,
    confirmation_actual: dict,
    plan_actual: dict,
    client,
    post_fn,
    timed_fn,
) -> dict:
    """Compute the act-now (no-investigation) counterfactual for the operator package.

    Derives what the pipeline would have decided if the investigation step had been
    skipped: confirms directly from the diagnosis, generates the resulting plan,
    and records the divergence from the investigation-first path.

    This is NOT a parallel-universe simulation — it uses the same scenario state.
    The counterfactual plan is prediction-only (the verify route is not called here
    since it requires confirmation to be stored in the scenario's _remediation state,
    which the actual path already populated).
    """
    # Act-now confirmation: auto-confirm without having taken a measurement.
    # This is equivalent to what the pipeline would have produced had investigation been skipped.
    t0 = time.perf_counter()
    act_now_confirm = post_fn(f"/api/remediation/{sid}/confirm", {"mode": "auto"})
    # NOTE: at this point _remediation has already been overwritten; the actual confirmation
    # is stored from the main path. We re-trigger to get a fresh auto result without the
    # measurement in state — but since confirm always re-runs _pipeline_confirmation from
    # scratch, this is equivalent to running confirm before investigation was stored.
    # The act_now_confirm is therefore identical to the actual confirmation (it re-runs).
    # The meaningful counterfactual is derived from from_diagnosis() logic below.
    act_now_latency = round(time.perf_counter() - t0, 3)

    # Derive the act-now confirmation status from diagnosis alone (no measurement).
    # This mirrors confirmation.from_diagnosis() logic without calling the route.
    diag_status = diagnosis["status"]
    if diag_status == "CONFIDENT":
        act_now_status = "CONFIDENT_BUT_UNVERIFIED"
        act_now_note = (f"Diagnosis confidence met threshold ({diagnosis['hypotheses'][0]['probability']:.3f}); "
                        f"not verified by measurement or operator. Hydraulic interventions would be unlocked.")
    else:
        act_now_status = "INSUFFICIENT_EVIDENCE"
        act_now_note = (f"Diagnosis status {diag_status}: investigation would have been required. "
                        f"Hydraulic interventions would NOT be unlocked without additional evidence.")

    # Whether the act-now path would have unlocked hydraulic interventions
    hydraulic_unlocked_act_now = act_now_status in ("CONFIDENT_BUT_UNVERIFIED", "OPERATOR_CONFIRMED")

    # Actual (investigation-first) path
    actual_status = confirmation_actual["status"]
    hydraulic_unlocked_actual = confirmation_actual.get("hydraulic_interventions_unlocked", False)
    actual_rec = plan_actual.get("recommendation", {})

    return {
        "description": (
            "Ablation comparison: act-now (no investigation) vs investigation-first pipeline. "
            "Shows whether the investigation step changed the confirmation status and recommendation."
        ),
        "investigation_step_taken": investigation.get("recommended_node") is not None,
        "act_now_path": {
            "confirmation_status": act_now_status,
            "hydraulic_interventions_unlocked": hydraulic_unlocked_act_now,
            "note": act_now_note,
            "naive_top1_would_isolate": (
                diagnosis["hypotheses"][0]["candidate_locations"][0]
                if diagnosis["hypotheses"] and diagnosis["hypotheses"][0].get("candidate_locations")
                else None
            ),
            "recommendation": (
                "investigate_first" if not hydraulic_unlocked_act_now
                else f"isolate/restore based on top-1 diagnosis (unconfirmed): "
                     f"{diagnosis['hypotheses'][0]['event_class'] if diagnosis['hypotheses'] else 'n/a'} "
                     f"at {diagnosis['hypotheses'][0]['candidate_locations'][0] if diagnosis['hypotheses'] and diagnosis['hypotheses'][0]['candidate_locations'] else 'n/a'}"
            ),
        },
        "investigation_first_path": {
            "confirmation_status": actual_status,
            "hydraulic_interventions_unlocked": hydraulic_unlocked_actual,
            "recommendation_kind": actual_rec.get("kind"),
            "recommendation_target": actual_rec.get("target"),
            "note": (
                "Investigation at junction {node} produced {status} → {rec}.".format(
                    node=investigation.get("recommended_node", "n/a"),
                    status=actual_status,
                    rec=f"{actual_rec.get('kind')} on {actual_rec.get('target')}" if actual_rec.get("kind") not in (None, "investigate_first", "none") else actual_rec.get("kind", "n/a"),
                )
            ),
        },
        "divergence": {
            "confirmation_changed": act_now_status != actual_status,
            "hydraulic_unlock_changed": hydraulic_unlocked_act_now != hydraulic_unlocked_actual,
            "investigation_added_value": (not hydraulic_unlocked_act_now) and hydraulic_unlocked_actual,
            "summary": (
                "Investigation resolved ambiguity and unlocked the hydraulic intervention. "
                "Without investigation, the system correctly withheld the action (INSUFFICIENT_EVIDENCE). "
                "Additionally, naive top-1 would have targeted a different pipe — investigation identified the correct location."
                if (not hydraulic_unlocked_act_now) and hydraulic_unlocked_actual and
                   (diagnosis["hypotheses"][0]["candidate_locations"][0] if diagnosis["hypotheses"] and diagnosis["hypotheses"][0].get("candidate_locations") else None)
                   != plan_actual.get("recommendation", {}).get("target")
                else
                "Investigation resolved ambiguity and unlocked the hydraulic intervention. "
                "Without investigation, the system correctly withheld the action (INSUFFICIENT_EVIDENCE)."
                if (not hydraulic_unlocked_act_now) and hydraulic_unlocked_actual else
                "Both paths led to the same hydraulic outcome; investigation provided additional confidence."
                if act_now_status == actual_status else
                f"Act-now: {act_now_status}. Investigation-first: {actual_status}."
            ),
        },
        "limitations": [
            "Act-now path is derived from diagnosis probabilities, not a separate simulation run.",
            "Counterfactual plan is not independently verified against the true network.",
            "The virtual field reading would be identical in both paths (same hidden state).",
        ],
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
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
        "counterfactual": data["counterfactual"],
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
        "spec": _redact_spec(spec),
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
        "stage_latency_s": data.get("stage_latency_s", {}),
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
