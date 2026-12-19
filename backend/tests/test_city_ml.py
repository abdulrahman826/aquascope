"""R2 methodology guards: scenario-level splits, location-disjoint held-out sets, no future information, localisation metric definition."""
import numpy as np
import pandas as pd
import pytest

from aquascope.city import config as K, dataset as D, features as FE, network as N
from aquascope.city.evaluate import localisation, random_within


@pytest.fixture(scope="module")
def df():
    return pd.read_csv(K.CITY_ARTIFACTS / "dataset.csv")


def test_splits_are_scenario_level_with_no_shared_seeds_or_ids(df):
    assert df.scenario_id.is_unique
    s = {k: set(df[df.split == k].seed) for k in ("train", "val", "test")}
    assert not (s["train"] & s["val"]) and not (s["train"] & s["test"]) and not (s["val"] & s["test"])


def test_held_out_locations_are_disjoint_from_training_locations(df):
    for fam, classes in (("leak", K.LEAK_CLASSES), ("sensor", K.SENSOR_CLASSES), ("demand_local", ("demand_local",))):
        d = df[df.label.isin(list(classes))]
        loc = {k: set(d[d.split == k].location) for k in ("train", "val", "test")}
        assert not (loc["train"] & loc["test"]) and not (loc["train"] & loc["val"]) and not (loc["val"] & loc["test"]), fam


def test_heldout_set_meets_size_and_family_coverage(df):
    t = df[df.split == "test"]
    assert len(t) >= 50
    assert set(t.family) == set(K.FAMILIES)
    assert t[t.family == "leak"].location.nunique() >= 20          # many independent pipes, not one pipe repeated


def test_diagnosis_end_is_inside_the_documented_window(df):
    assert df.end.between(FE.END_MIN, K.N_SAMPLES).all()


def test_features_never_read_samples_at_or_after_the_diagnosis_end():
    """Perturbing everything at/after `end` must not change a single feature (no future leakage into a live diagnosis)."""
    P, Fl = D.load_telemetry()
    i, end = 7, 240
    a = D.features_row(P[i].copy(), Fl[i].copy(), end)
    P2, F2 = P[i].copy(), Fl[i].copy()
    P2[:, end:] += 123.0; F2[:, end:] = np.nan
    b = D.features_row(P2, F2, end)
    assert a.keys() == b.keys()
    for k in a:
        assert (np.isnan(a[k]) and np.isnan(b[k])) or a[k] == pytest.approx(b[k]), k


def test_missing_samples_stay_missing_and_become_a_feature():
    P, Fl = D.load_telemetry()
    p, f = P[3].copy(), Fl[3].copy()
    p[0, 150:] = np.nan
    r = D.features_row(p, f, 240)
    assert r["miss_PS01"] > 0.3 and np.isfinite(r["miss_PS02"])


def test_hop_distance_is_a_graph_metric_over_documented_pipe_endpoints():
    pipes = N.leak_pipes()
    assert N.hop_distance_pipes(pipes[0], pipes[0]) == 0
    ends = N.link_ends()
    # two pipes sharing a junction are 0 hops apart; the distance is symmetric
    a = pipes[0]
    nb = next(p for p in pipes[1:] if set(ends[p]) & set(ends[a]))
    assert N.hop_distance_pipes(a, nb) == 0 == N.hop_distance_pipes(nb, a)
    assert all(N.hop_distance_pipes(a, b) == N.hop_distance_pipes(b, a) for b in pipes[:15])


def test_localisation_denominator_is_leak_scenarios_and_reports_numerator():
    pipes = N.leak_pipes()
    truth = pipes[:4]
    far = max(pipes, key=lambda p: N.hop_distance_pipes(pipes[0], p))
    perfect = [[t] + [p for p in pipes if p != t] for t in truth]
    wrong = [[far] + [p for p in pipes if p != far] for _ in truth]
    r = localisation({"perfect": perfect, "wrong": wrong}, truth)
    assert r["denominator"] == 4
    m = r["methods"]["perfect"]
    assert m["top1"] == {"numerator": 4, "denominator": 4, "rate": 1.0} and m["within_2_hops"]["numerator"] == 4
    assert r["methods"]["wrong"]["top1"]["numerator"] <= 1
    assert 0 < random_within(2) < 1


def test_pipe_ambiguity_regression_adjacent_pipes_are_not_called_certain():
    """City analogue of the Net1 pipe 112/21 defect: when two pipes within two hops are nearly equally likely, the diagnosis
    must flag the location as ambiguous instead of presenting the top pipe as the answer."""
    from aquascope.city.diagnosis import location_candidates, location_is_ambiguous
    pipes = N.leak_pipes()
    a = pipes[10]
    nb = next(p for p in pipes if p != a and N.hop_distance_pipes(a, p) <= 1)
    far = [p for p in pipes if N.hop_distance_pipes(a, p) > 4]

    def phys(top: dict):
        ll = {p: -50.0 for p in pipes} | top
        return {"location_fits": {"leak": sorted(({"location": p, "loglik": v} for p, v in ll.items()), key=lambda f: -f["loglik"])}}

    near = location_candidates(phys({a: 0.0, nb: -0.05}), None, "abrupt_leak")
    assert nb in near["neighbouring_candidates_within_2_hops"] and location_is_ambiguous(near)
    sure = location_candidates(phys({a: 0.0, far[0]: -4.0}), None, "abrupt_leak")
    assert sure["top_probability"] > 0.9 and not location_is_ambiguous(sure)
