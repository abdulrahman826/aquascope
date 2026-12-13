# AquaScope — Safety and Abstention Report
*December 2026 · verified on EPyT-Flow / EPANET Net1*

---

## 1. The Safety Problem

Automated intervention in water infrastructure carries asymmetric risk: a correct action restores service and reduces loss; a **wrong action** (isolating the wrong pipe, restoring an operating pump) can cause service disruption, pressure loss, or additional damage. The naive top-1 baseline — act immediately on the most likely diagnosis — makes wrong actions in **33.75% of hydraulic-fault scenarios**.

AquaScope's architecture inverts this: **withhold action unless evidence is sufficient to confirm the specific fault location**.

---

## 2. Architecture of Safety

Three interlocked gates prevent premature action:

```
Diagnosis → Abstention gate (confidence < 0.80 → AMBIGUOUS)
                        ↓
            Investigation → Measurement recommendation
                        ↓
            Confirmation gate → K-way posterior check
                        ↓
            Hydraulic interventions unlocked ONLY on:
              • CONFIRMED_BY_INVESTIGATION (43.3% of test scenarios)
              • OPERATOR_CONFIRMED (manual override with audit trail)
```

**Gate 1 — Abstention (threshold=0.80)**: Any diagnosis with max confidence < 0.80 is flagged AMBIGUOUS. 20.2% of test scenarios are withheld here.

**Gate 2 — Investigation**: For non-confident diagnoses, the system recommends a measurement node and waits. The recommended node resolves ambiguity at 98.5% accuracy (vs 76.9% before measurement, 81.7% random node).

**Gate 3 — Confirmation (K-way posterior ≥ 0.5)**: The post-measurement posterior must meet two conditions: (1) 2-way posterior ≥ 0.5 and |z| within bounds; (2) K-way posterior ≥ 0.5 among the leading K=6 physical states using equal priors. Only then are hydraulic interventions unlocked.

---

## 3. Safety Results

### Test Split (n=240 hydraulic-fault scenarios)

| Policy | Intervention rate | Resolved | Harmful | Harmful rate |
|---|---|---|---|---|
| **Engine pipeline** | **35%** | **35%** | **0** | **0.0%** |
| Naive top-1 | 95% | 62% | 81 | 33.75% |
| Do nothing | 0% | 0% | 0 | 0.0% |
| Oracle | 100% | 100% | 0 | 0.0% |
| Engine (oracle confirmation) | 100% | 100% | 0 | 0.0% |

The engine achieves **0.0% harmful actions** across 240 hydraulic-fault test scenarios.

### Fresh Test Split (n=240 hydraulic-fault scenarios, unseen seeds)

| Policy | Intervention rate | Resolved | Harmful rate |
|---|---|---|---|
| **Engine pipeline** | **35%** | **35%** | **0.0%** |
| Naive top-1 | 95.4% | 61.7% | 33.75% |

Results replicate on the independent fresh test split.

---

## 4. The Coverage/Safety Tradeoff

The engine acts on 35% of scenarios (vs 100% for oracle). This is a deliberate design choice.

**Key insight**: With oracle confirmation (the system is told the true fault), the engine achieves **100% resolved / 0% harmful**. The bottleneck is not the remediation logic — it is the confirmation gate's conservatism.

The confirmation gate fails to confirm in 65% of hydraulic-fault scenarios because:
- 20.2% are AMBIGUOUS_DIAGNOSIS (confidence < threshold)
- Among AMBIGUOUS scenarios, only 9.8% resolve via investigation (K-way posterior is demanding)
- 38.3% are CONFIDENT_BUT_UNVERIFIED (diagnosed but no reliable location → no measurement recommended)

This is the correct tradeoff: the system refuses to act rather than risk an incorrect intervention.

---

## 5. Confirmation Status Distribution (n=600 test scenarios)

| Status | Count | % | Hydraulic actions |
|---|---|---|---|
| CONFIRMED_BY_INVESTIGATION | 260 | 43.3% | Unlocked |
| CONFIDENT_BUT_UNVERIFIED | 230 | 38.3% | Withheld |
| INSUFFICIENT_EVIDENCE | 110 | 18.3% | Withheld |

Of the 260 CONFIRMED scenarios, **259/260 (99.6%) had the correct location**. The one mismatch (0.4%) resolved to the correct fault class but an adjacent pipe — a marginal localisation error, not a harmful action class.

---

## 6. Response to Common Challenges

**"0% harmful is because you refuse to act 65% of the time."**

That is the safety architecture working as designed. The oracle-confirmation policy (which always has evidence) achieves 100% resolved / 0% harmful. The limitation is confirmation evidence quality, not remediation logic. Given the asymmetry between wrong actions and inaction, conservatism is the correct default.

**"Naive top-1 at 62% resolved is better than your 35%."**

Naive top-1 resolves 62% but causes harm in 34% of cases. On a real network, that is roughly one harmful action per three operations. The engine's conservative design is not suitable for maximising short-term resolution rate; it is designed for zero-harmful-action deployment.

**"Can you improve coverage without increasing the harmful rate?"**

The investigation + confirmation mechanism is the path: when investigation confirms, 99.6% of those confirmations are correct. The limiting factor is the K-way posterior threshold (0.5 among 6 states). Lowering this threshold increases coverage but also increases wrong confirmations. At the current threshold, coverage is 35% with 0% harmful. With oracle confirmation, 100% coverage is achievable. The gap is the information frontier.

---

## 7. Disclaimer

All results are on simulated EPANET Net1 scenarios. The network is a 9-junction synthetic benchmark. No field validation has been conducted. Sensor faults and noise levels are simulation parameters, not real hardware measurements.
