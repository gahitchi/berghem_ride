# C05 parallel acoustic development — reuse first

Terrain development remains on c02/metric-world-foundation. This branch is an independent candidate, not an accepted production revision.

## Decisions and design

Milestone's public RIDE 5 engineering description identifies independently positioned exhaust/engine microphones, processed and interpolated audio tied to physical state, suspension, chain force and engine braking, and tyre deformation and wear. Reuse the methodology, not proprietary recordings or binaries:
https://ride5.ridevideogame.com/ride-5-and-the-importance-of-physics-in-turning-numbers-into-emotions/

GP Bikes advertises CSV telemetry; PiBoSo exposes documented output interfaces for MX Bikes. Compare equivalent bikes, maneuvers and units when user-authorized data exists. Do not equate another game's results with physical Zontes measurements:
https://store.steampowered.com/app/848050/GP_Bikes/
https://forum.mx-bikes.com/index.php?topic=96.0

Existing C02 upstream acquisition already covers Jolt, TUM and Chrono. Preserve the single physics force owner. No changes to physics or terrain in this branch.

## Build

Engine Simulator's circular-history FIR (include/convolution_filter.h and src/convolution_filter.cpp) is adapted to GDScript in game/exhaust_response.gd, pinned upstream at 85f7c3b959a908ed5232ede4f1a4ac7eafe6b630. Full MIT copyright/license retained under third_party/engine-sim/LICENSE. The port replaces manual allocation with packed arrays, adds bounded configuration and default bypass. Only combustion is filtered; the current RPM/load, mechanical, starter, wind, tyre and fan layers retain their existing signal ownership. Response taps must be supplied at 24 kHz. Max 128 taps is a bounded short-filter candidate, not a long reverberation engine. No upstream or commercial recordings are imported. No impulse response has been identified for the real stock Zontes; default identity keeps the existing sound unchanged.

Also identified ATG-Simulator/VehicleNoiseSynthesizer (MIT, 4241caca5a18be0d47f0b8586df93b1b42d7020d) as a candidate for sample-bank playback and RPM blending, but Unity-specific code and audio asset licenses require further audit before porting. No source or samples from that project are imported.

## Qualification

Separate workflow verifies the official Godot 4.4.1 archive checksum, creates an isolated minimal project, checks baseline synthesis and the FIR impulse/sequence response, invalid input handling, history reset and finite audio. Actual CI and device playback are not yet verified. No acoustic calibration or production admission. Next: acquire appropriately licensed, motorcycle-specific recordings or measured response, compare spectrum and load response; benchmark block cost and underruns; choose a measured filter or RPM/load sample bank based on evidence. Do not import game audio without permission.
