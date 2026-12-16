import sys, pathlib, json, warnings; warnings.filterwarnings('ignore')
import aquascope.remediation.verification as V
V.family_states = lambda *a, **k: []          # pre-fix behaviour, for comparison only
import aquascope.remediation.evaluate as EV
if __name__ == '__main__':
    EV.OUT_DIR = pathlib.Path(sys.argv[1]); r = EV.main(sys.argv[2]); print(r['runtime_s'])
