# Stage 17 deferred / open register (ZT125-U)
Status keys: OPEN (blocks acceptance), DEFERRED (refinement), PROVISIONAL (value without published figure).
Latest validation receipt: receipts/assembly-validation-20261211-m12.json (candidate runtime/work/m12.blend).

## Mechanical acceptance (directive 2026-12-11)
| id | status | item | evidence / next step |
|---|---|---|---|
| M-01 | OPEN | Radiator core crossed by the F58 downtube (y -1.05..-1.005, z .56-.73) and front mudguard reaches radiator grille at 100 mm fork travel | radiator position unsupported; rebuild cooling mount from F82/F83 (lower bracket on downtube flat bracket, upper on head-tube lugs), then re-run fork sweep (need >= 120 mm PROVISIONAL) |
| M-02 | OPEN | Engine hidden rear envelope overlaps measured pivot shaft / cross tube (crankcase split casting y -.58..-.56) and rails/plates (|x| .11-.135, y -.62..-.58) | pivot measured (F73 nut, views 1/19); engine rear-lower lugs + crankcase rear must end ahead of y -.59; engine-mount batch (F64) |
| M-03 | OPEN | 274 unexpected intersections. By assembly pair: bodywork-frame 24, rear wheel-swingarm 18 (caliper bridge through disc), fork lower-upper 13 (telescoping, to declare), fork lower-front wheel 12, cooling-frame 9, engine-frame 9, final drive-swingarm 7 (chain over arm top / guard), seat foam-frame 5, tail-frame 7 | classify lap joints/telescoping as declared; fix caliper radial position; seat foam underside vs hoops |
| M-04 | OPEN | Shift linkage (F78/F79: clamp rocker, rod with rod-ends) and rear-brake linkage not modelled | linkage batch |
| M-05 | OPEN | Cables/harness/hydraulic lines only as Stage 16 stubs; excluded from motion checks as flexible | routing batch |
| M-06 | PROVISIONAL | Steering lock 35 deg requirement (model free to +-37.5 deg); fork travel 120 mm; sprocket 14/43T (from model ODs); stem od 26 mm | find workshop data |
| M-07 | DEFERRED | Chain modelled taut; photo shows 25-35 mm lower-run sag; 134 links at 12.63 mm (pitch stretched 0.55 % to close loop) | sag curve when chain length known |
| M-08 | DEFERRED | Countershaft centre derived from guard fixings (+-15 mm) | locate sprocket nut in a cover-off photo |
| M-09 | DEFERRED | Shock eye-to-eye 333.6 mm after swingarm re-pose (+12.1 mm vs Stage 16); spring stretched 6 % | OEM shock length (F46) |
| M-10 | DEFERRED | F58 head-tube length (diagram 180-197 mm) disagrees with photo clamps (127 mm used) | perspective of diagram head region |
| M-11 | DEFERRED | Lower rail upper path (bend -> plate) partly provisional; last segment from photo member | more side-view picks with bodywork-off reference |
| M-12 | DEFERRED | Photo IoU m12 vs b5: mean +0.65e-3; rear three-quarter views 5/15/24 down 1.6-3.3e-3 | attribute (chain density vs swingarm re-pose) |
| M-13 | DEFERRED | Handlebar: rebuilt parametric (28.6/22.2 taper) through photo-fitted grip/perch axes; risers rebuilt with clamp rings + F35 dampers. Bar bend between x .10 and .23 is interpolated; earlier ranking showed front-view bar region excess (cable loops) | bar rise/pullback from front views 28-31 |

## Earlier Stage 17 items (carried)
- LCD fore-aft: side-top vs front-profile disagree ~10 mm (LCD tilt?).
- Fork upper residual -8/-9 mm at z .63-.68; rake 24.7 deg provisional.
- EICMA body heights unreliable (paddock stands).
- Wheel spoke edges 1-2 px, disc-hole offsets.
- Passenger peg offset search (fit/passenger-peg-search.json) not applied: attachment concern.
- Plate holder width provisional; L/R side views disagree 4-5 mm in z.
- Mirror -10 mm height failure (see memory/RESUME).
