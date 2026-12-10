# Godot brake candidate admission fixture

Owner terminal reported the Sculta/Blender brake envelope generation pass at repo/output/zontes-brakes-01 on the Arch laptop. Detailed receipt and meshes are still needed to independently confirm the result. The initial cylinder toolchain receipt remains separate.

Use the existing project clone and output directory (no extra directories):

    cd "$HOME/BergamoRide/repo"
    godot --headless --path game --script res://qualify_zontes_brake_assets.gd -- "$PWD/output/zontes-brakes-01"

Godot 4.4 GLTFDocument supports runtime GLB import from bytes; reuse built-in MIT engine API rather than a new parser or importer. See https://docs.godotengine.org/en/4.4/classes/class_gltfdocument.html . Checks passed Blender receipt, matches SHA-256 on all four actual buffers, requires GLB header and embedded resources, checks exactly one plain visual mesh, metric AABB and centered Y-axis wheel geometry, and verifies rigid wheel parent transform. Receipt written alongside original qualification; existing receipt never intentionally overwritten. No native build needed for this script itself; project may log missing optional GDExtension if native library not built.

Khronos glTF-Validator (https://github.com/KhronosGroup/glTF-Validator) remains complementary full format-validation candidate; this gate is not a full validator, authentication check, or sandbox. Only use trusted local generated assets. No runtime scene changes or OEM fitment claim. Owner terminal reported GODOT_BRAKE_ASSETS pass using verified 4.4.1.stable.official.49a5bc7b6 on 2026-12-10; detailed JSON and GLBs not yet independently reviewed. The 45 mm fixture mount offset is not an OEM measurement. New root policy in AGENTS.md applies to Codex and local tasks; normal system packages and global settings remain outside project root.

## Preview integration

The shared importer is reused by both qualification and the optional candidate viewer. Append --brake-assets=/absolute/path/to/output/zontes-brakes-01 to the existing road-preview and powertrain-candidate launch flags. Both receipts must match and the original GLBs are rehashed and rechecked at load; no flag means unchanged procedural discs. Explicit requested invalid assets fail rather than silently falling back. Only the rotating visual rotor is replaced; offsets, hubs, spokes and calipers remain provisional. No force or physics changes. New integration not yet executed.

Run the independent visual integration fixture using the pinned binary:

    "$HOME/BergamoRide/toolchain/Godot_v4.4.1-stable_linux.x86_64" --headless --path game --script res://qualify_zontes_brake_preview.gd -- "$PWD/output/zontes-brakes-01"

No new directories or assets are created. The fixture checks actual BikeVisual mounting and procedural default without native physics.

## Presentation compile regression

Owner run on 1a8c5cf failed before geometry attachment: zontes_lcd.gd:260 inferred a type from Variant-valued dictionary lookups. Explicit bool predicates and a typed local fix that source error, leaving warning conditions unchanged for boolean inputs. Other dependent scripts reviewed for the same inference pattern. No new asset generation needed. Use the pinned-engine presentation runner from the existing checkout:

    python3 tools/qualify_zontes_presentation.py output/zontes-brakes-01

It checks parsing of the LCD, visual and viewer dependency trees, runs warnings and preview fixtures only after clean parses, and rejects engine errors even if exit code is zero. It retains a fresh timestamped receipt inside the existing output directory. New runner and corrected GDScript not yet executed on owner hardware. No new dependencies or physics changes.
