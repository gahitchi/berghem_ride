# C01 exit checklist
Status: foundation implemented; review and target runtime smoke outstanding.
## Evidence-backed gates
- [x] C++20 standalone native runtime and pinned Jolt/godot-cpp commits.
- [x] Native headless fixture and scene mirror, actual snapshot parity (48272911860).
- [x] Source feasibility: real official DTM and DBGT archives acquired, hashes, schemas, lossless DTM and overlap verification. Road and district feasibility established.
- [x] Zontes evidence catalog and explicit unknown-parameter admission gate.
- [x] Linux CI and machine-readable receipts. Latest fully completed native runtime evidence is 48272911860; latest geographical suite evidence is 48274080424 (geography job).
- [ ] Target Arch Linux smoke: actual graphical launch and native parity on laptop.
- [ ] Review remaining source/license/accuracy uncertainties and C02 design; no production geometry or calibrated bike admitted.
- [ ] All mandatory jobs green at final C01 revision and user review before merge to main.
## Preferred target smoke: CI-built diagnostic
Once the runtime workflow completes successfully, download the diagnostic and corresponding-source artifacts from that same run. Extract the artifact ZIP, verify its SHA256SUMS with sha256sum -c SHA256SUMS, and extract the enclosed tar.gz into a new directory. Run bash qualify-package.sh --graphical from that directory with a separately installed official Godot 4.4.1 binary (BR_GODOT_BIN if needed). No C++ compilation required. The package checks every staged file checksum, platform, Godot version and dynamic libraries, re-runs native fixture and both Godot headless qualifications, then requests graphical observation. CI also tests a freshly relocated copy. It is not a game release, does not include Godot itself, and Linux distribution ABI compatibility is not guaranteed until tested on the target. On incompatibility use the local source build below. The source artifact includes exact repository and pinned dependency archives plus notices; CI artifact availability is temporary, so preserve both archives if redistributing the diagnostic. Checksums check integrity, not a separately authenticated signature.

## Target smoke (from repository root, current C01 branch)
Recommended: `bash tools/qualify-c01.sh --graphical` (set `BR_GODOT_BIN=/absolute/path/to/Godot_v4.4.1-stable_linux.x86_64` if needed). The script checks tracked-tree cleanliness, exact stable version, conservative new-build disk preflight, captures command logs and exit code in a unique receipt directory, and requests explicit observation of the graphical fixture. No sudo or deletion. CI checks the Godot release archive against the official same-release SHA512-SUMS.txt; this is release integrity verification, not an independently pinned digest. Automatic callback qualification tests 180 callbacks/720 native ticks in addition to manual parity.

Manual equivalent:
Use installed CMake, Ninja, C++20 compiler and Godot 4.4.1 (matching candidate). Ensure adequate free disk before building. Do not overwrite or delete unrelated files. Native dependencies download on first configure.
```sh
cmake -S . -B build-c01 -G Ninja -DCMAKE_BUILD_TYPE=Release -DBR_GODOT=ON
cmake --build build-c01 --parallel 2
ctest --test-dir build-c01 --output-on-failure
mkdir -p receipts/c01-local
./build-c01/br_fixture_trace > receipts/c01-local/native.json
godot --version
godot --headless --path game --editor --import
set -o pipefail
godot --headless --path game --script res://qualify.gd | tee receipts/c01-local/godot.log
python3 -m geo.runtime_parity receipts/c01-local/native.json receipts/c01-local/godot.log --output receipts/c01-local/parity.json
git rev-parse HEAD > receipts/c01-local/commit.txt
godot --path game
```
Observe orange sphere dropping and resting on the floor; close window normally. Report actual display result, errors, driver/device and commit. Headless checks do not prove GPU rendering or target gameplay FPS. If Godot command points to another version, use the matching 4.4.1 binary rather than changing the candidate silently.
## Deferred production gates
Source-specific CRS/vertical datum; independent survey accuracy; route endpoints and current roadworks, complete road identity, widths, crossfall, surface materials, collision generation; motorcycle parameter calibration and actual dynamics. The optional cadastre endpoint remains failed; do not mask it or substitute its attributes as geometry. C02 design must preserve BR-01 and full Citta Alta scope. One branch per milestone remains mandatory.
