"""AquaScope Package Contract 2.0 producer (docs/integration/AQUASCOPE_CONTRACT_2.0.md).

One scenario → two folders:

    operator/  manifest.core.json  manifest.json  network.json observed.json nominal.json decisions.json measurement.json
    reveal/    manifest.core.json  manifest.json  link.json  truth.json verification.json counterfactuals.json evaluation.json

Integrity (order matters): reveal core (with a 32-byte nonce) → C = sha256(reveal core); operator core carries C →
R_op = sha256(operator core); link.json binds R_op and C. The operator half contains no simulator truth and no scenario
identifier of any kind (R2). Every value comes from aquascope.engine; nothing is computed here.
"""
from __future__ import annotations

import copy
import functools
import hashlib
import importlib.metadata as md
import json
import platform
import re
import secrets
import subprocess
from pathlib import Path
from typing import Optional


from .. import config as C
from .. import engine as E
from ..damage import truth_payload as damage_truth_payload
from ..network import topology
from ..remediation.evaluate import TrueNetwork
from ..simulation import ScenarioSpec, hydraulic_model, resolve, run_scenario, scenario_id
from .canonical import MAX_FILE_BYTES, Rejected, check_file_set, encode, parse, sha256

SCHEMA_VERSION = "2.0.0"
PRODUCER = {"name": "aquascope-main/contract", "version": "2.0.0"}
OPERATOR_SECTIONS = ("network", "observed", "nominal", "decisions", "measurement")
REVEAL_SECTIONS = ("truth", "verification", "counterfactuals", "evaluation")   # + optional "remediation"
PACKAGE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")

# Operator data must never carry these keys (truth, or anything that identifies the hidden scenario).
OPERATOR_FORBIDDEN_KEYS = {"scenario_id", "spec", "ground_truth", "hidden_state", "model_mismatch", "true_fault",
                           "true_class", "true_location", "per_step_event_active", "diagnosis_matched_truth",
                           "hypothesis_fault_truth", "seed", "start_time", "fault"}
LEGACY_SCENARIO_ID = re.compile(r"^[a-z_]+-[0-9a-f]{10}$")

# Seeds used by Main's benchmark: dataset.csv (1..2250) and the fresh held-out set (remediation.evaluate).
BENCHMARK_SEED_RANGES = ((1, 2250), (1_000_001, 1_000_600))
# Live and demonstration scenarios draw seeds from here only: above every benchmark seed (one auditable rule; the
# same threshold AquaScope 3D's evidence guard checks).
DEMO_SEED_RANGE = (7_000_001, 9_999_999)
# Live sessions draw their seeds from the top of that range, so they never coincide with a recorded package
# (Operator Exercise 7,000,001+, Scenario Library 8,000,001+).
LIVE_SEED_RANGE = (9_000_001, 9_999_999)


# ------------------------------------------------------------------ provenance
def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(C.ROOT), *args], capture_output=True, text=True, check=True).stdout


@functools.lru_cache(maxsize=1)
def source_block() -> dict:
    """Where the package came from. Refuses (never invents) a commit it cannot read."""
    try:
        commit = _git("rev-parse", "HEAD").strip()
        dirty = bool(_git("status", "--porcelain", "--untracked-files=no", "--", ".").strip())
    except Exception as e:  # git missing or not a checkout
        raise Rejected(f"cannot read the AquaScope Main commit ({e}); packages need a real source commit") from e
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise Rejected(f"unexpected commit id {commit!r}")
    from ..api import app
    openapi = sha256(encode(json.loads(json.dumps(app.openapi()))))
    art = {n: (sha256((C.ARTIFACT_DIR / n).read_bytes()) if (C.ARTIFACT_DIR / n).exists() else None)
           for n in ("models.joblib", "selection.json", "physics_params.json")}
    art["Net1.inp"] = sha256(C.NET1_INP.read_bytes())
    runtime = {"python": platform.python_version(),
               **{p: md.version(p) for p in ("numpy", "scikit-learn", "epyt-flow", "fastapi")}}
    return {"aquascope_commit": commit, "commit_dirty": dirty, "api_version": app.version, "openapi_sha256": openapi,
            "artifact_sha256": art, "runtime": runtime, "hydraulic_model": hydraulic_model()}


# ------------------------------------------------------------------ truth guards
def redact(o):
    """Remove every key named scenario_id (route payloads carry it; operator data must not)."""
    if isinstance(o, dict):
        return {k: redact(v) for k, v in o.items() if k != "scenario_id"}
    if isinstance(o, list):
        return [redact(v) for v in o]
    return o


def assert_no_truth(o, secret_ids: tuple[str, ...] = (), where: str = "$") -> None:
    """Operator data: no forbidden key anywhere, and no string containing the hidden scenario identifier."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k in OPERATOR_FORBIDDEN_KEYS:
                raise Rejected(f"truth key {k!r} at {where}")
            assert_no_truth(v, secret_ids, f"{where}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            assert_no_truth(v, secret_ids, f"{where}/{i}")
    elif isinstance(o, str):
        if LEGACY_SCENARIO_ID.fullmatch(o) or any(s and s in o for s in secret_ids):
            raise Rejected(f"scenario identifier in operator data at {where}")


def benchmark_seed(seed: int) -> bool:
    return any(lo <= seed <= hi for lo, hi in BENCHMARK_SEED_RANGES)


@functools.lru_cache(maxsize=1)
def _tracked_data() -> dict[str, tuple[str, frozenset]]:
    """Main's committed data (git-tracked CSV/JSON under backend/data): text and the integer seeds it records."""
    import csv
    files = _git("ls-files", "--", "data").split()
    out = {}
    for rel in files:
        if not rel.endswith((".csv", ".json")):
            continue
        path = C.ROOT / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        seeds = set()
        if rel.endswith(".csv"):
            for row in csv.DictReader(text.splitlines()):
                v = row.get("seed")
                if v not in (None, ""):
                    try:
                        seeds.add(int(float(v)))
                    except ValueError:
                        pass
        else:
            seeds.update(int(m) for m in re.findall(r'"seed"\s*:\s*(\d+)', text))
        out[rel] = (text, frozenset(seeds))
    return out


def membership(sid: str, seed: int) -> dict:
    """Which committed data files mention this scenario: the evidence that a demonstration is not a benchmark case."""
    data = _tracked_data()
    return {"scenario_id": sorted(f for f, (t, _) in data.items() if sid in t),
            "seed": sorted(f for f, (_, seeds) in data.items() if seed in seeds),
            "checked": {"scenario_id": sid, "seed": seed},
            "files_scanned": len(data), "scope": "git-tracked backend/data/**/*.csv|json at the source commit",
            "benchmark_seed_ranges": [list(x) for x in BENCHMARK_SEED_RANGES],
            "in_benchmark_seed_range": benchmark_seed(seed)}


# ------------------------------------------------------------------ sections
R_ = lambda n: {"kind": "route", "name": n}        # noqa: E731
F_ = lambda n: {"kind": "function", "name": n}     # noqa: E731


def envelope(section: str, visibility: str, sources: list, units: dict, data: dict) -> dict:
    return {"schema": "aquascope.package.section", "schema_version": SCHEMA_VERSION, "section": section,
            "visibility": visibility, "sources": sources, "aquascope_commit": source_block()["aquascope_commit"],
            "units": units, "data": data}


def network_section() -> dict:
    net = topology()
    return envelope("network", "reference", [R_("GET /api/network")], net["units"], net)


def observed_section(sc: dict) -> dict:
    t = E.telemetry(sc)
    return envelope("observed", "observed", [R_("GET /api/telemetry/{id}")], {"pressure": C.PRESSURE_UNIT, "flow": "L/s", "time": "s"},
                    {k: t[k] for k in ("telemetry", "units", "reference_period_s")})


def nominal_section(sc: dict) -> dict:
    t = E.telemetry(sc)
    return envelope("nominal", "model_output",
                    [R_("GET /api/telemetry/{id}"), F_("aquascope.simulation.nominal()")],
                    {"pressure": C.PRESSURE_UNIT, "flow": "L/s", "time": "s"},
                    {"nominal_model": t["nominal_model"], "full_state": E.nominal_full_state(len(sc["telemetry"]["time"]))})


def diagnosis_view(d: dict) -> dict:
    d = redact(copy.deepcopy(d))
    d.pop("latency_ms", None)           # wall-clock timing, not engineering data (keeps exports byte-identical)
    return d


def decisions_section(r: dict) -> dict:
    return envelope("decisions", "model_output",
                    [R_("POST /api/diagnosis/{id}"), R_("POST /api/investigation/{id}"),
                     R_("POST /api/remediation/{id}/confirm"), R_("POST /api/remediation/{id}/plan"),
                     F_("aquascope.engine.choices"), F_("aquascope.engine.decision")],
                    {"pressure": C.PRESSURE_UNIT, "flow": "L/s", "time": "s"},
                    redact({"diagnosis": diagnosis_view(r["diagnosis"]), "investigation": r["investigation"],
                            "confirmation": r["confirmation"], "plan": r["plan"], "choices": r["choices"],
                            "decision": r["decision"],
                            **({"automatic": r["automatic"], "operator_confirmation": r["operator_confirmation"]}
                               if r.get("operator_confirmation") else {})}))


def measurement_section(r: dict) -> dict:
    return envelope("measurement", "observed", [R_("POST /api/investigation/{id}/measure")], {"reading": C.PRESSURE_UNIT},
                    {"measurement": redact(r["measurement"])})


def truth_section(r: dict) -> dict:
    sc = r["scenario"]
    gt = {k: v for k, v in sc["ground_truth"].items() if k != "per_step_event_active"}
    hs = sc["hidden_state"]
    return envelope("truth", "simulator_truth",
                    [R_("POST /api/scenarios/run"), R_("GET /api/scenarios/{id}/ground_truth"),
                     F_("aquascope.simulation.run_scenario()['hidden_state']")],
                    {"pressure": C.PRESSURE_UNIT, "flow": "L/s", "time": "s"},
                    {"scenario_id": sc["scenario_id"],
                     "scenario": {"spec": sc["spec"], "network_id": sc["network_id"],
                                  "simulation_mode": sc["simulation_mode"], "model_mismatch": sc["model_mismatch"],
                                  "sensor_config": sc["sensor_config"],
                                  "metadata": {k: v for k, v in sc["metadata"].items() if k != "runtime_s"},
                                  "hydraulic_model": hs.get("hydraulic_model")},
                     "ground_truth": gt,
                     **({"damage": dmg} if (dmg := damage_truth_payload(sc)) else {}),
                     "hidden_state": {"pressure": hs["pressure"], "flow": hs.get("flow"),
                                      "leak_flow_L_s": hs.get("leak_flow_L_s"),
                                      "time_s": sc["telemetry"]["time"]}})


def verification_section(r: dict) -> dict:
    return envelope("verification", "simulator_truth", [R_("POST /api/remediation/{id}/verify")],
                    {"pressure": C.PRESSURE_UNIT, "flow": "L/s", "time": "h"}, {"verification": redact(r["verification"])})


def counterfactuals_section(r: dict) -> dict:
    return envelope("counterfactuals", "simulator_truth",
                    [F_("aquascope.remediation.evaluate.TrueNetwork(spec).outcome(Intervention)")],
                    {"pressure": C.PRESSURE_UNIT, "flow": "L/s"},
                    {"outcomes": r["counterfactuals"],
                     "cross_check": {"status": "not_applicable",
                                     "reason": "demonstration scenario: its seed is outside every benchmark seed "
                                               "range, so it has no evaluation rows to cross-check against"}})


def remediation_section(r: dict) -> dict:
    """Optional reveal section of recorded packages: Main's remediation simulation for no action, every ranked
    hydraulic candidate and the three policies' actions (so an offline viewer can show any approved action's outcome)."""
    ivs = E.all_candidate_interventions(r["plan"], r["choices"])
    return envelope("remediation", "simulator_truth",
                    [F_("aquascope.remediation.simulate.run"), F_("aquascope.remediation.metrics.evaluate"),
                     F_("aquascope.remediation.evaluate.TrueNetwork(spec).outcome")],
                    {"pressure": C.PRESSURE_UNIT, "flow": "L/s", "time": "h", "volume": "m3"},
                    E.remediation_section_data(r["_tn"], ivs, operator_safe=False))


def evaluation_section(r: dict) -> dict:
    ds = C.ARTIFACT_DIR / "dataset.csv"
    return envelope("evaluation", "evaluation", [{"kind": "file", "name": "backend/data/artifacts/dataset.csv"}],
                    {"pressure": C.PRESSURE_UNIT, "flow": "L/s"},
                    {"rows": [], "csv": "backend/data/artifacts/dataset.csv",
                     "csv_sha256": sha256(ds.read_bytes()) if ds.exists() else None,
                     "case_status": "demonstration_not_evaluation",
                     "note": "A single demonstration scenario says nothing about accuracy in general; see Main's "
                             "benchmark reports for evaluated performance.",
                     "membership_check": r["membership"]})


# ------------------------------------------------------------------ the full pipeline for one scenario
def run_pipeline(spec: ScenarioSpec, *, allow_benchmark_seed: bool = False) -> dict:
    """simulate → diagnose → investigate → measure → confirm → plan → choices → decision → verify → counterfactuals.
    Engine functions only; never the HTTP scenario cache (backend/data/scenarios) or the benchmark."""
    spec = resolve(spec)
    if not (DEMO_SEED_RANGE[0] <= spec.seed <= DEMO_SEED_RANGE[1]) and not allow_benchmark_seed:
        raise Rejected(f"seed {spec.seed} is outside the demonstration range {DEMO_SEED_RANGE[0]}–{DEMO_SEED_RANGE[1]} "
                       "(packages are never benchmark cases)")
    sc = run_scenario(spec)
    mem = membership(sc["scenario_id"], spec.seed)
    if (mem["scenario_id"] or mem["seed"]) and not allow_benchmark_seed:
        raise Rejected(f"scenario overlaps Main's committed data (a demonstration must not): {mem}")
    d = E.diagnosis(sc)
    rec = E.investigation(sc, d)
    node = rec.get("recommended_node")
    m = E.measurement(sc, rec, node) if node and rec.get("candidates") else None
    cd, path = E.confirm_auto(sc, d)
    plan_r = E.plan(sc, d)
    pv = E.plan_payload(sc)
    ch = E.choices(d, plan_r)
    tn = TrueNetwork(ScenarioSpec(**sc["spec"]))
    return {"_tn": tn, "scenario": sc, "diagnosis": E.plain(d), "investigation": E.plain(rec), "measurement": E.plain(m),
            "confirmation": E.confirmation_payload(cd, path, d), "plan": pv, "choices": ch,
            "decision": E.decision(d, cd, plan_r, pv), "verification": E.verify_recommended(sc),
            "counterfactuals": E.counterfactual_outcomes(sc, ch, tn), "membership": mem}


# ------------------------------------------------------------------ assembly and verification
def _entries(files: dict[str, bytes]) -> list[dict]:
    return [{"file": f, "sha256": sha256(b), "bytes": len(b)} for f, b in sorted(files.items())]


def build(op: dict[str, dict], rv: dict[str, dict], *, package_id: str, display_label: str, nonce: str,
          created_utc: str, secret_ids: tuple[str, ...] = ()) -> dict:
    if not PACKAGE_ID.fullmatch(package_id):
        raise Rejected(f"invalid package id {package_id!r}")
    if not re.fullmatch(r"[0-9a-f]{64}", nonce):
        raise Rejected("nonce must be 32 random bytes, hex")
    for name, env in op.items():
        assert_no_truth(env, secret_ids, name)
    assert_no_truth({"display_label": display_label, "package_id": package_id}, secret_ids, "manifest")
    op_b = {f"{k}.json": encode(v) for k, v in op.items()}
    rv_b = {f"{k}.json": encode(v) for k, v in rv.items()}
    for n, b in [*op_b.items(), *rv_b.items()]:
        if len(b) > MAX_FILE_BYTES:
            raise Rejected(f"{n} exceeds {MAX_FILE_BYTES} bytes")
    rp = encode({"schema": "aquascope.package.reveal.core", "schema_version": SCHEMA_VERSION, "package_id": package_id,
                 "nonce": nonce, "sections": _entries(rv_b)})
    c = sha256(rp)
    src = {k: v for k, v in source_block().items()}
    oc = encode({"schema": "aquascope.package.operator.core", "schema_version": SCHEMA_VERSION,
                 "package_id": package_id, "display_label": display_label, "producer": PRODUCER, "source": src,
                 "sections": _entries(op_b), "reveal_commitment": {"alg": "sha256", "value": c}})
    r_op = sha256(oc)
    link = encode({"schema": "aquascope.package.reveal.link", "schema_version": SCHEMA_VERSION,
                   "package_id": package_id, "operator_root": r_op, "reveal_commitment": c})
    vol = lambda core: encode({"schema": "aquascope.package.volatile", "schema_version": SCHEMA_VERSION,  # noqa: E731
                               "core_sha256": sha256(core), "volatile": {"created_utc": created_utc}})
    return {"operator": {**op_b, "manifest.core.json": oc, "manifest.json": vol(oc)},
            "reveal": {**rv_b, "manifest.core.json": rp, "link.json": link, "manifest.json": vol(rp)},
            "roots": {"package_id": package_id, "operator_root": r_op, "reveal_commitment": c}}


def package_from_pipeline(r: dict, *, package_id: str, display_label: str, nonce: Optional[str] = None,
                          created_utc: str, with_remediation: bool = False) -> dict:
    op = {"network": network_section(), "observed": observed_section(r["scenario"]),
          "nominal": nominal_section(r["scenario"]), "decisions": decisions_section(r),
          "measurement": measurement_section(r)}
    rv = {"truth": truth_section(r), "verification": verification_section(r),
          "counterfactuals": counterfactuals_section(r), "evaluation": evaluation_section(r)}
    if with_remediation:
        rv["remediation"] = remediation_section(r)
    secret = (r["scenario"]["scenario_id"],)
    return build(op, rv, package_id=package_id, display_label=display_label, nonce=nonce or secrets.token_hex(32),
                 created_utc=created_utc, secret_ids=secret)


def _verify_half(files: dict[str, bytes], role: str) -> dict:
    core = parse(files["manifest.core.json"])
    check_file_set(core["sections"], list(files), role)
    if core.get("schema_version", "").split(".")[0] != SCHEMA_VERSION.split(".")[0]:
        raise Rejected(f"{role}: unsupported schema_version {core.get('schema_version')}")
    for e in core["sections"]:
        b = files[e["file"]]
        if sha256(b) != e["sha256"] or len(b) != e["bytes"]:
            raise Rejected(f"{role}/{e['file']} hash/length mismatch")
        parse(b)
    vol = parse(files["manifest.json"])
    if vol["core_sha256"] != sha256(files["manifest.core.json"]):
        raise Rejected(f"{role}/manifest.json does not point at its manifest.core.json")
    return core


def verify_files(op: dict[str, bytes], rv: Optional[dict[str, bytes]] = None) -> dict:
    """Producer-side verification (the 3D importer re-checks everything independently)."""
    oc = _verify_half(op, "operator")
    for n, b in op.items():
        assert_no_truth(parse(b), (), f"operator/{n}")
    out = {"package_id": oc["package_id"], "operator_root": sha256(op["manifest.core.json"]),
           "reveal_commitment": oc["reveal_commitment"]["value"]}
    if rv is not None:
        if sha256(rv["manifest.core.json"]) != out["reveal_commitment"]:
            raise Rejected("reveal does not match the operator's commitment")
        rp = _verify_half(rv, "reveal")
        link = parse(rv["link.json"])
        if (link["operator_root"], link["reveal_commitment"], link["package_id"], rp["package_id"]) != \
                (out["operator_root"], out["reveal_commitment"], out["package_id"], out["package_id"]):
            raise Rejected("reveal link inconsistent")
        out["reveal"] = "verified"
    return out


def write(built: dict, dest: Path, *, include_reveal: bool = True, replace: bool = False) -> None:
    for role in ("operator", "reveal") if include_reveal else ("operator",):
        d = dest / role
        if d.exists() and any(d.iterdir()) and not replace:
            raise Rejected(f"{d} is not empty (pass replace=True to overwrite this generated package)")
        d.mkdir(parents=True, exist_ok=True)
        for old in d.iterdir():
            old.unlink()
        for f, b in built[role].items():
            (d / f).write_bytes(b)


def read(dest: Path) -> tuple[dict[str, bytes], Optional[dict[str, bytes]]]:
    op = {p.name: p.read_bytes() for p in (dest / "operator").iterdir()}
    rv = {p.name: p.read_bytes() for p in (dest / "reveal").iterdir()} if (dest / "reveal").exists() else None
    return op, rv


def internal_scenario_id(spec: ScenarioSpec) -> str:
    """Main's internal (benchmark/cache) identifier. Never leaves Main except inside the reveal truth section."""
    return scenario_id(resolve(spec))


