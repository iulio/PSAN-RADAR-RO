# National UAT map data

`uat_vulnerability_national.geojson` contains one feature for each of the
3,181 Romanian level-2 administrative units in INS SIRUTA 2025. Rebuild it
from the repository root with:

```powershell
.\.venv\Scripts\python.exe backend\scripts\build_national_uat_data.py
```

The builder uses:

- [INS SIRUTA 2025](https://data.gov.ro/dataset/06950cb3-41b7-48b8-91bb-4a329786d178), licensed CC BY 4.0, for official integer SIRUTA identifiers, UAT names, and counties.
- [ANCPI administrative-unit boundaries, 7 July 2016](https://data.gov.ro/dataset/0af972b1-bc90-446a-ace6-9d8d5a6625b8), licensed OGL-ROU-1.0, for geometry. This vintage is older than the SIRUTA register and should not be described as a current boundary survey.

The ANCPI release has six separate București sector polygons. The builder
validates those six records and dissolves them into the single București UAT
with SIRUTA `179132`. It fails if the result does not have exactly 3,181
unique SIRUTA features. Geometry is topology-preserving simplified at
`0.001` degrees.

Only the existing regional vulnerability assessments are carried forward,
joined by normalized UAT and county names. Those 740 modeled records are
marked `ESTIMATED`; the single existing field-verified record is marked
`GROUND_VERIFIED`. The other 2,440 UATs have `UNAVAILABLE` status and null
assessment indicators. The builder does not create modeled values for them.
The existing regional file remains unchanged and is used as the assessment
input for reproducibility.

The stored national dataset is larger than the web response budget. The API
serves it as county-sized GeoJSON chunks at
`/api/v1/radar/geojson?county=<county>`; the county manifest is available at
`/api/v1/radar/geojson/counties`. Every chunk is measured and capped at 4 MiB.
Indicator-driven dossier, grant, engineering, permitting, dispatch, and CSR
workflows return HTTP 409 for UATs whose assessment indicators are unavailable.
