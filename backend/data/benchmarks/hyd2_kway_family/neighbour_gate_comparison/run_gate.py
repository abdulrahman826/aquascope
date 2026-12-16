"""Scratch: apply the upstream neighbour-separation gate in the benchmark path too. argv: out_dir family(on|off) splits..."""
import sys, pathlib, warnings; warnings.filterwarnings('ignore')
import aquascope.remediation.verification as V
import aquascope.remediation.confirmation as K
import aquascope.remediation.evaluate as EV
if len(sys.argv) > 2 and sys.argv[2] == 'off':
    V.family_states = lambda *a, **k: []
_orig = EV._measure
def _measure(sc, d, rec, route):
    cd, raw = _orig(sc, d, rec, route)
    if cd.status == "CONFIRMED_BY_INVESTIGATION":
        prob = K._neighbor_separation_check(sc, d, raw["meas_node"], cd.event_class, cd.location)
        if prob:
            cd = K.ConfirmedDiagnosis("INSUFFICIENT_EVIDENCE", None, None, None, "investigation",
                                      f"investigation did not confirm: {prob}", evidence=cd.evidence + (f"neighbour check: {prob}",))
    return cd, raw
EV._measure = _measure
if __name__ == '__main__':
  EV.OUT_DIR = pathlib.Path(sys.argv[1])
  for sp in sys.argv[3:]:
    r = EV.main(sp); print(sp, r['n_errors'], r['runtime_s'], flush=True)
