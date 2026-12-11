# Stage 17 — reverse-engineering methodology (work in progress)

Status as of 2026-12-11. Started from the owner's brief "Stage 16 — Reconstruction methodology revision".
Stage 15 and the Stage 16 checkpoint (stage16/, export/uppertank, export/stage16, progress.blend/png) are untouched.
No new build or progress snapshot has been made in Stage 17 yet.

## Done so far
- Tooling (owner-authorised): venv `~/BergamoRide/cache/venv-recon` (system site packages + opencv-python-headless 5.1.0, yt-dlp 2026.12.06).
  yt-dlp needs `--js-runtimes node` (node is at /usr/bin/node).
- Folder layout created: `stage17/{local,source,fit,receipts,comparison,runtime}`. `local/` holds references only (private, never pushed).
- Elevated-photo review:
  - Source E (Matt Williamson U1, 13 JPEGs, Sony ZV-1): spoked wheels, crash bars, handguards: different variant.
    Usable only for components the compatibility register confirms as shared (tank top cover / filler, cockpit).
  - Source T `125U-apertura.jpg`: target bike, tank top close-up, no wheels → cannot be calibrated against independent
    landmarks; qualitative evaluation only.
- YouTube search and 360p triage downloads in `stage17/local/video/triage/` (with .info.json provenance):
  SJ5QgcSA2Ug (VC Estrela, "125 U LCD", 2160p, 2024-04), WSiaY-DBZBc (EICMA 2024 show bike, 1080p),
  DBvVLnBgdTo (Rosciano Moto, Italian dealer), 0uNVmby1RpM (Colzani, Italian dealer), 5F4tngK6n7A and KPsbnaZ1Cm4 (MONTES "U125 LCD"),
  O833Yn9r-_c, x5CZUpcTDhM (U1 LCD, other variant). Not yet inspected.
  Excluded: 2026 model (EICMA 2025: xpNZq_r4EWA, -QCIPPrjsR8), the older pre-LCD U and the U1 unless the register allows them.

## Next steps (dependency order)
1. Triage the videos: extract frames (ffmpeg), confirm the variant (vertical twin optics, rectangular LCD, matte blue/orange, cast wheels),
   keep only one physical bike per reconstruction set; download the admitted ones at ≥1440p.
2. Write the audit of the existing pipeline (stage17/audit.md). Main limitations already identified:
   - single dominant metric (Valencia whole-bike IoU), horizontal-only cameras (elevation −0.011°), so plan widths and the top view are weakly constrained;
   - surfaces are deformed from the Stage 15 mesh and clamped to its side-silhouette ceiling;
   - withheld frames have influenced decisions → no truly independent holdout;
   - no calibrated elevated view; a blank tank-front render in Stage 16.
3. Camera calibration with OpenCV (solvePnP/RANSAC + scipy least squares): independent landmarks only (axles, rim ellipses,
   tyre contacts, wheelbase 1355 mm); per-image residuals and covariance; reject weak cameras. Try pycolmap/COLMAP on a
   single-bike walkaround video if it has enough texture.
4. New evaluation partition (fit / validation / holdout) and recorded as a register; keep all old scores unchanged.
5. Steering axis / fork hypothesis (30–45 mm rearward, rake ≈23.6° vs 21.6°) → verify with calibrated views, then fix the whole steering assembly.
6. Then tank cross-sections (lofted section curves), handlebar/cockpit, headlight, seats, tail, inserts, materials/decals.
Publish source and registers (text only, no photos or builds) to the asset branch `assets/zt125-stage16-upper-body` (worktree ~/BergamoRide/cache/worktrees/zt125-stage16).

---
## Session checkpoint 2026-12-11 (owner shutting laptop down mid-batch)

State: batch 1 candidate built at runtime/work/b1.blend from fit/batch1-params.json (snapshot copy fit/batch1-params.checkpoint-*.json).
NOT yet promoted: progress.blend/png untouched, no milestone build, no Godot import, nothing pushed this session.

### Done this session (evidence in fit/ and runtime/)
- Showroom SfM (runtime/sfm-show): 178/188 imgs, MRE 0.99 px. Registered: fit/show-registration{,-rims,-chassis}.json (scale 0.3128 m/unit from axle nuts, rims 1.96 px).
- Fork: source/fork-scan.py split scans (fit/fork-scan-eicma-{rims,chassis}.json): lower sliders clean minimum at dy 0 (Stage 16 correct); uppers aliased. Decision: rake +4.2 deg about (y -1.32, z .344) instead of 31 mm translation. Valencia front fork deficit -28/-33 -> -9/-8 mm.
- Cockpit (bars/levers/switchgear/mirrors/LCD) decoupled from steering subtree: +22 mm rearward, NO lift (the +8 mm lift was wrong: front-view excess above bars = cable loops). LCD extra -10 mm y, -5 mm z. Side-top LCD -20.5 -> -1.8 mm; front profile -20 -> -9..-13 mm.
- Mirrors: yaw 6.5 deg on clamp bosses (axis option added to batch1.py). Front-view widths now within +-6 mm. Side front-profile mirrors +7/+8 mm (model too far back) -> try yaw ~9.5 deg next rebuild.
- Lateral shape fields (new batch1.py 'lateral' step): shroud wings +33 mm peak at z .775 (end-on deficit 22 -> 9/6 front, 6/2 rear); belly pan bottom -20 mm (21 -> 9).
- Valencia IoU b1 vs S16: f1 .880/.874, f5 .868/.872, f20 .879/.870, f24 .888/.884, f28 .862/.855, f30 .838/.834.
- New tools: source/width-table.py (lateral deficits), source/discrepancy-rank.py (area ranking by part), source/visual-hull.py, source/hull-part.py, source/tail-search.py.

### In progress (resume here)
1. Plate holder rebuild: real holder = deeper spar beam + arrowhead head + wedge hanger (visual hull runtime/hull-tail.npz, 30 fit views, 2.5 mm voxels).
   Mesh made: runtime/parts/plate-holder.npz (spec fit/plate-holder-spec.json, 27k verts) - NOT yet inspected or imported.
   Next: write batch2.py (Blender) to import it (parent 'Tail lamps and registration carrier', black plastic material of 'Registration plate backing'), delete the old backing, REMOVE the b1 spar lift (it was based on a tail-light bin, wrong), re-check with discrepancy-rank.py. Indicators: hull says ~5 mm higher, slightly narrower.
   tail-search (fit/tail-search.json) alone gave only 4% ROI XOR gain (spar -1.5 deg) -> structural rebuild needed.
2. Next by discrepancy ranking (runtime/model-b1-rank.json): handlebar (missing 2081 mm2, 59 mm thick - check bar shape/rise), wheel spoke phase (turntable: phase fixed across views), rear tyre outer profile slightly large, passenger pegs/platforms +8..11 mm lateral, chain, under-engine/exhaust, tail lower returns.
3. Then: deferred-register.md + evaluation-partition.json, milestone build/render/Godot/qualify, push text-only to assets/zt125-stage16-upper-body.

### Deferred register entries (to transcribe into deferred-register.md)
- LCD fore-aft: side-top vs front-profile disagree by ~10 mm -> likely LCD tilt; needs elevated EICMA views.
- Fork upper residual -8/-9 mm at z .63-.68; EICMA upper-tube scan aliased (tube width); rake estimate 24.7 deg provisional.
- EICMA body heights unreliable (paddock stands); use only for steering/top-view.

---
## Checkpoint 2026-12-11 (late) — mechanical-completeness directive, batches M1–M3

Pipeline (all text-spec driven): `source/structural.sh TAG` = build.sh (batch1 → batch2 → build-parts frame-spec → clearance-cut → chain-build → dump)
→ contact-graph → assembly-validate → seat-parts → contact-graph → assembly-validate. Then `motion-check.py` (fit/assembly/motion-spec.json),
`assembly-graph.py` → receipts/assembly-graph-m12.json, `render-views.py fit/render/assembly-views.json`.
Current candidate: runtime/work/m12.blend. Receipt: receipts/assembly-validation-20261211-m12.json. Register: deferred-register.md.

Done
- Frame replaced (stylised spars deleted) by F58-topology parametric frame from fit/assembly/hardpoints.json (frame-spec.json):
  head tube, backbone, downtube + boss, upper gussets, junction box + studs, lower rails ending on pivot plates, cross tube,
  shock clevis, engine rear-lower brackets + bolt, side-stand bracket/bolt/spring, footrest lugs, peg/pedal pivots, F54 rear bracket.
- Swingarm pivot RE-MEASURED: pivot-shaft nut (F73/F44) in views 1/19 → (−.571, .389) (Stage 16 had (−.563, .414)).
  F58 re-anchored (f58-recon-v2: frame −9/−24 mm). Swingarm re-posed about the axle (+2.59°), bosses on the shaft, pivot webs,
  shock re-aimed + rod extended 12.1 mm, pivot hardware/plates moved.
- Front sprocket moved under its guard (−.656, .398); parametric 428 chain (chain-build.py); chain line 0.0 mm.
- Steering stem/bearings (F40), dash posts (F01), headlight brackets (F03/F05), provisional mounting interfaces (logged as such).
- Handlebar subsystem rebuilt (owner request): tapered bar through grip/perch axes, risers with clamp rings + F35 rubber dampers.
- Hidden geometry inside motion envelopes removed (clearance-cut.py; shroud front returns deleted, knee-cover inner faces trimmed).
- Results m12: 842 objects all anchored to frame, 0 floating, joints aligned; steering free ±37.5°; swingarm 120 mm up/60 down;
  fork 80 mm (radiator blocks: M-01); 274 unexpected intersections (M-03). Photo IoU vs b5 mean +0.65e-3.
NOT promoted to progress.blend/png (milestone open: M-01, M-02, M-03). Binary model not committed (ask owner).
Next: cooling remount (F82/F83) → fork sweep; engine envelope/mounts (F64); caliper; linkages (F78/F79); intersection declarations.
