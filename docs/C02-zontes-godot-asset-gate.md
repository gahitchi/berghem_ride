# Godot brake candidate admission fixture

Owner terminal reported the Sculta/Blender brake envelope generation pass at repo/output/zontes-brakes-01 on the Arch laptop. Detailed receipt and meshes are still needed to independently confirm the result. The initial cylinder toolchain receipt remains separate.

Use the existing project clone and output directory (no extra directories):

    cd "$HOME/BergamoRide/repo"
    godot --headless --path game --script res://qualify_zontes_brake_assets.gd -- "$PWD/output/zontes-brakes-01"

Godot 4.4 GLTFDocument supports runtime GLB import from bytes; reuse built-in MIT engine API rather than a new parser or importer. See https://docs.godotengine.org/en/4.4/classes/class_gltfdocument.html . Checks passed Blender receipt, matches SHA-256 on all four actual buffers, requires GLB header and embedded resources, checks exactly one plain visual mesh, metric AABB and centered Y-axis wheel geometry, and verifies rigid wheel parent transform. Receipt written alongside original qualification; existing receipt never intentionally overwritten. No native build needed for this script itself; project may log missing optional GDExtension if native library not built.

Khronos glTF-Validator (https://github.com/KhronosGroup/glTF-Validator) remains complementary full format-validation candidate; this gate is not a full validator, authentication check, or sandbox. Only use trusted local generated assets. No runtime scene changes or OEM fitment claim. Actual Godot execution pending. The 45 mm fixture mount offset is not an OEM measurement. New root policy in AGENTS.md applies to Codex and local tasks; normal system packages and global settings remain outside project root.
