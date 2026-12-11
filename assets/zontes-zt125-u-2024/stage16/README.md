# Stage 16 — upper-body geometric reconstruction (in progress, milestone 1)

Baseline: `../stage15` (immutable; its failed height receipts are preserved unchanged).

## Done in this milestone
- **Measurement convention.** Owner decision: keep the Stage 15 mirrors and measure width and height without the rear-view mirrors, per Commission Delegated Regulation (EU) No 44/2014, Annex XI, Appendix 1, points 1.4 and 1.5. The verbatim text is in `dimensional-evidence.json`.
- **Qualification.** `source/qualify.py` adds a `regulatory` gate. The archived gates run unchanged and their raw results are kept. The Stage 15 checksums are now part of the preserved baselines.
- **Upper tank (sub-stage `uppertank`, packaged as `stage16`).**
  - The seamed Stage 15 dorsal pair, the five-scallop lid and the keyless surround are replaced by:
    - a single dark top moulding. Its lateral boundary follows the dark/blue shoulder line measured in calibrated fitting views (`fit/tank-shoulder.json`, `fit/shoulder-profile.json`);
    - a keyhole top cover, OEM part 1020412-317052 (shared by the U and U1). Its planform comes from the isolated photo of the 2024 donor;
    - a six-notch filler lid on a housing ring.
  - Every new part is clamped under the Stage 15 side-silhouette ceiling.
- **Registers.** `compatibility-register.json` and `reference-register.json` record source access status, the partitions and permitted photographic use.
- **Sections and views.**
  - `comparison/sections/` holds the transverse and longitudinal sections, Stage 15 against Stage 16, with the measured boundary points.
  - `comparison/ortho/` holds orthographic views of Stage 15 and the upper tank.

## Results
- Unadjusted Valencia IoU, Stage 15 → Stage 16:
  - fit 0.87357 → 0.87362;
  - withheld 0.87865 → 0.87868;
  - alternate exposure 0.80455 → 0.80455.
- Withheld tank component (frames 23 / 36): 0.8077 → 0.8094 and 0.8744 → 0.8759.
- `receipts/qualification-stage16`: studio, Godot, baselines and non-dimensional geometry pass. **Regulatory height fails:** 1.0950 m against the manual 1.105 m (−10 mm). This is an unresolved discrepancy (see `height_investigation`). Width 0.8450, length 1.9983, wheelbase and seat height pass. The physical height including mirrors is 1.2291 m.

## Open items and owner decisions
- **Fork (owner decision).** The legs photograph about 30–45 mm rearward of the model, with a rake of about 23.6° (model 21.6°). A coherent fix moves the steering axis and pivots, so nothing has been changed yet. The diameters are kept: outer tube Ø50, stanchion Ø37.
- **Blocked sources.** The YouTube references need yt-dlp installed (owner approval required). AutoScout24 and 1000PS return 403, Road and Trials 429, and the Otomoto listing is gone (410).
- **Not yet reconstructed:**
  - handlebar sweep and rise;
  - cockpit and optics;
  - seats, the plastics between the seats, and the upper tail;
  - orange vents and panel boundaries;
  - the decal projection onto top surfaces.
- **No calibrated elevated cameras yet.** Elevated photos are reserved for evaluation only.
- **Render bug.** `comparison/ortho/uppertank-tank/tank-front.png` renders blank (camera framing), to be fixed.

`local/` (private photographs and pages) and `runtime/` (scratch builds, earlier drafts) are kept local and are excluded from SHA256SUMS.

## Contents of this repository copy
Text only: the source scripts, fitted data, registers, evaluation scores and qualification receipts. Left out, and kept on the owner's machine below `~/BergamoRide/assets/zontes-zt125-u-2024/stage16`:
- private reference photographs (`local/`);
- builds (`export/`, `studio/`, `runtime/`: .blend and .glb files);
- all rendered or photo-derived images.

`SHA256SUMS` is the manifest of the full local folder, including those files.
