# C05-A6 — Acoustic performance and listening diagnostics

A5 workflow 48981225498 passed. No device or real acoustics qualified.

Reuse Godot AudioStreamWAV save_to_wav for matched offline listening files and existing AudioStreamGeneratorPlayback for scheduling checks. No extra dependency. Four modes (procedural/recorded, ordinary/spatial) render the identical 12-second scripted 60 Hz trajectory with a 24 kHz sample clock: idle, pull, closed-throttle deceleration, second acceleration with cockpit, engine cutoff. This is synthetic input, not a native ride. Measure render-only realtime factor, p95/max block time, peak/RMS, adjacent-sample step and pulse count. WAV encoding and disk I/O excluded from timing. Spatial WAVs are mono sums of the three pre-mixer stems, not binaural/3D device capture. No loudness matching or acoustic accuracy assertion. Benchmark timing is observational, not a hardware admission criterion.

Separate headless Dummy-driver scheduling smoke runs two 5-second modes with actual RideAudio.present, generator playback and a Camera3D. Reports submitted frames, buffer failures, underrun events and callback cost; verifies positive submission, pause and reset. No guarantee of real output or zero underruns; startup and steady-state skip counts are not separated. No native solver or model/terrain changes. Existing baseline default remains unchanged. CI artifacts contain WAVs and receipts; pending execution.

Next: evaluate measurements and listen to matched files before further acoustic changes. Obtain licensed stock Zontes recordings for source identification. Do not equate headless mixer qualification with real device or GPU/CPU frame-time performance on owner's laptop.
