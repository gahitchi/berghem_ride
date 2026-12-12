# C05-A12 — Steady RPM candidates from sound tests

A11 reference-analysis run 48985442188 passed WAV and local-video contracts. Primary sources reconfirmed 2026-12-12: MONTES LCD 2023 stock exhaust (https://www.youtube.com/watch?v=KPsbnaZ1Cm4), Storm Z.001.LXSB factory/modified sound players (https://www.stormexhausts.com/prodotti/74-z-001-lxsb-zontes-zt-125-u-2021/). Web representation does not expose playable bytes; direct HTTPS in assistant environment fails DNS. No stock waveform acquired. No substitute donor, outreach, or automated remote acquisition.

Existing OpenMCM2 f0_frames autocorrelation reused with 0.4 s windows; four-stroke single-cylinder RPM = 120 times candidate firing frequency. Screen two-second windows for stable periodicity, adequate level, Welch order energy and fundamental consistency. Report possible half/double RPM and mark every estimate review-required. Multiple orders do not establish true RPM; tonal noise, crank harmonics and octave errors remain. No automatic fit or calibration admission. Tests known 6000 RPM fixture, silence, chirp rejection. CI pending.

Example for an authorized local stock video/audio file (not bundled):
python -m tools.c05_propose_rpm_windows --media /path/reference.mp4 --start 0 --seconds 60 --output output/c05-reference/rpm-proposals.json

Inspect proposals against visible tachometer or known operating conditions. Convert only reviewed estimates to A11 windows format (rpm, stock_start_s, stock_end_s), record uncertainty and permission basis. No raw clip output. No physics/terrain/model change. Actual calibration remains blocked until media access; avoid adding more audio systems without measurements.
