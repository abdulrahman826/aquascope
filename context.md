# AquaScope + AquaScope 3D — Shared Project Context

> **Purpose:** This is the single shared context file for ChatGPT, Claude, Claude Code, and the two developers working on AquaScope and AquaScope 3D. Read this before proposing changes or editing either repository.
>
> **Last-known status:** This document includes project facts and audit findings recorded in December 2026. Treat repository state, branches, commits, dependencies, test counts, and implementation status as historical until verified directly in the current checkout.

## 1. Project overview

The project consists of two independent applications with a controlled integration boundary:

1. **AquaScope** — the engineering/diagnostic system. It owns hydraulic simulation, telemetry interpretation, AI/ML diagnosis, investigation, measurement, confirmation gates, intervention planning, verification, and engineering truth.
2. **AquaScope 3D** — a separate demonstration and operator-experience application. It owns the 3D digital twin presentation, visual interaction, investigation experience, scenario playback, counterfactual comparison, and evidence/trust presentation.

AquaScope 3D is not a replacement for AquaScope, and it must not become a fork of its backend. It is a separate application/repository that consumes data produced by AquaScope.

### Core ownership principle

- AquaScope is the source of truth for engineering logic and computed outcomes.
- AquaScope 3D is the source of truth for its own visualisation and interaction code.
- AquaScope 3D must not change AquaScope's source code, data, model artefacts, configuration, or runtime state.
- AquaScope improvements may become available to AquaScope 3D through a versioned scenario package or a documented read-only API.
- AquaScope 3D changes must never flow backwards into AquaScope.

## 2. People and responsibilities

- **Core AquaScope developer:** User's friend. Owns the existing AquaScope repository and all core engineering/backend/ML changes.
- **AquaScope 3D developer:** User. Owns the separate AquaScope 3D repository and visualisation/demo experience.
- Both developers may use Claude/Claude Code and ChatGPT, but AI assistants must respect repository ownership and the integration contract.

Do not assume either developer has permission to edit the other developer's repository. If cross-repository changes appear necessary, explain why and ask for explicit approval from the owner.

## 3. Agreed architecture: hybrid, package-first, live adapter later

The selected architecture is **hybrid**:

### Mode A — Recorded scenario package (build this first)

AquaScope exports a self-contained, versioned scenario package from a pinned source commit. AquaScope 3D imports and validates that package, then presents the scenario.

This is the first integration milestone because it:
- permits independent development;
- avoids requiring both applications to run together;
- makes demos repeatable;
- allows source commit, model artefacts, runtime, and package integrity to be recorded;
- reduces the risk of accidental writes to the core application.

### Mode B — Live backend adapter (later)

AquaScope 3D may later connect to a running AquaScope backend through documented, read-only API endpoints. The actual routes, payloads, units, and error behaviours must be inspected in the current core repository before implementation. Never invent endpoints or assume the package schema and API schema are identical.

Both adapters must normalize their inputs into the same AquaScope 3D domain model. The UI should not care whether the data came from a recorded package or a live read-only session.

**Important:** “Hybrid” does not mean that AquaScope 3D can write back to AquaScope. The initial and planned integration is one-way, read-only consumption.

## 4. Last-known AquaScope technical context

The following is historical audit context, not a claim about the current checkout. Verify before relying on it.

- Core repository name previously used: `AquaScope`.
- Last recorded branch/commit: `main` at `f8dee3e`, reported two commits ahead of `origin/main`.
- Backend: FastAPI.
- Frontend: Next.js 16 and React 19.
- Hydraulic network used in the audited setup: EPyT-Flow/EPANET Net1, with 9 junctions, 12 pipes, 1 pump, and 1 tank.
- Last recorded audit: 181 backend tests passed; regression snapshot passed; frontend build and lint passed; four scripted demo journeys passed.
- Browser Burst-pipe journey worked after one reload; a cold-load hydration issue had occurred once and must not be assumed fixed without rechecking.
- No frontend automated test suite was present in that audit.
- No 3D twin, sewer/CCTV vision pipeline, or persistent evidence-history system was present in that audit.
- Deployed classifier was a Random Forest on residual features. A “calibrated hybrid model” claim was identified as inaccurate and should not be repeated unless later verified.
- Investigation was described as top-two hypothesis separation, not a fully implemented expected-decision-value optimiser.
- Confirmation gates are important and must not be bypassed or weakened to make a demo look more decisive.
- No real-world field validation, SCADA integration, or demonstrated multi-network generalisation was established in that audit.
- Fresh-clone installation was not verified in that audit.
- A public submission statement reportedly used “Random Forest + calibrated hybrid model”; this needed correction to match the actual selected model.

### Historical metric caveats — do not present as broad real-world performance

Previously recorded figures were:
- RF macro-F1: 0.923 on a simulated Net1 test set of n=600 (60 per class); no confidence intervals recorded.
- Gated pipeline: 0% ineffective/harmful actions versus 33.75% for a naive baseline on n=240 simulated hydraulic-fault scenarios; intervention rate was only 35%.
- Event detection: 96.1%; false alarms/day 0.2; 21.7% of normal scenarios had at least one alarm.
- Median diagnosis latency 58.6 ms and p95 63.9 ms in a warm process.
- Leak localisation top-1 was 42.5% overall and 37.5% at 15% mismatch.

These numbers need current source verification, correct denominators, test protocol, and qualification before appearing in a pitch, UI, report, or submission. In particular, a previously mentioned 98.5% figure represented 132/134 conditional scenarios where truth was among the two hypotheses and a recommendation existed; it was not overall diagnostic accuracy.

## 5. Important scientific and product principles

### 5.1 Do not force an answer

AquaScope should be allowed to say:
- evidence is insufficient;
- multiple hypotheses remain plausible;
- a measurement is needed;
- the system is abstaining;
- the recommended next step is to gather more information rather than intervene.

Do not remove abstention or confirmation gates for visual drama.

### 5.2 Separate observation, model output, and truth

Every displayed fact must be classified correctly:
- **Observed/operator-visible:** measurements, telemetry, sensor readings, network topology available to the operator.
- **Model output:** predicted fault class, ranked hypotheses, confidence or score, investigation recommendation.
- **Simulator truth:** injected fault, true location/severity, hidden state, ground-truth outcome.
- **Evaluation:** comparison of model decisions against simulator truth.
- **Provenance:** source commit, model hash, package version, generation timestamp, runtime/dependency information.

Do not label simulated data as real sensor data. Do not label simulator truth as something the operator knew at decision time.

### 5.3 Truth must be physically separated from operator data

For recorded packages, do not simply place all hidden truth and counterfactual data in the same browser-delivered JSON and hide it with frontend state or CSS.

Prefer physically separate artefacts:
- an **operator package** containing only what the operator could know at the relevant stage;
- a **reveal/evaluation package** containing simulator truth and post-decision evaluation.

The reveal package should only be loaded after the operator decision is locked, or by a clearly separate facilitator/reveal action. If a particular visualisation intentionally shows hidden simulator state (for example, a “Butterfly”/inside-the-network view), label it conspicuously as a simulator-only view unavailable to the operator.

### 5.4 Decision value is not the same as information gain

A promising research direction is whether taking a measurement before acting improves expected decision value under explicit costs/losses, compared with acting immediately or abstaining. This is a candidate direction, not an established novelty claim. Do not claim it is novel without a literature review and a rigorous evaluation protocol.

### 5.5 Keep domains separate

Sewer-ML is gravity-sewer CCTV data, not drinking-water network imagery. If it is explored, keep sewer inspection and drinking-water hydraulic diagnosis as separate domains unless a justified, validated connection is established. Dataset access/terms must be reviewed before downloading or using restricted data.

## 6. AquaScope 3D product intent

AquaScope 3D should make the engineering process understandable and compelling, not merely put a 3D model behind a dashboard.

Intended experience:
- interactive 3D network/digital twin;
- meaningful visual representation of junctions, pipes, pumps, tanks, pressures, flows, and fault hypotheses;
- operator-visible evidence and telemetry;
- diagnosis and uncertainty presentation;
- investigation-first workflow;
- measurement and confirmation stages;
- clear decision lock before reveal;
- Parallel Realities comparing outcomes such as **act now**, **investigate first**, and **abstain**, only where those outcomes are actually computed by AquaScope's own validated functions;
- post-decision simulator truth and evaluation;
- provenance/integrity receipt that communicates exactly what hashes establish and what they do not.

The 3D view must not imply that a hidden state is directly observable by a real operator. Distinguish visual emphasis from physical/engineering certainty.

## 7. Integration contract principles

The exact schema must be designed from real AquaScope outputs, not invented from assumptions. The following are required principles:

- Explicit schema version and package format version.
- Explicit source AquaScope commit SHA and source tree identity where available.
- Explicit model/artifact hashes where meaningful.
- Separate `scenario_id`, `session_id`, and `package_id`; do not overload one identifier.
- Explicit units for every physical quantity (for example, pressure, flow, length, time).
- Missing/unknown values remain missing/unknown; never silently convert them to zero.
- Distinguish simulated, recorded, and live data.
- Preserve the source and stage of each recommendation/result.
- Preserve confidence/score semantics; do not rename arbitrary scores as calibrated probabilities.
- Unknown schema versions must fail safely with a useful message.
- Keep package schema versioning independent from API versioning.
- Avoid embedding secrets, credentials, personal data, or unnecessary raw environment details in packages.
- Include a manifest and integrity hashes, but do not imply that hashes prove correctness, authenticity, or authorship.

### Provenance and integrity

A Trust Receipt may verify that received bytes match a published manifest/root hash. It does not, by itself, prove:
- that the model is correct;
- that the simulation is physically valid;
- that the package was authored by a particular person;
- that the underlying source data is truthful;
- that no malicious party created both the data and its hash.

If hashes are anchored in a version-controlled `ROOTS.txt`, describe this as a reproducibility/integrity anchor, not cryptographic identity. Digital signatures may be considered later, with key management designed explicitly.

Canonical hashing must cover all integrity-relevant, non-volatile manifest metadata as well as section files. Volatile fields such as measured runtime latency should be clearly identified and excluded only by a documented rule. Do not leave editable metadata outside the integrity calculation without explanation.

## 8. Read-only and repository safety

AquaScope 3D's exporter/integration work must not modify the core AquaScope checkout.

Preferred approach for package generation:
1. Pin an exact AquaScope commit SHA.
2. Create a temporary isolated copy/archive of the committed backend source.
3. Run the exporter against that isolated copy, with all writable audit/simulation outputs redirected to a temporary directory.
4. Write only the resulting package into the AquaScope 3D repository/output location.
5. Compare hashes/status of relevant core repository files before and after.
6. Record the source commit, exporter version, environment, and limitations.

A Git status check alone is insufficient because ignored files and external writes can be missed. Hash relevant tracked and ignored source/data/config/model files as appropriate. Be precise: this is a verified isolation procedure with stated limitations, not a guarantee of OS-level read-only enforcement unless actual filesystem permissions/sandboxing enforce it.

Never:
- run destructive commands in the core repo;
- change core configuration to suit the 3D app;
- modify model artefacts or simulation data from the 3D app;
- commit or push to the other developer's repository;
- use live write endpoints;
- silently change a confirmation gate or safety condition.

## 9. Historical exporter prototype findings

A previous Claude scratchpad prototype (not committed to either repo) reportedly:
- copied the backend from a specified commit into a temporary folder;
- imported the copied FastAPI app and used TestClient in-process without starting a server;
- exercised 18 scenarios twice in separate processes;
- found engineering values identical between runs except `latency_ms` (955 ms versus 931 ms);
- found that `simulate_intervention` returns flows for all 12 pipes, the pump, and leak over hours 0–96, but this output was not exposed by an existing route and was not stored by the original scenario simulation.

The prototype proposed a package containing sections such as:
`manifest.json`, `network.json`, `observed.json`, `decisions.json`, `truth.json`, `counterfactuals.json`, `context.json`, `audit.json`, and `interrogation.json`.

This is a proposal/prototype, not an implemented or approved production contract. Re-audit the current repository and verify all route/function behaviour before using it.

Known prototype risks:
- direct calls to private/internal functions may be brittle;
- the main scenario simulator and remediation simulator reportedly use different time horizons (72h vs 96h);
- dependency/model version mismatch may change results;
- the audit payload hash reportedly covered a summary rather than the full response;
- package generation audit is not the same as a live operator session audit;
- hashes do not prove authenticity or correctness;
- no OS-level read-only guarantee was established.

## 10. Scenario ideas previously discussed

These are candidate demo scenarios, not a guarantee that they still reproduce. Re-run and inspect them before using them.

1. **Primary leak / investigation-first (RETIRED):** abrupt leak on pipe 121, seed 1000062, severity 0.110265, mismatch 0. RETIRED — overlaps with an existing benchmark case. Do not reuse for a new public demonstration or evaluation.
2. **Current default demo scenario (verified, seed 3090):** abrupt leak on pipe 31, seed 3090, severity 0.11, mismatch 0. Verified December 2026 from commit d330c93. Diagnosis: AMBIGUOUS (p=0.688 abrupt_leak). Naive top-1 candidate = pipe 122 (wrong). Investigation recommends J-32; measurement posterior → 100% for pipe 31; CONFIRMED_BY_INVESTIGATION; isolate_pipe on 31; verification PASSED. Seed 3090 > 2250 (benchmark-disjoint). Counterfactual shows: without investigation → INSUFFICIENT_EVIDENCE AND wrong target pipe — both divergences captured in operator/counterfactual.json (schema 1.1.0).
3. **Lying sensor:** sensor-bias case, seed 5002, sensor 22. Reportedly high model confidence but no hydraulic action.
4. **Confidently wrong / safe refusal:** abrupt leak, seed 7001, mismatch 15%, noise 0.1, pipe 22. Model reportedly favoured the wrong location, while the gate prevented action. Honest framing: “It did not find the leak; it refused to act.”
5. **Honest failure:** valve-disturbance case, seed 7004, pipe 11. Reportedly ambiguous/insufficient evidence and no action.
6. **Normal day:** seed 5000. Check the actual detector alarm behaviour; historical audit found some normal scenarios generated alarms.
7. **Pump degradation:** optional scenario; verify current reproducibility before including.

A previous Burst preset used seed 108 and reportedly identified pipe 121 but classified the fault as “incipient” rather than the injected “abrupt” fault. This was attributed to physical indistinguishability in that case; verify before reuse.

## 11. Development workflow

### Repository separation

- Core developer works only in the AquaScope repository.
- 3D developer works only in the AquaScope 3D repository.
- Each repository has its own branches, commits, issues, tests, dependencies, and release process.
- Integration happens through versioned packages and documented API contracts, not shared working-tree edits.

### Compatibility record

Maintain a compatibility document in AquaScope 3D, for example `docs/INTEGRATION_COMPATIBILITY.md`, recording:
- AquaScope source commit SHA;
- package schema version;
- API version if applicable;
- exporter version;
- model/artifact hashes;
- runtime/dependency versions;
- export and validation test results;
- known limitations and scenario selection rationale.

### Change management

When AquaScope's output contract changes:
1. Core developer documents the change and compatibility impact.
2. Core developer supplies a sample package and/or API payload from the changed commit.
3. 3D developer updates the adapter and schema tests in the 3D repo.
4. Both sides validate against the same pinned commit and fixture.
5. No breaking change is assumed to be compatible merely because JSON still parses.

When AquaScope 3D changes:
- no core repo change should be required unless a new data field or backend capability is genuinely needed;
- if a new core capability is needed, file a precise request with expected semantics, units, example output, and reason.

## 12. Recommended build sequence

1. Verify current repository state and ownership boundaries.
2. Inspect actual AquaScope data structures, routes, schemas, tests, simulation and remediation functions.
3. Agree the minimum versioned package contract from real data.
4. Export one real, reproducible scenario from a pinned commit into an operator package and separate reveal package.
5. Validate schema, determinism, hashes, source commit, and read-only isolation.
6. Load it into AquaScope 3D using a package adapter and a normalized domain model.
7. Build the 3D network view and evidence/investigation workflow.
8. Add decision lock and controlled truth reveal.
9. Add counterfactuals only when their semantics and outputs are verified from AquaScope's own functions.
10. Add live read-only adapter only after the package-first experience is stable.
11. Run end-to-end compatibility and demo rehearsal.

Do not start by building every screen or inventing a large schema. First prove one complete vertical slice with one real scenario.

## 13. Rules for AI assistants

Every assistant working on this project must:

1. Read this file before making recommendations or edits.
2. Identify which repository it is operating in and which developer owns it.
3. Audit the current checkout before assuming historical status is still true.
4. Separate verified facts, historical audit findings, hypotheses, and proposals.
5. Never fabricate routes, fields, units, metrics, model capabilities, tests, or scenario results.
6. Never claim tests passed unless actually run in the current checkout; report exact commands and outcomes.
7. Never silently alter scientific assumptions, model behaviour, safety gates, confirmation requirements, or evaluation protocols.
8. Prefer minimal, reversible changes and avoid speculative abstractions.
9. Preserve existing behaviour unless an approved change explicitly requires otherwise.
10. Do not modify the other repository or cross the ownership boundary without explicit approval.
11. Do not expose simulator truth before the operator decision is locked.
12. Do not present simulated outcomes as field-validated or real-world results.
13. Ask before installing dependencies, downloading datasets, changing licenses, using paid services, or performing destructive actions.
14. At the end of work, report changed files, commands/tests run, results, unresolved risks, and exact commit/branch state.

## 14. Required response format for implementation work

Before editing:
- Repository and current branch/commit:
- Owner and scope:
- Current working-tree status:
- What was inspected:
- Proposed minimal plan:
- Risks and assumptions:
- Any approval required:

After editing:
- Summary of changes:
- Files changed:
- Tests/commands run and exact outcomes:
- Compatibility impact:
- Core-repo write/isolation check, if relevant:
- Known limitations:
- Git status and commit SHA:
- Next smallest recommended step:

## 15. North-star acceptance test

The architecture is working when:

- AquaScope can evolve independently without needing AquaScope 3D to be rewritten.
- AquaScope 3D can evolve visually without changing AquaScope.
- A pinned AquaScope commit can export a valid, reproducible scenario package.
- AquaScope 3D can import that package through a validated adapter.
- The operator experience uses only information available at the relevant decision stage.
- Simulator truth is revealed separately and honestly.
- Every displayed result has clear provenance and units.
- The demo remains honest about uncertainty, abstention, limitations, and simulation.
