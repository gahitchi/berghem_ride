# C05-A6b — Generator headroom and measured synthesis cost

A6 run 48981465593 passed contract and WAV output tests, but Dummy scheduling recorded 130 skip events (one stream) and 390 (three streams) in five seconds. 0 push failures. 110538/112585 submitted frames. A6 p95 milliseconds / 400-sample block: procedural .692, recorded 1.934, procedural spatial .814, recorded spatial 2.023. Realtime factors .0403/.0991/.0451/.1047. This is CI CPU synthesis only.

Inspected Godot 4.4.1 sources:
- https://github.com/godotengine/godot/blob/4.4.1-stable/servers/audio/audio_driver_dummy.h (4096 output-frame burst)
- https://github.com/godotengine/godot/blob/4.4.1-stable/servers/audio/effects/audio_stream_generator.cpp (ring size rounded with nearest_shift, skip counter increments per undersupplied mix request)
- https://github.com/godotengine/godot/blob/4.4.1-stable/servers/audio/audio_stream.h (128-frame resample blocks)

At 48 kHz, a 4096-frame burst spans 85.3 ms / 2048 source frames at 24 kHz. A nominal 65 ms ring can underflow even if average synthesis throughput is sufficient. This is a plausible explanation; comparative test is required. Increase experimental buffer to .13 seconds and allow bounded BR_AUDIO_BUFFER_SECONDS override (.03–.25); retain .065 for ordinary procedural mode. Actual ring capacity is reported, not assumed equal to requested duration. Larger buffer can increase interaction latency; no physical latency measured. All stems share setting. Skip unused harmonic calculation when a recording bank is selected, preserving procedural output and crank clock.

Run controlled 65/130 ms comparisons in both recorded modes, 5 seconds each, first second warmup reported separately. Require positive sustained submission, no push failures, pause/reset and zero steady-state skips in both larger-buffer modes. Compare original underrun counts; actual device and full scene not verified. Benchmarks and artifacts remain diagnostic. No native physics or model changes.
