# C05-A8 — Independent harmonic reconstruction

A7 reference analysis passed in run 48981971151. Target documentary source is the existing owner-supplied Italian manual profile (52 mm bore, 58.7 mm stroke, 125 cc nominal, 12.5:1 compression, four-stroke single cylinder). Derived displacement is 124.66 cc; these values establish engine architecture, not exhaust spectral response. Storm Z.001.LXSB lists stock and modified clips but no measured RPM timeline, microphone or load metadata. Also located MIVV X-M1 product and bench test https://www.youtube.com/watch?v=VUnneuaHYBQ. No clips acquired or listened to in this pass. No manufacturer outreach required. No claim of source clearance.

Fit only numeric normalized engine-order evidence from A7. Reuse NumPy inverse real FFT to construct 256-point analytic phase wavetable per RPM; no reference PCM, original phase, or copyrighted audio bundled. Require multiple qualifying steady anchors, reject low order energy/unstable amplitude and mismatched fundamental, median repeat windows in power domain. Clamp extreme ratios and normalize coefficient sum to existing synthesis gain budget. This is a relative tonal candidate, not SPL, transfer function, load response, or complete engine sound. Do not mix load/mic configurations. Linear interpolation across tables, common native crank clock, no per-sample harmonic loop. Default remains existing procedural path, recording bank has precedence. Set BR_AUDIO_HARMONIC_PROFILE to the absolute JSON path to opt in. Profile load transactional and bounded, reset preserves profile. Experimental buffer configuration reused.

Example (authorized numeric A7 report, not yet available):
python -m tools.c05_fit_harmonic_profile --report output/c05-reference/orders.json --output output/c05-reference/profile.json

Fixture:
python -m tools.c05_fit_harmonic_profile --self-test --output output/c05-reference/fixture.json

CI checks synthetic known harmonic ratios and Godot runtime interpolation/cadence/lifecycle. Fixture is deliberately not a stock Zontes profile. Actual acoustic calibration remains blocked until measurable model-specific reference windows are available. No engine geometry, valve timing, pipe length, load or phase guessed from marketing pages. No changes to native physics or model.
