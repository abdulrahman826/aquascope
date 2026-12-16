# Neighbour-separation gate (f1695c9): benchmark comparison, 2026-12-16

The gate was pushed to `main` as `f1695c9` in parallel with the complete-family K-way check (`612929a`). It lived only in
`confirmation.confirm_measurement`, and the remediation benchmark calls `from_investigation` directly, so the committed
benchmark never exercised it. `run_gate.py` applies it in the benchmark path, exactly as `confirm_measurement` does.

| Files         | Code                                                               |
| ------------- | ------------------------------------------------------------------ |
| `gate_only_*` | neighbour-separation gate, complete-family K-way check disabled     |
| `both_*`      | both                                                               |

The complete-family K-way check alone is `../after_*`; neither is `../before_*`.

Decision (Mohammed Siddique Zain, 2026-12-16): keep the complete-family K-way check only. The gate was removed after the merge
because it also blocks decisive readings, including the guided-demo leak preset (pipe 121, K-way posterior 1.0; the
gate puts adjacent pipe 21 at 1.96σ < 2.0σ). See `docs/audit/PIPE_112_CONFIRMATION_FIX.md`.

## Reproduce (Git Bash)

Run from a worktree of merge commit `c8cf147` (it contains both), with the artefact directory prepared as in `../README.md`:

```
git worktree add ../aq-c8cf147 c8cf147 && cd ../aq-c8cf147/backend
export AQUASCOPE_ARTIFACT_DIR=$A PYTHONPATH=.
<main repo>/backend/.venv/Scripts/python data/benchmarks/hyd2_kway_family/neighbour_gate_comparison/run_gate.py $TEMP/gate off fresh_test fresh_test_2 val
<main repo>/backend/.venv/Scripts/python data/benchmarks/hyd2_kway_family/neighbour_gate_comparison/run_gate.py $TEMP/both on  fresh_test fresh_test_2 val
```

`run_gate.py` is not in `c8cf147`; copy it from here.
