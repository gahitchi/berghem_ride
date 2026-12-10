# C02 — BR-01 bounded road inspection preview

The first road scene candidate is a 200 m projected chainage interval at the entrance of the ordered Viale delle Mura path, with a 10 m search buffer. These are engineering preview defaults, not user-defined route endpoints or road-width estimates. CLI can change the start, length (1–500 m) and buffer (5–40 m). Uses the existing exact source topology, no-ballpark horizontal transform, pinned DBGT member, whole AC_VEI polygon selection and existing constrained triangulation. No artificial surface, clipping, guessing elevations or skipping rejected parts. A larger polygon remains intact even if it extends beyond the preview window. The preview is not a continuous road guarantee: raw horizontal coverage and exact boundary diagnostics are recorded, not silently turned into physical connectivity. Reject unresolved overlaps or failed assembly. Do not mix with terrain or infer road level, friction or geographical accuracy.

Example after existing source acquisition:
```sh
python3 -m geo.br01_preview --named cache/san-vigilio/streets.json --junction cache/route-topology/junction.json --dbgt-archive cache/dbgt-probe/bergamo-dbgt.zip --output output/mura-preview
godot --path game res://ambient_viewer.tscn -- "$PWD/output/mura-preview/collection"
```
The second command is valid only if collection_available=true in preview-receipt.json. Diagnostic collection shares original canonical mesh and per-part source manifests with the native collection viewer. Generated geometry stays local, not uploaded or distributed until rights review. Android ambient use remains secondary; no device work or production riding yet.

The independent real-road workflow runs the preview and full corridor compilation even if the preview fails, provided source acquisition succeeded. Upload receipts only. Synthetic window self-test checks corner-preserving chainage and rejects out-of-domain inputs. Real data, seam and assembly outcomes remain pending. This change triggers fresh CI on the accumulated candidate, including the interactive scene gate; the previous qualified 22cef2d binary remains available. No local execution or actual geographical reconstruction success claimed.
