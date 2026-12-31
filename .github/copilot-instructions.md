# PSAN-RADAR-RO System Directives

- **Domain**: Spatial decision-support platform for Romanian rural poverty & infrastructure deficits (EWB Romania).
- **Core Entities**: 3,181 UATs (Territorial Administrative Units) keyed on official `SIRUTA` integer codes.
- **Backend**: Python 3.11+, FastAPI, GeoPandas, Shapely, Pydantic v2. Use GZipMiddleware for geo payloads.
- **Frontend**: React 18+, Vite, MapLibre GL JS, Tailwind CSS. Avoid Leaflet (WebGL rendering required for 3,000+ polygons).
- **Performance Rules**:
  - Web GeoJSON payloads must not exceed 4 MB (simplify topology with tolerance 0.001 deg).
  - Use MapLibre `promoteId: "siruta"` and feature states for hover/selection to avoid DOM redraws.
  - Color interpolation must adhere to the RVI scale (0.0 green to 1.0 crimson).