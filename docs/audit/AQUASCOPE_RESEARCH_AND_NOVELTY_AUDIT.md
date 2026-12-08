# AquaScope: Research and Novelty Audit

Checked 2026-12-03. Citations were verified by reading the record or abstract page unless marked. Nothing here claims AquaScope invented value of information, sensor placement, residual-based leak detection, sewer defect classification, uncertainty estimation or evidence fusion. **It invented none of these.**

## 1. What is already established

| Topic | Established prior work | What it means for AquaScope |
|---|---|---|
| Residual / sensitivity-based leak localisation | Pérez et al. 2011, *Control Eng. Practice* 19(10), [doi:10.1016/j.conengprac.2011.06.004](https://www.iri.upc.edu/publications/show/1127); Casillas et al. 2014, *J. Hydroinformatics* 16(3), [record](https://www.iri.upc.edu/publications/show/1616) | AquaScope's physics signature fitting (`physics.py`) is a standard approach |
| Probabilistic leak hypothesis ranking | Soldevila et al. 2017, *J. Process Control* 55, [pdf](https://digital.csic.es/bitstream/10261/168093/1/leakbaye.pdf) (Bayesian classifiers on residuals) | Calibrated hypothesis probabilities are not new |
| Benchmarks | LeakDB (Vrachimis et al. 2018): 1000 **Net1** + 1000 Hanoi leak scenarios, [Zenodo](https://zenodo.org/records/1313116), [code](https://github.com/KIOS-Research/LeakDB). BattLeDIM (Vrachimis et al. 2022, *JWRPM*), L-Town, [paper](https://research.tudelft.nl/files/143790946/_ASCE_WR.1943_5452.0001601.pdf), [data](https://zenodo.org/record/4017658) | **A public Net1 leak benchmark exists, and AquaScope does not use it.** Judges in this field will ask |
| Sensor placement for isolability | Casillas et al. 2013, *Sensors* 13, [PMC](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3871061/); Santos-Ruiz et al. 2022 (information theory), *Sensors* 22, [PMC](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8779686/); Blesa/Sarrate robust placement ([UPC](https://upcommons.upc.edu/entities/publication/ba39d089-e6d6-4c9c-8925-9c94653e8384/full), full text not read) | Information-theoretic placement exists, but as **offline network design**, not online next-measurement choice |
| Active fault isolation | van Lagen, Abraham, Mohajerin Esfahani 2023, *IEEE TCST* 31(2), [pdf](https://mohajerinesfahani.github.io/Publications/journal/2022/AFD.pdf): Bayesian active isolation via PRV inputs | Active diagnosis in WDNs exists. It acts through **control inputs**, not where to measure |
| Mobile sensor relocation | Cholewa et al. 2024, "'Just One More Sensor is Enough'…", [arXiv:2406.19900](https://arxiv.org/abs/2406.19900) (preprint): iterative relocation of one mobile sensor, EPANET sensitivity, L-Town | **Closest to AquaScope's portable gauge.** Its abstract states no information criterion, uncertainty or abstention |
| Bayesian experimental design | Rainforth et al. 2024, *Statistical Science* 39(1), [arXiv:2302.14545](https://arxiv.org/abs/2302.14545) | EIG-based next-measurement selection is textbook |
| **Abstention and evidence-gated excavation** | **Mu et al. 2026, "Verifiable abstention makes AI leak diagnosis accountable in urban water distribution networks", [arXiv:2608.18836](https://arxiv.org/abs/2608.18836) (preprint, v2 1 Sep 2026)**. It tests leak, demand, sensor and valve hypotheses in a hydraulic twin with deterministic acceptance checks; an LLM auditor can only add rejections; it acted on 223 of 550 mixed events (214 correct); it includes a real-utility repair replay | **This already covers AquaScope's "abstain + gate actions on evidence" story, at larger scale and with real-data replay.** It must be cited. AquaScope cannot claim this combination as new |
| Sewer CCTV classification | Meijer et al. 2019, *Automation in Construction* 104, [record](https://repository.tudelft.nl/record/uuid:084b065d-495b-441a-a806-abfc2ea8f27c) ("leave-two-inspections-out" CV to avoid leakage); Haurum & Moeslund 2021 Sewer-ML, [CVPR](https://openaccess.thecvf.com/content/CVPR2021/papers/Haurum_Sewer-ML_A_Multi-Label_Sewer_Defect_Classification_Dataset_and_Benchmark_CVPR_2021_paper.pdf) | A sewer classifier is a well-trodden task; at best AquaScope reproduces a baseline |
| Calibration, selective prediction, conformal, OOD | Guo et al. 2017 [ICML](https://proceedings.mlr.press/v70/guo17a.html); Geifman & El-Yaniv 2017 [arXiv](https://arxiv.org/abs/1705.08500); Angelopoulos & Bates [arXiv:2107.07511](https://arxiv.org/abs/2107.07511); Hendrycks & Gimpel 2017 [arXiv](https://arxiv.org/abs/1610.02136); Liu et al. 2020 energy OOD [arXiv](https://arxiv.org/abs/2010.03759) | Standard tools to apply, not contributions |
| Uncertain-likelihood fusion | Berger 1994 robust Bayes ([overview](https://www2.stat.duke.edu/~berger/papers/overview.html)); Walley 1991 imprecise probabilities ([SEP](https://plato.stanford.edu/entries/imprecise-probabilities)); Zadeh 1986 critique of Dempster's rule ([AI Mag.](https://ojs.aaai.org/index.php/aimagazine/article/view/542)); Jøsang 2016 subjective logic | The earlier "robust decision across LR profiles" idea is a known robust-Bayes technique. And under the locked two-domain rule there is no cross-domain fusion to do anyway |
| Operator-facing explanation | Artelt et al. 2025, interpretable event diagnosis, [arXiv:2505.07299](https://arxiv.org/abs/2505.07299) (preprint); van der Bles et al. 2019 uncertainty communication, [PMC](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6549952/) | Explanation against the closest alternative also exists |
| Tooling | EPyT-Flow, Artelt et al. 2024, *JOSS* 9(103), [doi:10.21105/joss.07104](https://joss.theoj.org/papers/10.21105/joss.07104), MIT | Cite it |

## 2. Testing the candidate contribution

> *"An uncertainty-aware, cost-sensitive infrastructure investigation workflow that explains competing hypotheses, recommends the next useful measurement or inspection, and abstains when the available evidence cannot support a stable decision."*

| Part | Status in prior work | Status in AquaScope code |
|---|---|---|
| Explains competing hypotheses | Done (Artelt 2025; Mu 2026) | Implemented (`diagnosis.evidence`) |
| Abstains | Done (Mu 2026; general selective prediction) | Implemented (`diagnosis.decide`, confirmation gates) |
| Recommends the next measurement | Partly done (Cholewa 2024: relocation without a stated criterion; van Lagen 2023: control inputs) | **Partial**: top-2 separation criterion, explicitly *not* EIG (`investigation.py` docstring) |
| **Cost-sensitive** | Not found in the closest works | **Absent**: no cost model anywhere |
| Stops when no measurement can change the decision | Not found | **Absent** |

**Verdict:** as worded, the candidate is mostly an **integration of known methods**, and the "abstain + gate" half is already published (Mu et al. 2026). It is also partly unimplemented: "cost-sensitive" and "inspection" are not in the code.

## 3. Narrowest defensible contribution

> **Measurement-before-action for drinking-water fault investigation:** choosing *which single portable measurement to take next* by expected decision value over all leading hypotheses (not only the top two), under declared measurement costs, with an explicit stop-and-abstain rule; evaluated by the trade-off between **correct-action rate, wrong-action rate and measurement cost**, against baselines that include no measurement (the gate-only approach of Mu et al. 2026), the current top-2 separation, and random or sensitivity-heuristic relocation (in the style of Cholewa et al. 2024).

- **Genuinely different:** online, per-incident choice of a *portable* measurement by decision value, with cost and stopping, feeding a confirmation gate. We found no paper combining all of these; that is a literature-search result, not proof of novelty.
- **Merely integration:** physics residuals, the RF classifier, temperature scaling, the confirmation gate and the remediation simulation.
- **Measurable on existing infrastructure:** yes, with the simulator, the 600-scenario test split, and `remediation/evaluate.py` metrics (intervention, resolved, harmful rates).
- **What a judge will challenge:**
  - "Net1 has 9 junctions. Does it scale?"
  - "Why not LeakDB or BattLeDIM?"
  - "How is this different from Mu et al.?"
  - "Your 98.5% only counts 134 of 600 scenarios."
  - "Localisation top-1 is 42.5%."
- **Evidence that would convince:**
  1. A cost-vs-correct-action curve where EIG-with-stopping dominates top-2 separation and random choice at equal harm.
  2. The same pipeline run on LeakDB Net1 scenarios (an external benchmark, if its licence permits).
  3. Results on at least one larger network (stretch).
  4. Bootstrap confidence intervals.

**Sewer domain contribution:** none claimed. A grouped-split, calibrated, abstaining sewer classifier is good engineering hygiene that reproduces known practice (Meijer 2019; Sewer-ML). Present it as "applied correctly", not as research.

## 4. Feasible during the hackathon
- **Feasible:** an EIG-with-cost recommender as a new function; an evaluation against v1 on the existing splits; bootstrap CIs; citing Mu, Cholewa and LeakDB honestly.
- **Possibly feasible:** a LeakDB Net1 evaluation. It depends on the LeakDB licence and on how its scenario format maps to AquaScope's sensors; both are **unverified**.
- **Not feasible:** a second network with retrained models and validated thresholds (`config.py` hard-codes Net1 sensors and pipes); field validation.

## 5. Unverified items
- LeakDB dataset licence and scenario format.
- The full author list of the 2020 hybrid-entropy placement paper (not cited for that reason).
- Mu et al. 2026 beyond its abstract (whether it selects measurements in the body is unknown; read the full text before claiming the difference).
- The exact wording in Zadeh's original article.
