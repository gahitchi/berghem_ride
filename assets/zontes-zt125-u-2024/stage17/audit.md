# Stage 17 — audit of the existing reconstruction pipeline (Stages 10–16)

Date 2026-12-11. Baselines audited: `stage15/` (immutable) and the Stage 16 checkpoint (`stage16/`, `export/stage16`).
Purpose: identify where the current asset is a *hypothesis* rather than evidence, and which limitations of the method
(not of individual parts) cap its accuracy. Nothing in the baselines is altered by this audit.

## 1. Evidence base

| Item | Current state | Limitation |
|---|---|---|
| Primary photographs | Valencia studio rotation, 38 frames, 1200×800 (decoded), one physical bike, one session | One bike, one lighting, one camera height; no independent physical sample for cross-checks |
| Camera geometry | Shared focal 3959.5 px at w=1200 (horizontal FOV ≈17.2°), distance 7.25 m, elevation −0.011°, roll +0.25° | Near-orthographic, **horizontal** views only. Depth along the line of sight, the top surfaces (tank top, seat tops, cockpit) and plan-view widths at a given station are seen only at grazing angles |
| Calibration landmarks | Toroidal tyre shells at engineering axles, lower tyre boundaries (6 scanlines) | Good choice of independent landmarks, but only lower tyre arcs; focal ↔ distance ↔ elevation strongly correlated; no distortion model; per-view crop translations plus a periodic crop correction is a flexible model that can absorb systematic error |
| Elevated views | Source E (U1, other variant), source T (no wheels) | None calibrated; the top view is effectively unobserved |
| Donor parts | 99 Gigs 2024 U listings (isolated OEM parts), OEM diagrams | Used qualitatively for planforms; no part photo has a calibrated camera or a metric scale |
| Video | Excluded until Stage 17 (no yt-dlp) | EICMA show bike and a 2160p showroom walkaround now admitted, see `video-register.json` |

## 2. Geometry method

1. **Prior-dominated surfaces.** Every body panel is a deformation of the Stage 10–15 cage. The hull step applied *bounded inward*
   displacements (≤22 mm saddle, ≤16 mm panels) from a tolerant visual hull. The method can remove volume but cannot add it where
   the prior is too small, and it cannot see concavities (visual hulls are concavity-blind).
2. **Silhouette ceiling.** Stage 16 clamps new parts under the Stage 15 side silhouette. That is an inherited constraint with no
   independent evidence: if the Stage 15 tank top is low or narrow, the clamp preserves the error.
3. **Sections are not modelled, they are measured after the fact.** Sections (`stage16/fit/sections-*.json`) are reported but the
   surfaces are not built from section curves, so shoulders, creases and the tank crown are not controlled explicitly.
4. **Steering assembly.** Steering axis pivot (0, −1.165, 0.745) m, axis ≈20.5–21.6° from vertical; fork lower offset 20 mm.
   Stage 16 fork studies (`fork-shift.json`, `fork-centreline.json`, `fork-placement.json`) put the photographed legs 30–45 mm
   rearward with ≈23.6° rake. Headlight, cockpit, handlebar, mirrors and mudguard all hang off `BR_STEERING`, so an axis error
   propagates to every front-assembly part. The evidence comes from the *same* horizontal telephoto calibration; it has never been
   checked against an independent camera.
5. **Height (−10 mm, EU convention).** Unresolved. The deciding evidence (an elevated, calibrated cockpit view) was not available.

## 3. Evaluation

1. **One dominant metric.** Whole-bike silhouette IoU (≈0.874). It is dominated by wheels, engine and frame; the full Stage 16
   upper-tank rebuild moved it by +0.00005. It is unit-less, insensitive to interior edges, seams, plan widths and top surfaces,
   and it averages local errors away.
2. **Holdout contamination.** The eight withheld Valencia frames (3, 8, 14, 18, 23, 27, 32, 36) were scored repeatedly while
   decisions were taken (e.g. tank component IoU on 23/36 in Stage 16). They are now validation data, not a strict holdout.
   They also share bike, session, lighting and camera with the fit set.
3. **No metric units.** Residuals are in pixels of a 7.25 m telephoto view (≈0.55 px/mm at the bike); errors along the line of
   sight are invisible.
4. **Visual QA gaps.** Comparison renders are not systematically inspected; `stage16/comparison/ortho/uppertank-tank/tank-front.png`
   is blank (camera framing) and was published.

## 4. Tooling

Custom solvers (SciPy) and a C rasterizer were written because OpenCV, COLMAP and yt-dlp were unavailable. They work, but the
lack of feature-based multi-view geometry meant no structure could be triangulated, only carved.

## 5. Consequences for Stage 17 (implemented in this order)

1. **Independent cameras.** Calibrate new cameras from independent landmarks only (rim/tyre circles at known axles, ground plane,
   wheelbase 1355 mm) with OpenCV + SciPy robust least squares; per-image residuals and parameter covariance; reject weak
   cameras. Where a video orbits one static bike, recover relative poses with SfM on the *background* (rich texture) and scale
   with the wheel landmarks. One physical bike per set; colour variants of the same model are admissible for geometry only.
2. **New partition** (`evaluation-partition.json`): fit / validation / holdout across *different bikes and cameras*; the Valencia
   withheld frames are reclassified as validation. Old scores stay unchanged.
3. **Steering first.** Verify the fork displacement and rake against the independent cameras before any front-assembly work.
4. **Component metrics in mm**: landmark errors, edge-to-edge distances, widths at stations, sections, reported per component;
   whole-bike IoU is a secondary regression check only.
5. **Section-driven surfaces** for moulded parts (lofted section curves with explicit shoulders), parametric rebuilds for
   mechanical parts, and no silhouette ceiling where better evidence exists.
6. **Mandatory inspection set** per modified component, inspected before acceptance; blank renders fail QA.
