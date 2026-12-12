# C05-A11 — Video sound-test evidence

A10 acoustic run 48985058015 and reference-analysis run 48985057982 passed. Extended 60-second procedural previews generated; no Zontes calibration.

User explicitly approves videos containing sound tests as evidence. Prioritize:
1. MONTES, ZONTES U125 LCD 2023 SOUND (2023-06-12), https://www.youtube.com/watch?v=KPsbnaZ1Cm4 — uploader explicitly describes original exhaust. LCD family is relevant, not independently verified 2024 hardware.
2. POV - Zontes U125 - Exploring Country Roads 1 (2023-07-04), https://www.youtube.com/watch?v=FxE8IqX4tR4 — uploader states stock exhaust and GoPro microphone. Road-load comparison, wind/mic effects unknown.
3. Storm manufacturer stock sound player, https://www.stormexhausts.com/prodotti/74-z-001-lxsb-zontes-zt-125-u-2021/ — target fitment range 2021–24.
4. RAW POV BlackWidow ride (2023-03-15), https://www.youtube.com/watch?v=r-c7ETHaDv0 — explicitly tuned ECU, intake, exhaust; exclude from stock fit.

No video audio or actual tachometer frames accessible in this turn. No invented timestamps, load labels or spectral measurements. Public listening references are not automatically licensed game assets. No manufacturer correspondence.

Reuse FFmpeg to decode timestamped local audio/video windows directly into the existing SciPy Welch analyzer, with 1–30 s bounds, incomplete-window rejection, file SHA256 streaming, original timestamps, and no persistent extracted media. Existing WAV mode unchanged. The output remains compatible with A8's independent harmonic fitter. Synthetic MKV fixture verifies known 50 Hz/100 Hz order ratio and rejects a window extending beyond media length. CI pending.

Example only (times and RPM must be measured from actual source, not these illustrative values):
```json
[{"rpm":6000,"stock_start_s":1,"stock_end_s":3}]
```
```sh
python -m tools.c05_reference_analysis --media --stock /path/authorized-stock-video.mp4 --windows /path/observed-rpm-windows.json --reference-id montes-u125-lcd-2023-stock --permission-note 'documented permitted analysis basis' --output output/c05-reference/orders.json
python -m tools.c05_fit_harmonic_profile --report output/c05-reference/orders.json --output output/c05-reference/profile.json
```
Need at least two qualifying distinct RPM anchors for fitting. Do not mix mic placement, load or modified exhaust data with stock. Actual stock media acquisition remains blocker. No native, terrain or model changes.
