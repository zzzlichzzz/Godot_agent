# Security invariant: bounded private silhouette expansion

This contract applies inside the existing approved Graphics draft_batch; it is not a new tool or authority. Technical verification and development status are recorded in [the Graphics plan](../graphics-ai-plan.md).

# Bounded additive expansion in the existing draft workflow

## Public operation

Inside existing `draft_batch.operations`, accept exactly:

```json
{"op":"silhouette_expand","role":"declared_role","runs":[[3,3,3]]}
```

The example is a generic synthetic cell, not an art recipe. No path, layer, source-layer selector, color, offset, phase override, or other field is accepted. `role` must be a string already declared in this draft's palette; unlike `region_transfer`, it need not yet have a region entry. Invalid role/fields/runs use static safe messages without echoing submitted values.

Only **flats** permits this operation. `runs` is a list of 1-256 list triples `[y,x0,x1]`; coordinates are strict integers (not booleans), inclusive and in bounds, with `x0 <= x1`. Repeated/overlapping runs deduplicate naturally. Every selected cell must have zero alpha in the **current private silhouette of this detached batch**. Source-layer coverage is neither a selection nor an occupancy source. A prior expansion in the same batch makes a cell occupied for later expansion.

## Success invariant

On the existing detached working copy, write the declared role's opaque base-ramp color to selected private-silhouette cells, union their indices into only that role's sorted ownership, and render flats. Preserve existing silhouette coverage/colors, all prior ownership, all other private/source layer bytes and metadata, and all other pixels. A declared but unassigned role may receive its first owned cells. No source bytes are erased, moved, resampled, or semantically interpreted.

The existing permanent edit contract remains a **net rendered-RGBA** constraint against its frozen approved baseline. It intentionally does not become a hidden-layer/ownership lock: a source-matching invisible addition may satisfy that permanent contract. The optional local batch mask remains the existing **net rendered/private-layer/ownership** narrowing guard and rejects that same hidden addition outside its local area. Same-color owner changes outside the local area still refuse; a there-and-back detached net-zero ownership change remains permitted. Neither guard grants new authority.

`visual_changed_pixels`, `draft_changed_pixels`, source preservation/erasure flags and cleared counts retain their existing meanings. Batches containing expansion also report existing net `region_changed_pixels` (owner-before versus owner-after, including `None -> role`). A newly owned cell counts once there; a normal one-cell addition changes both private silhouette and flats, so `draft_changed_pixels` may be two while the visual/ownership changes are one. Counts describe the entire batch's **net** result, not the requested run length or an artistic quality score.

## Occupied refusal

Any selected existing silhouette cell refuses the whole detached batch before saving:

- `kind: invalid_input`, `reason: silhouette_expand_occupied`;
- `affected_count`: unique occupied selected cells only;
- `affected_bounds`: `[x0,y0,x1,y1]` with exclusive upper bounds;
- `affected_sample`: at most 16 `[x,y]` cells in row-major order;
- `sample_truncated`, `atomic: true`;
- existing dispatcher enrichment: saved `current_revision`, `draft_unchanged: true`.

No submitted role/path/unknown-field text or source data is echoed. Earlier operations in that refused batch leave no saved effects. The saved revision, inspections, comparison pair, receipts and working-art bytes remain exact. Retry with fresh request_id and corrected empty-cell runs; do not overwrite an occupied cell or renew authority to bypass refusal. Existing ownership corrections use `region_transfer`, not expansion.

## Responsibility and unchanged transaction path

The implementation stays in `graphics.editor.domain.workflow`: no extra module or IO. Its only new helper is the pure additive operation. `ai.py` adds the occupied reason to its existing safe saved-error allowlist. Existing dispatcher revision/replay/conflicting-replay, comparison snapshots, full-current-preview requirement, stage checkpoints, WAL-before-checkpoint, and offer/one Undo/redo remain the owners of their behavior. No new tool/capability, authority bypass, back/reset/checkpoint mutation, later-phase transform or source selection is introduced.

Generic tests cover precise old-byte preservation, assigned/unassigned roles, duplicate 256-run boundary, strict negatives/no echo, every wrong phase, alpha occupancy, late atomic refusal with >16 affected cells, restart/replay/staleness/current preview, actual WAL-intent recovery and ordinary offer/Undo/redo, both masks and invisible same-color ownership. This is mechanical regression coverage, not an artwork evaluation. Parent-owned full acceptance and security review are still required.
