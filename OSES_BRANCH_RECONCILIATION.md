# OSES branch reconciliation and main-promotion audit

Audit date: 2026-12-30
Repository: jasonharoldchavez/oses_test

## Promotion baseline

The reconciliation branch starts from the CI-validated release-candidate commit
`919c008987f2352e6ae98f4bc46712103cecd797` on
`integration/oses-release-candidate-20261227`.

The release candidate passed its configured GitHub Actions matrix on Python
3.10, 3.11, 3.12, and 3.13 (run 52205959796). This is evidence for the tests
and smoke checks in that workflow, not a claim that every branch module or
runtime scenario has been validated.

## Branch inventory

The repository had 16 branch names and 11 distinct commit heads at audit time.

| Branch | Relationship to release candidate | Decision |
|---|---|---|
| `main` | 10 commits behind; common ancestor is current main | Promotion target; unchanged by this branch |
| `integration/oses-release-candidate-20261227` | Candidate head | Baseline for reconciliation |
| `archive/oses-integration-known-good-20261226` | Ancestor, 2 commits behind candidate | Preserve as archive; no unique forward changes |
| `sandbox/oses-integration-20261224` | Ancestor, 1 commit behind candidate | Preserve as sandbox history |
| `backup-main-snapshot` | Ancestor, 26 commits behind candidate | Preserve as backup |
| `backup-main-20261224` | Same head as main | Duplicate snapshot |
| `develop` | Diverged; 14 commits not in candidate | Prototype/benchmark additions reviewed; not wholesale merged |
| `backup-develop-snapshot` | Same head as develop | Duplicate snapshot |
| `feature/hil-simulation` | Same head as HIL branch; 15 commits not in candidate | HIL additions deferred pending fixes and tests |
| `backup-hil-snapshot` | Same head as HIL branch | Duplicate snapshot |
| `backup-icsf-snapshot` | Diverged; 18 commits not in candidate | ICSF detector prototypes deferred |
| `icsf-v2-sandbox` | Diverged; 20 commits not in candidate | ICSF v2 and NAB/gateway tooling deferred |
| `backup-icsf-v2-20261224` | Same head as ICSF v2 sandbox | Duplicate snapshot |
| `fix/guardian-bounded-history` | Same head as backup guardian; 3 commits unique relative to candidate | Bounded-history behavior already present in candidate; PR #7 is superseded in code scope |
| `backup-guardian-bounded-history-20261224` | Same head as fix/guardian branch | Duplicate snapshot |
| `fix/detector-subpackage-api-exports-20261226` | One commit ahead of merge base, 4 commits behind candidate | Its public export fix is already represented in candidate; no separate cherry-pick needed |

The branch list contains duplicate names/heads intentionally retained as
snapshots. No branch was deleted, force-updated, or merged by this audit.

## Changes made on this reconciliation branch

1. Fixed `scenarios.generators` to import
   `AbstractMeasurementLayer` through the installed package path rather than
   the non-package module name `framework_core`.
2. Added tests for root-level scenario import, measurement-layer contract,
   deterministic gradual drift boundary, and step-drift boundary.
3. Added `scenarios` to setuptools package configuration so the scenario
   module is included in built distributions.
4. Extended CI smoke checks to import the scenario module.
5. Added a packaging job that builds wheel and sdist, inspects package
   contents and metadata, and installs the wheel into an isolated target for
   import checks.

These changes are committed on the reconciliation branch only. CI must run on
the pull request before any main promotion.

## Deferred branch content and reasons

### HIL simulation

The HIL branch adds a cyber-physical controller, physical simulator, and
continuous UDP broadcast runner. It is not ready for the core release:
- `benchmarks/run_hil_test.py` imports `math` only inside the main guard,
  while `run_loop()` uses it; direct function invocation can fail.
- The runner opens a broadcast socket and loops indefinitely; it needs an
  explicit opt-in network mode, bounded run mode, socket cleanup, and tests.
- The physical model uses simplified assumptions and is not validated against
  hardware measurements.
- No HIL-specific regression tests or CI job were found on that branch.

Keep it as a separately scoped simulation feature until those issues are
resolved and the model is clearly labelled as synthetic.

### ICSF detector additions

The ICSF branches add correlation-subspace, geometric-acoustic,
ICSF-constraint, Lumina-resonance, and spectral-monitor detector prototypes,
plus audit scripts. They are not promoted as core public detectors yet:
- No dedicated test modules were present for these added detectors.
- The two ICSF constraint files were identical in the inspected ICSF v2 head.
- Some methods have insufficient input-shape, finite-value, and calibration
  validation for a stable public contract.
- History and fault dictionaries can grow without explicit limits in some
  modules.
- The detector exports are not accompanied by test evidence for their
  lifecycle, malformed input, reset, numerical edge cases, or package API.
- The ICSF v2 branch changes the combined license text; that legal change is
  intentionally excluded from this technical reconciliation.

These modules should be brought in through a dedicated experimental-detectors
PR with explicit contracts, tests, and reviewed benchmarks.

### Develop benchmark and ensemble additions

The develop branch contains many standalone benchmark, ensemble, routing,
and statistical prototypes. The checked-in validation checklist labels some
results "Verified", but the report and scripts alone do not establish a
reproducible, independently reviewed validation record. In particular:
- The benchmark report references an earlier commit and environment; reruns
  must be tied to the current source revision and configuration.
- The ablation script compares two different burn-in settings rather than
  isolating only the cost/benefit of an adaptation component.
- Statistical comparison code needs review for empty detection groups,
  first-alarm semantics, test direction, multiple comparisons, and reproducible
  raw trial retention.
- The live network telemetry helper shells out to ping and maps failures to a
  fixed high latency value; that policy must be explicit and tested.

These additions remain available in their existing branches and should be
selected individually after reproducibility and safety review.

## Outstanding release gates

- Issue #9 (P0): rights-holder licensing decision, contributor/source
  provenance, dependency and dataset terms, notices, and consistent
  distribution metadata remain unresolved. No license was changed here.
- Issue #1: benchmark-validation closeout remains open. Independent no-change
  trials and Wilson intervals exist in the candidate runner, but raw trial-level
  outputs and exact run metadata need to be archived; repeated-alarm/reset/
  lockout behavior needs explicit evaluation and tests.
- Build verification: the new PR CI packaging job must pass on its head.
- Release: no release is created by this audit.

## Promotion rule

Merge the reconciliation PR only after the full test matrix and package build
job pass on the exact PR head, and after reviewing any newly surfaced CI
failures. Do not treat technical CI success as commercial license clearance.
