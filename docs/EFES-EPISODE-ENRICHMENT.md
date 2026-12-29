# EFES I11 — Emotion Episode Component Enrichment

**Release:** HEA 1.31.0
**Algorithm:** `efes-episode-manager-v2` / `efes-emotion-components-v1`
**Status:** Implemented; optional, caller-driven enrichment
**Baseline:** P0–P19 and HEA 1.30.0

## 1. Purpose

I11 closes the gap between an approved `ProfileDefinition.component_template` and the immutable `EmotionEpisode` created for a matching `ProfileMatch`. It also lets a caller attach already-validated core-affect, background-mood and motivational snapshots to the exact episode that they describe.

I11 is an enrichment/orchestration increment. It does not add a new emotion classifier, a new appraisal theory, a biological model, a human-state detector or an autonomous processing loop.

## 2. Component families

A successful MATCH episode can contain the following component families:

| Source | Episode component | Stored content |
|---|---|---|
| Existing appraisal result | `APPRAISAL` | Existing named appraisal dimensions and their evidence |
| Existing profile match | `CONTEXT/profile_match` | Profile ID/version, match status, coverage and algorithm lineage |
| Exact ProfileDefinition | `CONTEXT/profile_template` | Profile identity, version, name, schema, declarative template and foundation references |
| CoreAffectState | `CORE_AFFECT/core_affect_valence` | One valence axis snapshot |
| CoreAffectState | `CORE_AFFECT/core_affect_arousal` | One arousal axis snapshot |
| MoodState | `CONTEXT/mood_background_context` | Configured background dimensional state and revision |
| MotivationalTendency | `MOTIVATIONAL_TENDENCY/tendency_<kind>` | Bounded internal priority proposal and its exact lineage |

The two CoreAffect axes are separate components so that one may remain UNKNOWN while the other is known. UNKNOWN is never converted to zero or a neutral value.

The mood component is explicitly labelled as a background dimensional engineering state, not as a subjective feeling. A motivational component is an internal proposal only; it contains no executable operation, handler, tool or capability.

## 3. API

The original call remains valid and keeps the original behavior:

~~~python
update = manager.process(appraisal_result, profile_matches)
~~~

The richer path is keyword-only and explicit:

~~~python
update = manager.process(
    appraisal_result,
    profile_matches,
    profile_catalog=profile_catalog,
    event_type="task.progress",
    core_affect=core_affect_state,
    mood_state=mood_state,
    motivational_tendencies=motivation_result.proposals,
)
~~~

Only provide the keyword sources that the caller has validated and intends to attach. `profile_catalog` must contain the exact `ProfileDefinition` version for every match in the batch; when supplied, `event_type` is mandatory. Disabled profiles, unsupported event types, missing profile versions and profile definitions created after the match are rejected.

Core affect must refer to the same event as the appraisal result and cannot postdate the match. A mood snapshot cannot postdate the match. The manager validates those conditions before committing any changes.

## 4. Binding motivation to an episode

Motivation proposals must target the deterministic episode ID. The manager exposes that identity for a MATCH before commit:

~~~python
episode_id = EpisodeManager.episode_id_for_match(profile_match)
~~~

A caller can construct a temporary episode snapshot for the existing MotivationEngine, evaluate its declared rules, then submit the resulting proposals with the same match:

~~~python
candidate = create_emotion_episode(
    appraisal_result,
    episode_id=EpisodeManager.episode_id_for_match(profile_match),
    created_at=profile_match.evaluated_at,
)
motivation_result = motivation_engine.evaluate(
    appraisal_result.profile,
    candidate,
    evaluated_at=profile_match.evaluated_at,
)
~~~

The proposal set is then supplied as `motivational_tendencies=motivation_result.proposals` to the manager call. The I11 contract checks the exact episode ID, event ID, appraisal-profile ID, evidence provenance and validity window. A maximum of 16 tendencies may be attached to one episode.

The temporary candidate is only an input to the rule evaluator; the manager creates and retains the authoritative immutable episode snapshot. Proposals are not commands and are not applied by I11.

## 5. Declarative template semantics

A profile template is copied as bounded JSON under a typed CONTEXT component. It is not parsed as Python, a prompt, an expression language, executable configuration or a handler specification. I11 never imports code, evaluates expressions, performs string interpolation, launches processes or grants capabilities from template data.

Template identity and the full supplied profile definition contribute to a canonical SHA-256 context fingerprint. Core-affect, mood and tendency snapshots also contribute when attached to a MATCH episode. The fingerprint is stored only inside the manager's in-memory idempotency comparison; raw context is not written to a new persistence store.

## 6. Atomicity and idempotency

The existing staged-copy/lock transaction remains the commit boundary. All new inputs are type-checked and cross-referenced before staged state is committed. Component count and serialized component-value limits remain enforced by P2.

An identical match and identical materialization context are idempotent. Replaying the same event/profile/version/appraisal identity with a different template, core-affect snapshot, mood revision or tendency set raises `EpisodeManagerIdempotencyConflictError`. A metadata-only change to the ProfileMatch itself retains the previous idempotency semantics when the context is unchanged.

The existing manager limits continue to apply: 128 retained episodes, 64 active episodes, 1,024 processed-match records, and 256 matches per batch. Enrichment does not evict history or relax P2 component bounds.

## 7. Evidence and privacy boundaries

- Components retain typed evidence status and source references.
- UNKNOWN components carry no invented value, confidence or provenance.
- INFERRED remains INFERRED; materialization does not upgrade evidence.
- Profile templates contain configuration, not raw conversation text or visual data.
- I11 accepts no screenshot, image, audio, transcript, webcam stream or user profile.
- No person's private emotional state is inferred or diagnosed.
- No LM capture, cursor polling, automatic emotional update, memory persistence or Host-side action is activated by this increment.

LM/Vision integration remains a separate future step. Its first role must be to produce caller-authorized perceptual observations and structured event hypotheses, not to assign emotions from facial appearance.

## 8. Verification scope and limitations

The I11 tests use deterministic synthetic events and constructed state snapshots. They verify contract enforcement, serialization, evidence preservation, temporal bounds, identity binding, idempotency and compatibility with the existing API.

Passing these tests demonstrates software behavior only. It does not establish psychological validity, human emotion recognition accuracy, consciousness or subjective feeling. Numerical values and rule thresholds remain engineering parameters unless separately calibrated against appropriate research data.
