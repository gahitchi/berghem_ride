# C05-A7 — Model-specific acoustic reference acquisition

A6b run 48981689289 passed. Dummy 44.1 kHz driver: actual generator ring capacity 2047 -> 4095 frames, steady underruns 103 -> 0 (recorded) and 312 -> 0 (three-stem spatial). Warmup skips 17 recorded, 0 spatial at larger setting; real device remains unverified. Recorded synthesis p95 1.934 -> 1.471 ms, spatial p95 2.023 -> 2.046 ms; runner variation means no isolated performance claim. Preserve current opt-in default, avoid further optimization without real device evidence.

## Source decisions
Storm/MIVV's Z.001.LXSB product page for 2021–2024 ZT125 U explicitly labels two listening clips: stock and Storm GP without dB-killer. Exact recording year and conditions unreported. The page lists stock 11 CV @ 8600 RPM, 9.6 Nm @ 7200 RPM, modified 11.6 CV @ 9200 RPM and 10 Nm @ 7400 RPM. These are published bench figures, not a new native torque map. See profile acoustic-references JSON. Stock is primary; modified deferred after MVP. Do not copy either recording into public repo. Site terms limit copying to personal noncommercial use and require written consent for other uses: https://www.stormexhausts.com/condizioni-duso/. No permission assumed, no download succeeded, no waveform inspected. Request original WAV, recording RPM/load/mic metadata, and explicit redistribution permission (prefer CC0 or CC BY 4.0, or other license consistent with game distribution) for stock and optional aftermarket. No contact sent.

## Build
Use existing WAV decoding/resampling and SciPy Welch spectral estimates. Analysis accepts explicitly supplied authorized WAV files and manually selected steady RPM windows, emits numeric order-energy ratios and SHA256 provenance only. No raw clip or resynthesized sample exported, no runtime changes. No blind inference of engine RPM or attempt to infer actual sound pressure from a compressed/normalized video. Quarter-window RMS spread and near-fundamental peak are diagnostics; constant speed/load and microphone position require human verification. Matched-window relative order differences are NOT a measured exhaust transfer function. Synthetic fixture checks 50 Hz firing fundamental and known 6.02 dB second harmonic differences, PCM loading and invalid windows.

Example window specification (illustrative, NOT Storm timestamps):
```json
[{"rpm":6000,"stock_start_s":1,"stock_end_s":3,"modified_start_s":1,"modified_end_s":3}]
```
After authorized files and genuine RPM markers are obtained:
```sh
python -m tools.c05_reference_analysis --stock /path/stock.wav --modified /path/modified.wav --windows /path/windows.json --reference-id storm-z001lxsb-stock --permission-note 'documented authorization' --output output/c05-reference/orders.json
```

Qualification: synthetic CI pending. Actual reference analysis and calibration remain blocked by missing accessible audio, RPM/load metadata and appropriate rights. No claims of authentic stock sound yet. No model or terrain changes.
