# C05-A2 — Sample bank candidate

Reuse exact selected DSP functions from OpenMCM2's tools/freepack/make_sounds.py (2b9cae57bf07f68810819c2a43b0b676dbec7524), MIT at our option (LICENSE-MIT and README licence section). Vendored functions are unmodified; no commercial game assets, no full upstream downloader or engine model. The wrapper uses SciPy WAV input and polyphase resampling, and produces 16 mono 32 kHz loops with source and per-file SHA256 receipts. Engine cadence is four-stroke, one combustion per two revolutions. RPM points are engineering sample anchors, not verified limiter settings. The OpenMCM2 125cc preset is two-stroke and unsuitable.

Real sources inspected:
- https://freesound.org/people/richwise/sounds/361407/ CC0; Honda CRF250 with aftermarket Leo Vince exhaust, not stock Zontes. Original requires login; no download attempted.
- https://freesound.org/people/lmbubec/sounds/119455/ CC0; unidentified motorcycle idle, not sufficient for an RPM bank.
- https://bigsoundbank.com/quad-accelerations-s0712.html CC0; Joseph Sardin, quad accelerations, used by OpenMCM2 for four-stroke proxy cycles. Exact engine/cylinder type not established. CI attempts public WAV acquisition using upstream URL, records input digest on success. Never call this Zontes audio or true measured load/overrun.

The two banks are provisional gain/filter variations, not load-labelled recordings. Pitch extraction may select harmonics; actual source RPM and phase continuity need independent listening/analysis. Boundary jump is reported, not asserted click-free. No runtime use or existing audio change.

Qualification: separate fixture and proxy jobs; results pending. Fixture uses known 50 Hz waveform, verifies median period and output contract. No owner intervention requested. Next: listen to real bank and build optional RPM-interpolated playback; seek licensed stock Zontes recording before production admission.
