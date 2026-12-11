# BergamoRide development rules

- On the owner's Arch laptop, canonical project root is ~/BergamoRide; Git checkout is ~/BergamoRide/repo. Use the existing clone. Keep all project-specific generated files, receipts, reference captures, caches and builds below the parent. Do not scatter project directories under Home or Downloads. System packages and normal global tool configurations are exceptions.
- Existing repo/output is the ignored staging tree; keep each generation receipt with its assets. Do not overwrite or delete prior receipts or duplicate source clones. Prefer existing project subdirectories; use parent builds/ and cache/ for new external builds/caches where supported.
- Arch Linux is primary, Android secondary. Use Godot 4.4.1 and pinned C++/Jolt, keep synthetic comparison mode stable.
- Research open-source implementations each pass; check license compatibility and pinned revision before importing code/assets. Reuse qualified native APIs before introducing another solver. No proprietary game asset copying.
- Exact stock 2024 Italian ZT125-U and metric Bergamo are targets, not claims. Distinguish documented, provisional, measured and qualified data. Do not silently fill missing OEM measurements. Keep generation source and hashes; do not promote visual candidates into production automatically.
- Use Sculta 0.4.6 and headless Blender with system PATH on the owner laptop. Keep local receipt logs; never mask test failure or report unexecuted tests as passed.

## Qualification cadence (owner direction, 2026-12-10)
- Prioritize substantial feature batches and playable MVP progress. Do not interrupt the owner to pull and run every small change or individual component test. Keep cheap static and numerical checks during development where available; keep existing automated gates and receipts intact.
- Batch local/CI execution at meaningful integration milestones: whole motorcycle presentation, native ride/controls/physics, first playable Città Alta slice, then MVP performance/release. Earlier execution only if a blocking regression, uncertain critical integration contract or explicit owner request makes it necessary. Record unexecuted changes as unqualified, not passed. Do not use reduced cadence to waive final acceptance or silently weaken thresholds.

## C04 world development methodology (owner approved, 2026-12-11)
- Follow docs/C04-world-architecture-redesign.md and its D0–D5 gates. Design and engineer before implementing world features; evaluate proven upstream tools before writing another mesher. Preserve C03 diagnostic baseline. No more speculative landmark or independent collision-layer patches.
- D0 must identify actual Largo Colle Aperto on independently registered, permitted references. Do not equate old rectangle or road-only spawn with the square. Track source rights and accuracy separately from availability.
- D1 ground must have shared topology, continuous native support and explicit intentional level discontinuities. Do not substitute isolated raycasts for full-slice riding acceptance. Failures must drive architectural decisions, not relaxed gates. Batch local tests only after meaningful integration.
