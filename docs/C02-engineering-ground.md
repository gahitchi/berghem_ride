# C02.4 — Synthetic mechanical development ground
Implementation only, testing deferred. Generate with python3 -m geo.engineering_ground --output output/engineering-ground (requires only stdlib). The output can subsequently be opened in the C02 diagnostic viewer. No generation or execution performed in this pass.
 
## Geometry
Nine separate stations: 120 x 12 m flat straight; flat annulus 25 m nominal center radius, 8 m width, 256 angular segments; 5/10/15% grades each with 40 m constant incline and 10 m entry/exit; 10 degree banked 60 x 8 m straight; 60 x 8 m split strip (two 4 m zones); 100 mm vertical step with 10 m raised top; 80 mm raised cosine bump over 2 m, 40 segments. These are engineering choices, not measured Zontes or Bergamo dimensions. Stations have local spawn reference and bounding box; no connecting road, no hidden floor. The spawn reference is a ground point, not a chassis or wheel center. Do not drive across gaps.
 
## Format extension
BRMESH01 signature unchanged; header version=2 allows arbitrary nondegenerate triangle orientations including vertical faces. Both Python and native decoders accept v1 and v2, diagnostic admission=0 only. V1 retains upward-only and material=0. V2 permits materials 0 (unknown), 1 and 2 (synthetic tags); no actual friction assigned, no production classification. Source keys identify synthetic zones. Native Jolt still uses zero body friction for diagnostic raycasts, and its per-triangle metadata maps back to canonical material/source keys; split grip is not functional yet. Explicit curb face normals face approach/departure respectively. The course is not a solid enclosed volume, and two-sided contact behavior must be qualified before physical use. Smoothed visual normals may differ from physical face normals. Format changes require regression qualification when testing resumes.
 
## Next building work
Initial mechanical rig with a dynamic native collision world; reuse canonical static mesh creation and source data. Provide explicit stand or initial motion, no artificial balance. Synthetic mechanical parameter set only, separate from Zontes admission. No real tire/contact calibration or gameplay until later.
