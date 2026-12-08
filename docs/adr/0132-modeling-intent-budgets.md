# ADR-0132: Separate modeling intent budgets from resource ceilings

- Date: 2026-12-08.
- Status: proposed.
- Scope: development modeling; no behavior changes are accepted by this proposal alone.

## Context

Current modeling limits mix different policies. `asset_intent.triangle_budget`
is a declared quality/detail target and currently blocks `draft_offer` when the
target is exceeded. Document, indexed-mesh, animation, history, storage,
analysis, and transport limits also bound parsing, allocation, validation time,
durable state, or response size. Treating all of these as one kind of “model
budget” either prevents useful detail or removes necessary resource protection.

The closed character attempt r11 contained 18,496 triangles, below the current
100,000-triangle document ceiling. Its failed batches were refused after long
execution/expired authority; geometry-count exhaustion was not observed. A
larger ceiling alone would not address that failure and could increase the
validation work.

## Proposed decision

1. Treat user/model-declared artistic targets, beginning with
   `asset_intent.triangle_budget`, as recommendations. Exceeding such a target
   must produce an explicit advisory, not silently change geometry and not by
   itself block offering a complete draft.
2. Keep deliverable and scope checks mandatory: declared parts/materials/clips
   still need to exist and match the requested representation. An advisory is
   not completion evidence, user consent, or publication authority.
3. Keep absolute resource and integrity ceilings fail-closed. This includes
   bounded document/mesh/animation data, finite numeric ranges, source and
   output bytes, operation/frame sizes, paged reads, history/store capacity,
   and deadlines/consent. They are not converted to recommendations merely
   because the branch is `development`.
4. Keep bounded geometry-analysis budgets. Exhaustion remains explicitly
   incomplete/unknown and can never be reported as a clean scan. Improve the
   algorithm or raise a measured ceiling only with owner-level benchmarks and
   regressions for runtime, memory, adversarial input, and incomplete results.
5. Any proposed increase to a hard construction ceiling requires a separate
   change record with measured supported workloads and an identified absolute
   ceiling. No unlimited input, implicit user override, or silent truncation.
6. Report each limit by category in the modeling skill/API: recommendation,
   structural/resource ceiling, transport/authority bound, or analysis budget.
   Explain the recovery path when a hard bound is reached.

## Candidate capacity increment (not yet accepted)

Consider one measured, local increase for editable indexed meshes:

| Bound | Current | Candidate | Reason |
|---|---:|---:|---|
| Vertices per mesh | 20,000 | 50,000 | Allows 10,000 disconnected triangles (30,000 source vertices) while remaining below the document-byte ceiling in the synthetic profile. |
| Total face corners per mesh | 8,192 | 32,768 | Removes the current ~2,730-triangle cap for triangular faces and aligns with the existing 10,000-face ceiling. |
| Faces per mesh | 10,000 | 10,000 | Already bounds the proposed triangular-face workload. |
| Corners per face | 64 | 64 | A topology/parser bound, not the current whole-mesh density bottleneck. |

The in-memory benchmark generated valid synthetic geometry and patched only
these constants in the benchmark process. At 10,000 disconnected triangles,
validation took 0.837 s and canonical validation/encoding took 0.874 s; the
canonical document was 3,849,383 bytes. A connected 10,000-triangle grid with
shared edges and one continuous UV island took 3.774 s to validate and 3.408 s
for canonical validation/encoding; its canonical document was 2,486,102 bytes.
The existing limits accepted 2,730 disconnected triangles (8,190 corners) and
refused 2,731 (8,193 corners). These are single-machine synthetic measurements,
not worst-case, packaged, memory, native, transport, or latency acceptance.

This candidate increment does **not** solve submission of a 10,000-triangle
mesh in one AI request: the measured JSON is larger than the 900,000-byte
argument target. Keep transport and consent bounds unchanged unless the owner
explicitly approves a separate measured proposal. Higher-detail authoring must
remain possible through bounded operations/parts without truncation or false
claims about one-call capacity.

## Candidate implementation and acceptance

The first behavior slice would make only the intent triangle target advisory:
add a RED-first test proving an otherwise complete draft over its declared
target but below the absolute document ceiling can be offered, and that the
response includes a stable, explicit advisory with actual and target counts.
Retain tests for refusal above the absolute document ceiling, missing declared
deliverables, stale scope, cancellation, and replay. Update the reusable skill
and contract documentation so the model cannot mistake the recommendation for
an absolute cap. Do not change native approval, draft application, or file
publication authority.

The candidate mesh increment needs separate boundary regressions for exactly
the old and proposed limits, valid manifold/UV cases, malformed and adversarial
geometry, operation-side preflights (`inset`/`extrude`), and source-byte refusal.
Rerun representative surface-analysis tests and measure peak memory and worst-
case time before acceptance. Do not raise document bytes, global triangles,
transport, time, history/store, animation, or analysis budgets based on these
synthetic results. Before changing any other limit, inventory its owner and
consumers and record whether it is a format invariant, safety/resource
ceiling, transport/authority bound, or bounded-analysis budget.

## Non-goals

- No unlimited geometry or unbounded provider/native work.
- No raising HTTP/MCP frame or consent/deadline limits to solve modeling cost.
- No weakening geometry validation, atomic batches, checkpoint integrity, or
  publication preview/confirm/WAL/CAS/rollback.
- No claim that this policy change repairs the saved r11 artwork or proves
  native publication, application, or visual acceptance.
