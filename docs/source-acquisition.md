# C01 source acquisition
The source catalogue records provider metadata, not downloaded or validated data.
1. Download the municipal DTM archive from https://www.dati.lombardia.it/d/j5ii-5h6k.
2. Select Comuni / Bergamo in the regional DBGT download portal recorded in data/catalog/bergamo.json. Avoid the province ZIP.
3. Save archives outside version control under cache/. Use `python3 -m geo.archive cache/<archive>.zip` to enumerate members and record the archive SHA-256. Extract only a selected member using `--member '<exact name>' --output cache/<file> --max-bytes <approved budget>`.
4. Inspect the provider documentation, CRS, vertical reference and rights. Do not populate missing manifest fields by guesswork. Preserve archive and member hashes; retain attribution. For an admitted metric raster tile use `python3 -m geo.terrain <manifest.json> <raster.tif>`.
5. Do not claim real-world accuracy from metadata alone. A 2013 1 m DTM is not a survey of 2026 curbs or road camber. The DBGT reports RDN2008 / UTM zone 32N; verify actual downloaded layer CRS before transforming. Municipal dataset dates are to be inspected.
Motorcycle observations are separated from the runnable configuration in profiles/bikes/zontes-zt125-u-2024-evidence.json. Do not merge UK U1 specifications into the Italian target without identity evidence. Direct dataset downloads were blocked by execution-environment DNS; no source bytes or measured geometry are admitted yet.
