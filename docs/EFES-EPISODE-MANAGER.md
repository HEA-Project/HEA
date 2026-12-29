# EFES I3 — EpisodeManager

**Release:** HEA 1.22.0
**Increment:** I3 — bounded episode lifecycle and idempotency
**Status:** I3 baseline implemented; optional component enrichment added by I11 (HEA 1.31.0)

## 1. Scope

I3 adds `EpisodeManager` in `src/hea/efes/core/episode_manager.py`. It coordinates existing immutable P2 `EmotionEpisode` snapshots with I2 `ProfileMatch` results and validated P1 `AppraisalRunResult` input.

The manager:
- creates one active episode for every applicable `MATCH`;
- prevents duplicate episodes when the same event/profile/version/appraisal-profile result is retried;
- permits multiple independent profiles and profile versions to coexist;
- supersedes an active episode when a newer appraisal for the same event/profile/version still matches;
- resolves an active episode when a newer appraisal produces `NO_MATCH`;
- leaves an active episode untouched when a newer result is `INDETERMINATE`;
- rejects older or non-monotonic revisions;
- records typed appraisal and ProfileMatch components without copying arbitrary prompts, transcripts or raw match values;
- exposes immutable, bounded snapshots and explicit terminal transitions.

I3 does not change the P2 episode contract, mutate previous snapshots, update the P3 EmotionGraph automatically, run timers, expire episodes based on guessed durations, persist data, call Host/LLM/memory, grant capabilities or execute actions.

## 2. Public API

~~~python
from hea.efes import EpisodeManager

manager = EpisodeManager()
update = manager.open_or_update(appraisal_run_result, profile_matches)

created = update.created
active = update.active_episodes
history = manager.get_history(
    event_id="event:123",
    profile_id="profile:progress",
    profile_version="1.0.0",
)
~~~

`open_or_update(appraisal_result, matches)` is the P15 contract entry point; `process()` is an equivalent convenience name. It requires:
- one `AppraisalRunResult`;
- a tuple/list of `ProfileMatch` values produced for that exact event and appraisal-profile ID.

Every match is checked against the `event_id` and `appraisal_profile_id` from the supplied `AppraisalRunResult`. A mismatch is rejected before any state changes. A single batch cannot contain two results for the same `profile_id/version` identity.

`EpisodeUpdateResult` contains:
- `created`: newly created active snapshots;
- `reused`: current manager snapshots returned for exact idempotent replays;
- `transitioned`: old snapshots changed to a terminal state by this operation;
- `indeterminate_match_ids`: indeterminate results that were recorded without changing active episodes;
- `no_match_ids`: new NO_MATCH results processed;
- `active_episodes`: current active snapshots after the operation.

The manager also exposes `episodes`, `active_episodes`, `get_episode()`, `get_active()`, `get_history()` and `transition()`.

## 3. Idempotency and revision identity

The active identity is:

`(event_id, profile_id, profile_version)`

The processed appraisal identity is:

`(event_id, profile_id, profile_version, appraisal_profile_id)`

An identical appraisal identity and semantic ProfileMatch replay returns the manager's current snapshot without creating another episode. Metadata-only timestamp/correlation changes do not create a new episode. If the same appraisal identity is replayed with different status, conditions, evidence, provenance or other semantic fields, `EpisodeManagerIdempotencyConflictError` is raised.

A new `appraisal_profile_id` represents a new appraisal revision. It must have a strictly newer `ProfileMatch.evaluated_at` than the latest evaluation recorded for the same active identity. Older or equal-time revisions raise `EpisodeManagerStaleUpdateError`.

Episode IDs are stable hashes of the exact event/profile/version/appraisal-profile identity. Repeated creation attempts therefore resolve to the same identity.

## 4. Lifecycle semantics

| New ProfileMatch | No active episode | Active episode exists |
|---|---|---|
| MATCH | Create ACTIVE episode | SUPERSEDE old episode and create new ACTIVE revision |
| NO_MATCH | Record result; create nothing | RESOLVE the active episode |
| INDETERMINATE | Record result; create nothing | Keep the active episode unchanged |

An INDETERMINATE result is not evidence that an episode ended. It therefore cannot close or supersede an existing episode.

Manual lifecycle changes are explicit:

~~~python
resolved = manager.transition(
    episode_id,
    EpisodeState.RESOLVED,
    changed_at=timestamp,
    reason_code="operator:resolve",
)
~~~

Only `RESOLVED` and `SUPERSEDED` are legal terminal targets. The P2 `transition_episode` validator still enforces timezone-aware monotonic timestamps and safe reason identifiers. There are no autonomous expiration timers.

An explicit manual transition advances the per-identity time guard. A subsequently delivered older appraisal is rejected and cannot reopen or overwrite the terminal episode. A later new appraisal identity may open a new episode.

## 5. Components and provenance

A created episode includes the existing P2 appraisal components plus one `CONTEXT/profile_match` component. This component stores bounded match metadata:
- profile ID and version;
- match ID and aggregate status;
- coverage and evidence status;
- algorithm ID and version.

Its source reference is the ProfileMatch ID, and its provenance is the ProfileMatch source-reference set. The original I3 call shape remains metadata-only. I11 adds an opt-in path that accepts the exact versioned ProfileDefinition catalogue and copies its declarative component_template into a bounded CONTEXT component; it stores the template as data and never interprets or executes it. See [I11 Episode Component Enrichment](EFES-EPISODE-ENRICHMENT.md).

If existing appraisal components plus the match component exceed P2's 64-component limit, the manager rejects the operation. It never silently drops a dimension or provenance reference.

## 6. Bounds, atomicity and concurrency

Default capacities follow P3:
- maximum retained episode snapshots: **128**;
- maximum active episodes: **64**;
- maximum processed-match idempotency records: **1,024**;
- maximum matches in one batch: **256**.

Capacity values are configurable downward but cannot exceed the P3 limits. The manager does not evict history. At capacity, it raises `EpisodeManagerCapacityError`; the caller must explicitly create a new manager or make a separately designed archival/persistence decision.

Each batch runs under a re-entrant lock and operates on staged copies of the indexes. If validation, stale-time, component-size or capacity checks fail, none of that batch's changes are committed. Concurrent retries of one ProfileMatch create one episode; subsequent deliveries reuse the stored snapshot.

The manager is process-local and in-memory. It is not a distributed lock, durable store or cross-process idempotency service. P10 persistence is not enabled by I3.

## 7. Errors

- `EpisodeManagerInputError`: invalid arguments, mismatched references or unsupported terminal targets.
- `EpisodeManagerCapacityError`: bounded history, active, processed-match or component capacity reached.
- `EpisodeManagerStaleUpdateError`: old/non-monotonic revision.
- `EpisodeManagerIdempotencyConflictError`: same appraisal identity, different semantic match content.
- `EpisodeManagerError`: base exception for manager-specific errors.

Existing `EpisodeError` from P2 may also be raised by the underlying episode transition contract for invalid timestamps or episode state.

## 8. Verification and limitations

The I3 suite is `tests/test_efes_episode_manager.py`. It covers creation, I2-to-I3 integration, repeated and concurrent delivery, simultaneous profiles, profile versions, supersession, resolution, INDETERMINATE handling, stale revisions, explicit transitions, bounds, source mismatches, atomic rollback and getters.

All tests use synthetic software data. Passing them does not validate emotion recognition accuracy, psychological constructs, consciousness or subjective experience. Episode records are software state only.

## 9. Compatibility note

I11 extends the manager through optional keyword-only inputs. Calls that use only `process(appraisal_result, matches)` or `open_or_update(appraisal_result, matches)` retain the original behavior and create only appraisal plus ProfileMatch components. The richer path, input requirements and idempotency rules are documented in [I11 Episode Component Enrichment](EFES-EPISODE-ENRICHMENT.md).
