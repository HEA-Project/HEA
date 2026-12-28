# Evidence-based Identity — v0.9.0

## Purpose and scope

The identity subsystem maintains a compact, versioned technical profile of HEA itself. It may describe implemented capabilities, known limitations, verified configuration and operational patterns supported by observations. It is a data model, not a personality, relationship, consciousness or subjective-self model.

The subsystem does not profile the user, infer the user's sensitive traits, model attachment, or optimize for emotional dependence or retention.

## Claim types

- `capability`: a technical capability backed by test or operational evidence.
- `limitation`: a verified or explicitly qualified constraint.
- `configuration`: a configuration fact supported by a source record.
- `operational_pattern`: a recurring behavior evidenced over time.

Each claim has a safe dotted attribute, a bounded textual value, confidence, status, creation/update timestamps, a revision number and one or more references to exact memory-record versions. The profile stores references rather than copying the underlying evidence text.

## Evidence policy

The default policy requires:
- at least two distinct supporting memory record IDs;
- supporting observations spanning at least two UTC calendar dates;
- mean supporting confidence adjusted for contradiction ratio of at least 0.75;
- evidence references to episodic, semantic or procedural records only;
- no `SECRET` evidence.

An evidence reference identifies one record ID and one exact version. Only one version of each record ID may be referenced by a claim; a record cannot be labelled both supporting and contradicting. Contradicting evidence lowers confidence; a contradiction at least as strong as the supporting evidence rejects the proposal.

Thresholds are engineering policy values, not scientific truth probabilities. They can be tuned only with a written rationale and regression tests. The engine validates references against the encrypted memory store each time a proposal is assessed.

## Lifecycle

1. An authorized host component creates an `IdentityProposal` using existing memory references.
2. `IdentityEngine.assess()` resolves and validates every reference and calculates its assessment.
3. `submit()` creates a new claim or merges additional evidence into an unchanged claim.
4. A changed value requires `revise()` with entirely new evidence record IDs; claim type and attribute remain stable. Repeating an identical submission is idempotent and does not create a new revision.
5. `retire()` marks a claim inactive without erasing its historical record version.
6. `reload()` reconstructs the latest claim versions from encrypted autobiographical memory records and rechecks every active claim against the exact evidence versions. Missing, forbidden or inconsistent evidence changes the in-memory status to `INVALIDATED` and removes the claim from active lookup.

All writes use the existing encrypted memory API. The engine changes its in-memory profile only after persistence succeeds. Identity persistence uses `INTERNAL` sensitivity and a dedicated source identifier.

## Security and limitations

- Do not give the LLM direct access to `IdentityEngine` or memory write methods.
- Do not accept a claim merely because the LLM proposed it; the host must validate provenance and policy.
- Claims remain local in the encrypted memory store.
- A trusted application with the unlocked memory store could still insert a forged source record; the engine is not an OS security boundary. Restrict DB access to the host process and trusted code.
- Retirement does not physically erase historic record versions or backups.
- Confidence is a transparent heuristic, not a calibrated probability that a statement is true.
- The engine does not automatically generate claims, discover its own identity, or claim subjective experience.

## Minimal example with synthetic evidence

```python
from hea.identity import (
    ClaimType, EvidenceReference, IdentityEngine,
    IdentityPolicy, IdentityProposal,
)
from hea.memory import EncryptedMemoryStore, MemoryKind

with EncryptedMemoryStore.open("memory.sqlite3", passphrase=passphrase) as memory:
    # These records are synthetic examples. Real claims need evidence
    # gathered on distinct days under the default policy.
    first = memory.add(
        MemoryKind.SEMANTIC, "Synthetic Python runtime test passed",
        source="test-suite", confidence=0.98, sensitivity="INTERNAL",
    )
    second = memory.add(
        MemoryKind.EPISODIC, "Synthetic runtime check completed",
        source="health-check", confidence=0.96, sensitivity="INTERNAL",
    )
    engine = IdentityEngine(memory, policy=IdentityPolicy(min_observation_days=1))
    proposal = IdentityProposal(
        claim_type=ClaimType.CONFIGURATION,
        attribute="runtime.python",
        value="Python runtime validated in synthetic test",
        evidence=(
            EvidenceReference(first.record_id, first.version),
            EvidenceReference(second.record_id, second.version),
        ),
    )
    claim, assessment = engine.submit(proposal)
    print(claim.claim_id, assessment.accepted)
```

The example lowers the observation-day threshold only to demonstrate the API with same-day synthetic fixtures; production policy should retain the default and require observations on separate days.

The `max_claims` ceiling applies to the total number of retained claim identities, including retired and invalidated claims, to keep reload size bounded. Retirement is a status change, not deletion. INVALIDATED is assigned during reload; it is not persisted automatically, so a later reload may reactivate the claim only if its original evidence again validates. Explicit retirement persists a RETIRED status.
