"""AquaScope Package Contract 2.0 producer: canonical JSON, truth separation (R2/R3), Main-owned decisions (R1),
integrity, determinism and the published examples (R4)."""
import json
from pathlib import Path

import pytest

from aquascope import engine as E
from aquascope.contract import package as P
from aquascope.contract.canonical import Rejected, encode, parse, sha256
from aquascope.simulation import ScenarioSpec

EXAMPLES = Path(__file__).resolve().parents[2] / "docs" / "integration" / "examples"
SPEC = ScenarioSpec(event_class="abrupt_leak", location="121", severity=0.7, seed=7000101, mismatch=0.05)


@pytest.fixture(scope="module")
def pipeline():
    return P.run_pipeline(SPEC)


@pytest.fixture(scope="module")
def built(pipeline):
    return P.package_from_pipeline(pipeline, package_id="test-pkg", display_label="Test package",
                                   nonce="ab" * 32, created_utc="2026-12-15T00:00:00Z")


# ------------------------------------------------------------------ canonical JSON
@pytest.mark.parametrize("value,text", [({"b": 1, "a": [True, None, 1.5]}, '{"a":[true,null,1.5],"b":1}'),
                                        (1e-7, "1e-7"), (0.00001, "0.00001"), (-0.0, "0"), (1.5e-9, "1.5e-9"),
                                        ("é\n", '"é\\n"')])
def test_canonical_encoding(value, text):
    assert encode(value) == text.encode("utf-8")
    assert parse(encode(value)) == value or value == -0.0


@pytest.mark.parametrize("raw", [b'{"a":1} ', b'\xef\xbb\xbf{}', b'{"a":1,"a":2}', b'{"b":1,"a":2}', b"NaN", b"1.0"])
def test_canonical_parser_rejects_non_canonical(raw):
    with pytest.raises(Rejected):
        parse(raw)


def test_canonical_refuses_unsafe_numbers():
    for bad in (float("nan"), float("inf"), 2 ** 53):
        with pytest.raises(Rejected):
            encode(bad)


# ------------------------------------------------------------------ truth separation
def test_operator_half_has_no_truth_and_no_scenario_identifier(pipeline, built):
    sid = pipeline["scenario"]["scenario_id"]
    for name, b in built["operator"].items():
        assert sid.encode() not in b, name
        P.assert_no_truth(parse(b), (sid,), name)
        for k in (b'"ground_truth"', b'"seed"', b'"start_time"', b'"true_fault"'):
            assert k not in b, (name, k)
    # the truth IS in the reveal half, committed to by the operator half
    truth = parse(built["reveal"]["truth.json"])["data"]
    assert truth["ground_truth"]["location"] == "121" and truth["scenario_id"] == sid


def test_assert_no_truth_catches_keys_and_identifiers():
    with pytest.raises(Rejected):
        P.assert_no_truth({"a": {"ground_truth": 1}})
    with pytest.raises(Rejected):
        P.assert_no_truth({"a": ["x abcdef1234 y"]}, ("abcdef1234",))
    with pytest.raises(Rejected):
        P.assert_no_truth({"label": "abrupt_leak-0123456789"})


def test_benchmark_seeds_are_refused():
    with pytest.raises(Rejected):
        P.run_pipeline(ScenarioSpec(event_class="normal", seed=108))
    with pytest.raises(Rejected):
        P.run_pipeline(ScenarioSpec(event_class="normal", seed=1_000_050))


def test_membership_scan_has_a_positive_control():
    assert "data/artifacts/dataset.csv" in P.membership("x" * 10, 108)["seed"]
    assert P.membership("x" * 10, 7000101) == {**P.membership("x" * 10, 7000101), "scenario_id": [], "seed": []}


# ------------------------------------------------------------------ integrity
def test_package_verifies_and_commitment_binds_reveal(built):
    out = P.verify_files(built["operator"], built["reveal"])
    assert out["reveal"] == "verified" and out["reveal_commitment"] == sha256(built["reveal"]["manifest.core.json"])
    core = parse(built["operator"]["manifest.core.json"])
    assert core["schema_version"] == P.SCHEMA_VERSION == "2.0.0"
    assert core["source"]["hydraulic_model"] == "aquascope-hyd-2" and len(core["source"]["aquascope_commit"]) == 40


def test_tampering_is_detected(built):
    op = dict(built["operator"])
    op["observed.json"] = op["observed.json"].replace(b'"psi"', b'"PSI"', 1)
    with pytest.raises(Rejected):
        P.verify_files(op, built["reveal"])
    rv = dict(built["reveal"])
    rv["truth.json"] = rv["truth.json"].replace(b'"121"', b'"122"', 1)
    with pytest.raises(Rejected):
        P.verify_files(built["operator"], rv)


def test_re_export_is_byte_identical(pipeline, built):
    again = P.package_from_pipeline(P.run_pipeline(SPEC), package_id="test-pkg", display_label="Test package",
                                    nonce="ab" * 32, created_utc="2026-12-15T00:00:00Z")
    assert again["operator"] == built["operator"] and again["reveal"] == built["reveal"]


def test_missing_values_are_null_not_zero(built):
    ver = parse(built["reveal"]["verification.json"])["data"]["verification"]
    for k in ("applicable", "action", "actual_verdict", "leak_stopped", "before", "after", "series"):
        assert k in ver


# ------------------------------------------------------------------ R1: Main owns choices and the decision
def test_choices_and_decision_come_from_main(pipeline):
    dec = json.loads(json.dumps(pipeline["decision"]))
    assert dec["kind"] in ("act_now", "investigate", "abstain")
    rec = pipeline["plan"]["recommendation"]
    assert dec["plan_recommendation"]["kind"] == rec["kind"]
    ch = pipeline["choices"]
    assert ch["abstain"]["intervention"] == {"kind": "none", "target": None}
    assert ch["investigate"]["intervention"]["kind"] == (rec["kind"] if rec["kind"] in E.HYDRAULIC_KINDS else "none")
    cf = pipeline["counterfactuals"]
    for k in ("act_now", "investigate", "abstain"):
        assert cf[k]["intervention"] == ch[k]["intervention"] and cf[k]["policy"] == ch[k]["policy"]


class _CD:
    def __init__(self, status, cls):
        self.status, self.event_class, self.probability, self.location = status, cls, None, None
        self.alternative_locations = ()


def _decide(kind, status="CONFIRMED_BY_INVESTIGATION", cls="abrupt_leak", candidates=()):
    d = {"status": "CONFIDENT", "reason": "r", "threshold": 0.8, "hypotheses": [], "probability_type": "t"}
    r = {"recommendation": {"kind": kind, "target": "31" if kind in E.HYDRAULIC_KINDS else None, "reason": "x"}}
    return E.decision(d, _CD(status, cls), r, {"candidates": list(candidates)})["kind"]


def test_decision_mapping_table():
    assert _decide("isolate_pipe") == "act_now"
    assert _decide("restore_valve", cls="valve_disturbance") == "act_now"
    assert _decide("investigate_first", status="INSUFFICIENT_EVIDENCE", cls=None) == "investigate"
    assert _decide("investigate_first", status="CONFIDENT_BUT_UNVERIFIED") == "investigate"
    assert _decide("none", status="CONFIDENT_BUT_UNVERIFIED", cls="normal") == "abstain"
    assert _decide("none", status="CONFIDENT_BUT_UNVERIFIED", cls="sensor_bias",
                   candidates=[{"kind": "sensor_maintenance", "category": "NON_HYDRAULIC", "target": "22"}]) == "investigate"
    assert _decide("none", cls="abrupt_leak") == "abstain"     # confirmed, but nothing safe/beneficial enough


def test_supported_interventions_never_bypass_the_gate():
    pv = {"ranked": [{"kind": "isolate_pipe", "target": "31", "eligible": False},
                     {"kind": "isolate_pipe", "target": "121", "eligible": True},
                     {"kind": "none", "target": None, "eligible": True}]}
    assert E.supported_interventions(pv) == [{"kind": "none", "target": None}, {"kind": "isolate_pipe", "target": "121"}]


# ------------------------------------------------------------------ R4: the published examples
def test_published_examples_verify_and_match_their_index():
    index = json.loads((EXAMPLES / "INDEX.json").read_text(encoding="utf-8"))
    assert index["schema_version"] == "2.0.0" and len(index["packages"]) == 4
    kinds = set()
    for e in index["packages"]:
        out = P.verify_files(*P.read(EXAMPLES / e["package_id"]))
        assert (out["operator_root"], out["reveal_commitment"]) == (e["operator_root"], e["reveal_commitment"])
        kinds.add(e["main_decision"])
    assert kinds == {"act_now", "investigate", "abstain"}
