# EFES subsystem maturity inventory

**Reviewed for HEA 1.33.1**

Presence in the repository does not imply production readiness or runtime integration.

## Integrated runtime path

| Component | Maturity | Current use |
|---|---|---|
| `hea.efes.engine` (`AffectEngine`, `AppraisalInput`, `AffectSnapshot`) | Integrated | HEARuntime owns one affect engine; callers submit explicit appraisal data through `update_affect()`. |
| Chat engine | Independent | No EFES state or behavior instructions are included in model requests. |
| Avatar expression mapper | Implemented | Maps explicit EFES snapshots to numerical blend shapes and pose. |
| Speech synthesis | Text only | EFES prosody is not integrated. |
| Encrypted EFES affect persistence | Implemented, opt-in | Stores numerical snapshots through the existing encrypted-memory adapter when configured. |

## Implemented but experimental / not automatically composed into default chat

| Component family | Maturity | Boundary |
|---|---|---|
| Appraisal schemas, profiles and profile matching | Experimental | Caller-driven structured evaluation; no automatic text-to-emotion inference. |
| Emotion episodes, episode manager and emotion graph | Experimental | Typed episode/graph APIs; not a continuously running process. |
| Core affect projection and mood dynamics | Experimental | Explicit inputs and updates; no background timer or autonomous decay loop. |
| Emotion components and representation | Experimental | Structured numerical/metadata representation; not a psychological measurement. |
| Modulators and extended appraisal | Experimental | Optional pipelines; not automatically applied to chat. |
| Motivation, arbitration and proposal inbox | Experimental | Produces bounded non-executable proposals/review metadata; does not dispatch actions. |
| Regulation and operational needs | Experimental | Produces proposals/signals; does not apply system changes or schedule tasks. |
| Sentiment disposition and trace | Experimental | Explicit evidence/policy evaluation over non-personal targets; not free-text sentiment inference. |
| LM/LRMM and workspace perception bridge | Experimental | Explicit caller-driven capture/observation; not background capture. |

## Planned or environment-dependent

| Area | Maturity | Limitation |
|---|---|---|
| Continuous autonomous affect cycle | Planned | No always-running EFES scheduler is claimed by this release. |
| Empirically calibrated human-affect model | Planned research | Current coefficients and mappings are engineering prototypes, not psychological instruments. |
| End-to-end avatar/voice expression driven by EFES | Experimental | Individual adapters exist; complete user-facing synchronization is not claimed. |
| Fine-C4 model training | Environment-dependent | Not run by default CI; requires the documented Colab/GPU environment. |

## Promotion criteria

Promote an experimental component only after it has:

1. A documented input/output contract and explicit ownership.
2. A real caller in a supported runtime or demonstration path.
3. Automated tests for normal, invalid, boundary and failure cases.
4. Explicit security/privacy boundaries and evidence provenance.
5. Documented limitations and reproducible verification.

No new EFES subsystem is introduced in 1.33.0. This release focuses on one bounded, observable chat path.
