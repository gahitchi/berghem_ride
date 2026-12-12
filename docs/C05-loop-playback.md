# C05-A3 — Opt-in recording bank playback

A2 workflow 48980381525 passed both jobs: 465 real-recording-derived cycles, 144 synthetic fixture cycles, 16 loops each. Quad recording remains a proxy, not verified single-cylinder stock Zontes audio.

Reuse OpenMCM2 sound.rs blend() (MIT, commit 2b9cae57bf07f68810819c2a43b0b676dbec7524) logarithmic RPM spacing and middle-40% equal-power crossfade. Adapted for existing 24 kHz Godot generator using 32 kHz source banks, a shared combustion-cycle clock (RPM/120), linear interpolation and gain mixing by native throttle request (not actual measured engine load). Reuse original generator and retain starter/mechanical/fan/wind/road layers. Recorded proxy replaces only procedural exhaust; no double convolution. No change to native physics or terrain.

Runtime opt-in: set BR_AUDIO_LOOP_BANK to absolute directory containing generated bank.json and WAV files. Load once at startup, verify digest, canonical PCM16 mono header, size, anchors and source schedule. Invalid bank falls back to original audio. Default unchanged. Reset rewinds cycle clock and retains loaded bank. No assets bundled or production admission. The checks are integrity and format checks, not independent licensing verification. Loop phase jitter may create interference and linear interpolation is not bandlimited; pitch outside anchors is provisional, no device/performance or listening validation.

CI uses exact A2 artifact run, tests both banks plus old synthesis/filter contracts. CI results pending. Next: listen, measure CPU cost/underruns and obtain model-specific source recordings. No owner testing required yet.
