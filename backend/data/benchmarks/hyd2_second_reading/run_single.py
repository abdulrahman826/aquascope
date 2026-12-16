"""'Before': the committed code with the second separating reading switched off (single-reading K-way check)."""
import sys, pathlib, warnings; warnings.filterwarnings('ignore')
import aquascope.remediation.verification as V
_kw = V.kway_posterior
def kway_single(*a, **k):
    k["followup"] = False
    return _kw(*a, **k)
V.kway_posterior = kway_single
import aquascope.remediation.evaluate as EV
EV.kway_posterior = kway_single
if __name__ == '__main__':
    EV.OUT_DIR = pathlib.Path(sys.argv[1])
    for sp in sys.argv[2:]:
        r = EV.main(sp); print(sp, r['n_errors'], r['runtime_s'], flush=True)
