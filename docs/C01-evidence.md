# C01 evidence at 22e1c63
Verified CI runs:
- Native and geography: https://github.com/gahitchi/berghem_ride/actions/runs/48247263061
- Municipal DTM: https://github.com/gahitchi/berghem_ride/actions/runs/48247263132
- 46 Python tests, four compiler configurations, native CTest 3/3, real Godot extension invocation.
- Sphere/floor fixture 120/240/480 Hz freefall y after 0.25 s: 1.68322/1.68833/1.69088; resting y: 0.493757/0.5/0.5. Godot 720 ticks, rest y 0.499999970197678. Not motorcycle validation.
- DTM archive SHA-256 6ff0d37eb80582a32f3fe0b51ec404f114cdcd76e6d94a5b2868332a0b72f291; 19 ASC tiles, 40,535,755 valid and 7,928,802 NoData samples (including overlaps), source range 204.945 to 628.807, common one-unit grid.
- Source bounds [548187.5,5055968.5,555575.5,5064444.5].
- CRS and height datum are not independently established. Overlap comparison is required before selecting a merge policy. No world mesh, road geometry, bike calibration or gameplay verified.
- DBGT municipal acquisition still open; use official municipal selector rather than province ZIP.
