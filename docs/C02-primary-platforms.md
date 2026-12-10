# Platform decision — Arch Linux primary, Android secondary

Supersedes equal-primary designation in commit 0142a31. Arch Linux x86-64 is the primary gameplay and performance qualification target (1080p/60 FPS on the established laptop). Android arm64-v8a is secondary: initial role is ambient/environment testing, visual inspection and resource/performance observations, not motorcycle gameplay release. Windows and iOS remain secondary and not scheduled. Android full riding, controller/touch gameplay UI and 30/60 FPS game targets are deferred. No need for desktop development to wait for Android parity.

Retain the existing pinned shared C++ dependencies, Android cross-build script, separate ABI library directory and Godot mobile renderer configuration. These are unqualified paths; an APK, export templates, loader/page-size verification, actual phone testing and corresponding-source packaging remain pending. No new Android native dependency or physics fork. Canonical 1:1 geography remains shared. Desktop input and 240 Hz physics remain unchanged; progressive clutch off by default.

## Ambient diagnostics

New game/ambient_viewer.tscn reuses the native same-source collection loader, checksum/manifest validation and presentation geometry. No motorcycle, native riding tick, or rideability claim. Automatic 60-second nominal camera orbit, pause/resume, touch-capable Godot buttons, desktop mouse collision provenance inherited from collection viewer. Uses supplied same-source diagnostic collection, not a fused city. No real-world sensor capture, traffic, weather, audio, lighting cycle or terrain streaming is introduced here. Existing collection viewer behavior unchanged unless ambient_mode is enabled.

Arch example (unexecuted):
```sh
godot --path game res://ambient_viewer.tscn -- /absolute/path/to/diagnostic-collection
```
For a future Android diagnostic export, package the collection under res://ambient-collection with its nonresource manifest/mesh files explicitly included, and use ambient_viewer.tscn as the main scene of that export (do not change desktop default). No preset or APK has been generated. This mode still requires native BRDiagnosticCollection on Android. No personal location or phone sensors are read.

## Shared measurements

game/diagnostic_metrics.gd records a bounded 240-sample window of monotonic frame callback intervals and separate rig native batch and snapshot durations; p50/p95/max, total accepted batches and ticks, Godot static memory counter, last render draw/primitive counters. Not GPU timing, process RSS, thermal measurement or long-run frame qualification. Ambient receipt additionally records manifest text hash, part count, viewport and orbit state; Save receipt writes user:// JSON. Rig F3 writes a separate timing receipt. Paused/unfocused rig frames and background ambient frames are excluded by resetting the interval origin; results depend on actual run, and the diagnostic overlay adds overhead. No frame interpolation or rendering quality tuning in this pass.

Existing tools/compare_physics.py remains the desktop synthetic numerical comparison framework; TUM reference separate. Next focus: desktop build and qualification, then playable upstream backend and environment integration. Android ambient export/device smoke can follow independently. No compilation, CI, export or execution in this pass.
