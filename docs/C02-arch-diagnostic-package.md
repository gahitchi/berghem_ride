# C02 — Relocatable Arch Linux diagnostic candidate

Reuse the C01 packaging pattern and existing C02 CI outputs to avoid compiling Jolt and godot-cpp on the primary laptop. New package step is gated on successful runtime vehicle and bridge parity checks, validates receipt/mesh/executable digests and pinned dependency checkout, archives project/dependency corresponding source and original notices separately, and runs an independently relocated headless parity check before uploading. The standalone job remains separately required for full C02 qualification; packaging is not a full workflow admission. Godot itself is not bundled. The target binary is Linux x86-64 built on CI Ubuntu, not an Arch-specific build; local ABI and GPU testing still required.

After a successful package-producing workflow, download c02-linux-x86_64-diagnostic and keep c02-corresponding-source alongside it if redistributing. Unzip the Actions artifact, verify its outer archive checksum, and extract to a fresh directory:
```sh
sha256sum -c SHA256SUMS
mkdir -p bergamoride-c02
tar -xzf bergamoride-c02-linux-x86_64.tar.gz -C bergamoride-c02
cd bergamoride-c02
BR_GODOT_BIN=/absolute/path/to/Godot_v4.4.1-stable_linux.x86_64 bash launch.sh --headless
BR_GODOT_BIN=/absolute/path/to/Godot_v4.4.1-stable_linux.x86_64 bash launch.sh --assisted
```
If using system Godot, it must report 4.4.1.stable. Use the official Godot 4.4.1 release and verify its published SHA512 before execution. No automatic download, package-manager action, GPU driver change or build. --raw omits lean impulses; --multibody selects the existing detailed rig. All modes validate checksums and run local headless parity before launching. Graphical modes begin paused at 8 m/s, neutral, clutch disengaged, so the first test is rolling rather than an unqualified standstill launch. Use P, then steer gently, brake, shift only disengaged, R reset, F3 timing receipt. Progressive clutch off by default. Local run receipts retain host, Godot, dependency and parity information; the separate graphical F3 JSON is saved by Godot in user://. No graphical exit is a riding pass. Android unaffected.

At authoring, commit 8476480's standalone and native vehicle trace steps passed in CI; Godot build still running. This packaging change is prepared without triggering another overlapping CI build. It has not been built, relocated, or tested yet. No package is available from the earlier workflow, which did not include this step. Future CI must qualify this exact change before using the package.
