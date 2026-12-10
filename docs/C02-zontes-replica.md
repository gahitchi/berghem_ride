# C02 — Exact Zontes replica asset direction

Target: factory-stock Italian 2024 ZT125-U blue/orange. The primitive motorcycle is a development placeholder only; not the final MVP acceptance asset. Search found year-specific dealer images/specs, official current Italian listing, earlier service drawings and a commercial U125 miniature whose dimensional accuracy and rights could not be established. No verified factory CAD or permission obtained. The U1 is a distinct variant. See profiles/bikes/zontes-zt125-u-2024-visual-sources.json. Reference material is not an asset licence. No photos, logos, commercial STL or other third-party assets copied into the repo.

## Reuse-first workflow
Prefer manufacturer CAD with written game-use and redistribution permission. Otherwise create original Blender geometry from correctly identified stock references, then (if online evidence is insufficient) use owner-captured photographs and independent measured landmarks to refine it. Meshroom/AliceVision is an established open-source reconstruction option; reflectivity, transparent lamps and thin cables need manual reconstruction/retopology. Do not mix uncontrolled online photographs into a metric scan. Do not apply a global scale to make the bike match the synthetic rig. An exact replica claim requires real geometry and documented comparison, not plausible silhouette or a successful GLB export.

## Authoring contract
Blender metre units (scale 1), root BR_MOTORCYCLE identity; +X left, -Y forward, +Z up. Ground Z=0, rear axle center X=Y=0 with true axle height, front axle center on X=0 and negative Y. GLB exports Y-up +Z forward. Separate direct child empties BR_CHASSIS, BR_FRONT_WHEEL, BR_REAR_WHEEL, BR_STEERING, BR_FORK_UPPER, BR_FORK_LOWER, BR_SWINGARM, BR_REAR_SHOCK, BR_INSTRUMENTS, BR_MIRRORS, BR_LIGHTS, BR_EXHAUST, each containing actual meshes. Pivot and reference leaf empties BR_REAR_AXLE, BR_FRONT_AXLE, BR_SEAT_REFERENCE, BR_STEER_TOP, BR_STEER_BOTTOM, BR_SWINGARM_PIVOT, BR_LEFT_GRIP, BR_RIGHT_GRIP, BR_LEFT_PEG, BR_RIGHT_PEG. Group boundaries independent of final native mounting. Preserve separate materials, PBR textures and mechanical parts. Export candidate is local and unverified by definition; exactness and physics admission stay false.

Local provenance JSON template (fill with actual references and rights; do not claim permission):
```json
{"schema_version":1,"target":"2024 Italian ZT125-U blue/orange factory stock","asset_origin":"original_manual_reconstruction","redistribution_status":"unreviewed_local_only","sources":[{"reference":"actual source or own capture identifier","scope":"which component/revision","rights":"actual rights status"}]}
```
```sh
blender -b motorcycle.blend --python tools/export-zontes-replica.py -- --provenance provenance.json --output output/zt125u-replica
godot --path game res://replica_viewer.tscn -- "$PWD/output/zt125u-replica"
```
Exporter reads evaluated geometry bounds and landmarks, records metre dimensions and deviations from provisional Italian listing, hashes source blend and GLB, exports selected hierarchy only without fitting. Godot viewer supports orbit and reference views without modifying scale or physics. Only load trusted local authoring assets; this is not a general untrusted GLB ingestion sandbox.

## Independent accuracy evidence
Suggested initial visual targets for later review (engineering proposal, not measured achievement): wheelbase/axle positions within 5 mm of verified measurement, major silhouette and fixed-body landmarks within 10 mm, smaller visible components and mounting points within 3–5 mm where source supports it, original material/paint/decal layout. Record errors per part; do not imply sub-millimetre accuracy from photos. Need independently measured stock motorcycle dimensions or CAD; exactness beyond observed surfaces cannot be established. The provisional 1.355 m wheelbase differs from the existing 1.4 m synthetic physics geometry, so keep the replica inspection separate until physical calibration and mounting are reconciled. No geometry has been acquired, authored or exported on this commit, and no new tests or builds performed under MVP-first policy.

## Optional owner capture later
After exhausting useful online references, if the owner elects to supply evidence: stationary upright motorcycle, diffuse daylight, consistent focal length, multiple overlapping circles at low/mid/high viewpoints plus separate detailed front/rear/left/right shots; no rider, no moving or disassembling bike; include a known-length reference close to the bike without touching moving/hot components. Mask plate and identifying background before sharing. Photos alone do not measure weight distribution, inertia or loaded tire behavior. No capture required for this commit.
