# ADR-0123: bounded, conditional modeling safety qualification

Status: accepted implementation scope; renderer/native acceptance remains separate.

## Decision and ownership

`modeling.safety` is the independent pure owner of the opt-in numerical-profile
qualification. It consumes the supplied public modeling core (`validate`,
`serialize`, `read`, `meshes`, `placements`, `apply`); it never imports another
module's domain, interprets source transforms in place of the core, writes assets,
contacts providers, or changes renderer state. Its manifest exposes only an
internal service, not an AI tool. Callers own scope projection and final gates.

Document validity and qualification are distinct. Legacy documents remain valid,
editable and undoable. A report has `qualified`, `unsafe`, or `unverified`
qualification, source and request digests, bounded addressed findings, coverage,
assumptions, and explicit missing renderer evidence. Only complete conservative
coverage may be qualified **under the stated mathematical model**. This is not a
render certificate or an arbitrary GPU/backend guarantee. A renderer-dependent
publication gate additionally needs independently checked renderer premises.

## Approved envelope and initial supported subset

The user-selected envelope is Godot 4.6.3 Compatibility, perspective near >= .05 m,
camera distance to the fixed model center <=20 m, model radius <=2 m, world
coordinates within +/-100 m, opaque single-sided materials and an explicit hinge
range. Bounds apply to all geometry, including hidden geometry and the entire
closed motion interval. Nothing clamps an existing camera or changes appearance.

The initial mathematical model additionally declares: D24 normalized depth; correctly rounded binary32
normal arithmetic without overflow/flush of relevant normal values; a world-baked
vertex path; exact shared-edge raster coverage; and an explicit bounded normalized
depth arithmetic model described below. Hierarchical export, custom depth,
shadows, external geometry, transparency and real rasterizer error are not
attested by this owner. These are conditional premises, not measured Godot facts.
Unsupported premises return `unverified`, not successful renderer acceptance.

The useful finite subset is nondegenerate closed convex, exactly welded meshes
whose source and binary32 world-baked triangles pass exact supporting-plane and
manifold checks. This proves self-surface noncompetition under single-sided
convex-boundary culling and shared-edge coverage, without ignoring arbitrary
self pairs. Duplicate coplanar interiors are rejected. Close inter-part surfaces,
nonconvexity, numerical collapse and unresolved contact fail closed. Exact
coplanar opposed triangles may be excluded only if they remain exactly coplanar
and opposed after binary32 world baking, because their rounded front half-spaces
are then disjoint. Source coplanarity alone is insufficient. This does not exempt
other nearby edges or an entire joint.

One rigid local hinge about x/y/z relative to the current base is supported.
Its effective frame must have exactly orthogonal equal-length rational columns
with an exactly representable cardinal world unit axis; shear/nonuniform animated
frames and simultaneous/nested motions are not covered. Moving meshes must be
cardinal extrusions: matching planar sections, two distinct axis levels, convex
polygon support and cap triangle orientations with exact perturbation margins.
This algebraic invariant preserves a closed convex binary32 boundary for **all**
ideal angles, unlike checking convexity at sampled poses. Independent vertex
rounding has projected error `e2`; determinant changes are bounded by
`2*e2*(|AB|+|AC|)+4*e2^2`. Equal projected endpoints round identically. The core constructs
every analyzed pose without modifying the supplied document.

## Derivation, not an epsilon

Let `u=2^-24`, `gamma(k)=k*u/(1-k*u)`, `q=1/(2^24-1)`, `n=.05 m` and `e`
bound world-baked binary32 position error. The approved camera-to-model-center
distance and model radius bound every rounded intersection's radial distance by
`R=20+2+e`. For two intersections on the same contributing ray with axial cosine
`c>0` and radial distances `r1,r2<=R`, conventional perspective depth has

    |D2-D1| = B*|r2-r1|/(c*r1*r2) >= n*|r2-r1|/R^2

because `B>=n` and `c<=1`. This radial derivation needs no extra FOV constraint or
positive lower bound on `c`. The ideal camera/view/projection path is a declared
premise; no unbounded engine view-transform error is silently included.

The declared depth evaluator is the correctly rounded conversion and evaluation
of `D=A-B/z` with normal binary32 operands, `A<=2`, `B/z<=2` (e.g. far>=2*near), and at most eight
rounding factors on each term. A conservative absolute per-surface normalized
error is `E=4*gamma(8)`. The conditional pair gap is therefore

    clearance = 2*e + (22+e)^2*(2*E + 2*q)/n

where `e` is a rational upper bound on world-baked binary32 conversion error
(Euclidean norm, evaluated with integer square-root upper bounds). Two D24 steps
reserve storage/tie uncertainty. `gamma(8)` follows the declared evaluator, not
an empirically guessed number of depth quanta. The bound is intentionally very
pessimistic (roughly 3.81 cm). Actual Godot shader, clipping, coverage and depth
interpolation need independent qualification; this evaluator is NOT claimed to
describe every GPU's rasterizer. No 1 nm shift, render priority, texture change
or sample-only test substitutes for the premises.

Exact binary-rational triangle predicates and distance calculations establish
strict separation. For a hinge interval and midpoint, every moving point is
within `rho * min(2, max_angle_delta*pi_upper/180)` of its ideal midpoint pose,
where `rho` bounds its distance to the hinge pivot. The model's continuous path
is an ideal rigid hinge followed by world-baked binary32 vertex rounding; actual
engine animation/export arithmetic is a separate unmeasured premise. The core midpoint geometry is
compared with a rational Taylor enclosure of the ideal rotation (bounded pi and
Lagrange remainder); no assumption of correctly rounded platform sine is needed.
Subtract both displacement tubes from separation, or subdivide. Coverage spans
the full closed range; samples supply witnesses, never a sweep proof. Whole-sweep
radius and coordinate bounds follow the pivot-centered bounding sphere.

An unresolved midpoint may stop analysis early with `unverified` and addressed
evidence; it is unnecessary to exhaust subdivision around a pose already below
the conservative clearance. This is a refusal witness, not a renderer collision
proof or sample-based sweep acceptance. Only certified complete intervals permit
qualification, and unvisited intervals remain explicitly pending.

## Refusal, budgets, integration and repair

Invalid source is reported separately from unsupported/out-of-envelope source.
Unknown profile, materials, numerical path, malformed declarations, topology,
unresolved intervals and exhausted independent geometry/pair/pose/output budgets
never become safe. Finding truncation cannot erase the accumulated verdict or
replace the known unresolved-pair total with the retained finding-detail count.
Reports are deterministic and source-bound; no clocks, IO or host-dependent
render claims enter their contents. Revalidation is required after every change.

A repair helper may return only an addressed ordinary world-translation proposal
for an explicitly selected smaller decoration and reference surface normal. It
must reject stale evidence and never apply, prioritize or silently choose a
repair. Callers must preview it through the existing draft/consent/Undo path and
requalify the complete result. Qualification itself has no effects.

Parent integration separately owns corpus routing, scope filtering, core-port
binding, native status/preview/Undo, gate policy, UV work, render evidence and
packaged builds. Local tests and four hand-enumerated public-port corpus cases
are pure-owner evidence only, not full/native/provider/release acceptance.
