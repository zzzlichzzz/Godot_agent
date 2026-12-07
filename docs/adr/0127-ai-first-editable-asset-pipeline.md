# ADR-0127: AI-first editable assets, rigid animation and glTF handoff

- Date: 2026-12-07.
- Status: accepted for staged implementation in `development`; no feature or
  artistic acceptance is implied.

## Context

The schema-5 indexed-mesh slice is now present, but the public AI workflow still
describes box/cylinder/group as its practical construction vocabulary. A
task-only arcade-cabinet attempt stopped before modeling because the public
workflow had no active Modeling-tab identity/native scope. Its capability report
also correctly noted that topology operators, texture authoring and animation
clips are unavailable. The user has expanded the goal: make the agent a
high-level, AI-friendly asset authoring layer whose output remains a real,
editable Godot asset, beginning with a textured arcade cabinet and simple
button/joystick motion.

## Decision

1. Keep `.gamodel.json` as the canonical editable source. Keep `.tscn` as the
   native Godot scene. Neither a rendered `ArrayMesh`, compiler batch, nor an
   interchange export replaces authored topology or stable source IDs.
2. For a requested finished 3D asset, default to schema-5 indexed polygon
   geometry. Use engine primitives only when the user explicitly asks for
   primitives/blockout or when a deliberately parametric part is the clearest
   editable representation. Preserve old documents and explicit primitive
   operations unchanged; loading never migrates a schema.
3. Give AI a bounded declarative asset-intent contract, then lower it through
   the existing `modeling.editor` owner and atomic dispatcher. High-level
   intent is not an alternate writer, a scene script, executable code, or
   authority to select project paths. IDs, geometry, materials, UVs and later
   animation tracks must be validated and previewed in the existing isolated
   draft/scope/revision/Undo workflow.
4. Add topology operators only as individually specified deterministic
   operations: extrude, inset, bevel, bridge and controlled split. Each must
   preflight component references and budgets, produce stable IDs, preserve
   manifold/winding/UV-island invariants, reject unsupported cases atomically,
   and have RED-first regressions. No hidden primitive decomposition.
5. Add rigid part-animation clips after topology is stable. The first animation
   model is named clips with bounded time and stable element-ID transform tracks
   around authored pivots. Export clips to Godot `AnimationPlayer` and glTF
   animation channels. Button press and joystick tilt are authored part motion;
   input bindings/gameplay behavior are outside the modeling asset.
6. Use glTF 2.0, with `.glb` as the first binary interchange target and `.gltf`
   only when its external-resource path contract is equally safe. FBX is not the
   canonical source and is deferred. Export must validate triangle, material,
   UV, image and animation budgets before writing; use the existing immutable
   preview/confirm/journal/conflict/rollback funnel. Never write directly into a
   game project from a draft or exporter.
7. Textures remain explicit referenced image assets with authored UVs and
   material bindings. Add a bounded texture handoff through the existing
   project-file funnel; no arbitrary URL, path, resource loading, provider
   attachment or hidden image permission. Texture quality includes UV seam and
   continuity review, not merely texel density.
8. Run independent task-only modeling attempts on the supplied reference only
   after the public MCP is bound to the intended isolated Godot project and
   native scope is available. The artist receives the task/reference, not
   implementation coaching. Preserve its actual result and unedited usability
   feedback; fix the agent, then repeat. A stopped attempt is evidence of a
   workflow blocker, not permission to bypass consent.

## Staged implementation and acceptance

Stage A: public intent schema, mesh-first default, capability discovery and
negative/legacy compatibility tests.

Stage B: topology operators with deterministic replay, stable IDs, atomic
failure, manifold and authored-UV preservation.

Stage C: rigid animation document/inspector/editor/export, including clips for
button presses and joystick tilts; verify the saved native scene in Godot.

Stage D: bounded texture asset handoff and GLB/glTF export/import roundtrip with
polygon/material/UV/animation budget verification.

Stage E: real isolated task-only arcade-cabinet run, iterate on its recorded
feedback, then independent artistic review of silhouette, construction,
material/texture continuity, seams, animation and source editability. Only a
saved Godot scene with working clips and the user's eventual review can support
artistic acceptance.

Every stage requires owner-level regression tests, architecture/size/contract/
security guards and scoped quick verification. Native, packaged, full CI,
Linux and release acceptance remain separately reported; a quick pass does not
substitute for those gates.

## Non-goals and safety boundaries

- No auto-consent, provider credential access, direct provider API, arbitrary
  project writes, process termination, or overwrite of game settings/assets.
- No claim that mesh topology validity proves collision safety or renderer
  qualification.
- No automatic decimator/LOD, rig/skin system, sculpting, or FBX parity in this
  first staged pipeline.
- The task-only modeler is not coached with geometric construction recipes;
  guidance changes belong in the reusable agent capability, not in an individual
  artist's prompt.
