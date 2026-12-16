import sys, pathlib, json, warnings; warnings.filterwarnings('ignore')
import aquascope.remediation.evaluate as EV, aquascope.remediation.select_policy as SP
if __name__ == '__main__':
    o = pathlib.Path(sys.argv[1]); EV.OUT_DIR = o
    for split in sys.argv[2:]:
        r = EV.main(split)
        print(split, json.dumps({k: r[k] for k in ("n_scenarios", "n_errors", "runtime_s")}), flush=True)
        if split == 'val':
            SP.OUT = o / 'confirmation_policy.json'
            print('SELECTED', SP.select(o / 'val_scenarios.csv')['selected'], flush=True)
