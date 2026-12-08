# ADR-0126: editable indexed polygon geometry and authored UV islands

- Date: 2026-12-06.
- Status: accepted for staged implementation in `development`; **not implemented
  or accepted**.
- Context: user review of the rendered chest rejected current geometry quality
  and discontinuous texture mapping. Equal texel density is a limited benefit,
  not an artistic pass. ADR-0113 deliberately excluded free polygon editing and
  UV authoring from its first version; the user has now explicitly expanded that
  scope.

## Decision

Extend the existing `modeling.editor` source owner with a versioned editable
indexed-polygon element. Do not create a second model format, a per-button
module, or a GDScript geometry engine. Keep authored topology and UVs in the
canonical `.gamodel.json`; generate deterministic triangulated render surfaces
from that document through the public modeling core. Static compiler batching
remains a separate export optimization and is not a topology operation.

The new document schema version is 5. Schemas 1–4 remain readable and
serializable with their current bytes, generated primitive geometry, UVs and
operation behavior; reading an older file does not migrate it. A mesh element
contains local-space vertices with stable mesh-local IDs and ordered polygon
faces. Each face has a stable ID, ordered references to at least three distinct
vertices, a material ID, and a stable UV-island ID. Each face corner has a
stable ID and authored UV coordinate. IDs remain stable across unrelated edits;
deleting a component removes only references owned by that component. Derived
triangle or render-vertex IDs are not source identities.

The initial polygon subset has no holes. Coordinates and UVs are finite and
bounded. Each polygon is simple, planar and non-degenerate. An undirected edge
may have one incident face (a boundary) or two; more than two is invalid, and
two-face incidence must have consistent winding. A face may be open-sided; this
editable-topology validity is not a closed-solid or safety qualification.

UVs are per-corner and persisted. Every face belongs to exactly one island.
Across a shared edge in the same island, the corresponding endpoint UVs must be
identical; an island boundary is an explicit texture seam. UVs on different
islands may differ. This source representation is independent of the existing
primitive/material `uv_faces` transform: polygon UVs are already authored and
must not be transformed a second time by the box/cylinder policy. Later unwrap,
packing, orientation and texel-density tools must preserve explicit island
identity or return a new previewable result; they are not implied by this ADR.

Concave simple polygons are triangulated deterministically, preserving source
winding and carrying each render triangle's source face and corner provenance.
Unsupported or ambiguous input is rejected, never silently fan-triangulated.
Render vertices may be duplicated for UV, normal or material boundaries; that
does not duplicate editable source vertices. Box/cylinder mesh generation stays
on its existing path and keeps parity for schemas 1–4.

The first implementation slice must keep the public owner and caller boundaries
as refined by accepted [ADR-0131](0131-modeling-session-state-owner.md):

- `modeling.editor` validates and atomically applies stable-ID topology and UV
  edits to a detached copy. `modeling.sessions` advances one revision and records
  one Undo entry through the same validated core transition.
- Public topology reads are paged and scope-filtered by mesh/face/component;
  never return an unbounded whole mesh as default model context. AI drafts retain
  existing isolated-draft, explicit decision and one-Undo behavior. They gain no
  manual scope or publication authority.
- The editor, AI read allowlists, workspace commands, skill, compiler, source
  serialization, native scene export and native viewport consume the same core
  conversion result. Native face picking uses that conversion's provenance and
  emits stable source IDs. GDScript presents controls and sends operations; it
  does not decide topology, triangulation or UV continuity.
- Ordinary mesh export rows receive an explicit versioned contract. Export
  schema 2's compiled static-group `type:"mesh"` row is not reused for an
  editable source element. Existing serializer and schema-1/2 fixtures remain
  strict; provenance is not silently added to scene files.
- Safety remains independently fail-closed. Polygon-source validity alone
  cannot set a qualification or renderer-attestation flag; the current safety
  API may report unsupported/unverified until its owner proves an applicable
  case.

Operations must have preflighted component references and count/byte/triangle
budgets, deterministic generated IDs, atomic failure, stale-revision refusal,
scope enforcement and exact replay behavior. Any bevel/extrude/inset/unwrap
algorithm is a separately tested operation contract; this decision does not
claim those operators already exist. Do not implement a complicated operation
as a hidden sequence of box/cylinder primitives.

## Ownership and size constraints

The cohesive document/geometry owner remains `modeling.editor`; session-state
ownership is assigned to `modeling.sessions` by ADR-0131. Pure topology/triangulation
code may be extracted only as an internal helper with no IO or foreign-domain
imports. Choose file boundaries after measuring the current working tree. The
reviewed baseline was 2,950/3,000 `modeling.editor` lines (including tests),
5,796 lines in the modeling area and 8,380/8,400 in `python/modules/editing`;
concurrent work can change these counts. Do not raise any limit, pin, or skip.
If further behavior cannot fit while respecting existing limits, propose another
cohesive ownership adjustment before implementation; do not quietly exceed a cap
or create one module for each operator.

## Required staged verification

Before source implementation, preserve RED evidence for schema, operation and
tool-contract gaps. Add focused owner regressions for:

1. schema-1–4 serialization/geometry/UV parity and schema-5 canonical roundtrip;
2. stable IDs, references, finite/count budgets, planar/simple polygon checks,
   open boundaries, manifold incidence, winding and atomic malformed rejection;
3. deterministic concave triangulation, winding and triangle-to-face/corner
   provenance, including degeneracy and budget limits;
4. UV seam and same-island edge continuity, scoped face paging, safe feedback,
   edits/Undo/reopen and out-of-scope denial;
5. per-material compiler surfaces, exact ordinary-export contract, strict native
   scene serialization, and native face-pick roundtrip.

Run stable-source scoped quick with no skips, then build a matching frozen
Windows candidate and test its exact installed bytes at the affected native and
publication boundaries. Only after the public Modeling/Graphics tools can access
the correct isolated project and explicit native consent is granted may a new
task-only subagent receive the chest task. Record real calls and its honest
quality/usability feedback. The user separately judges the artwork. A genuine
modeling attempt, checker view, beautiful screenshot, or conditional mathematical
report does not by itself close the original M01–M17, provider-loop, renderer,
full CI, main or release gates.

## Rejected alternatives

- A pile of boxes/cylinders or a scene-generation script as the editable source:
  no connected component topology and no durable authored UV islands.
- Treating a final ArrayMesh, compiler batch or draw-call count as editable mesh:
  render buffers are derived and often split attributes at seams.
- Re-triangulating or applying UV business rules in the renderer/GDScript:
  creates divergent geometry, weaker tests and inconsistent exports.
- Automatically upgrading schemas 1–4, guessing missing UV islands, welding
  by floating-point position, or silently accepting non-manifold input.
