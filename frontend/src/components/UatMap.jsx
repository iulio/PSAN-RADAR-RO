import { useEffect, useMemo, useRef } from 'react'
import * as maplibregl from 'maplibre-gl'
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

maplibregl.setWorkerUrl(`${maplibreWorkerUrl}?v=20261107-1`)

const UAT_TILEJSON_URL = '/api/v1/tiles.json'
const ROMANIA_BOUNDS = [20.15, 43.44, 29.88, 48.32]
const CARTO_API_KEY = import.meta.env.VITE_CARTO_API_KEY || ''
const CARTO_QUERY = CARTO_API_KEY ? `?api_key=${encodeURIComponent(CARTO_API_KEY)}` : ''

const BASEMAP_TILES = {
  dark: ['a', 'b', 'c', 'd'].map((host) => `https://${host}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png${CARTO_QUERY}`),
  positron: ['a', 'b', 'c', 'd'].map((host) => `https://${host}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png${CARTO_QUERY}`),
  satellite: [
    'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
  ],
}

function emptyStyle(basemap) {
  return {
    version: 8,
    sources: {
      ...Object.fromEntries(
        Object.entries(BASEMAP_TILES).map(([key, tiles]) => [
          `basemap-${key}`,
          { type: 'raster', tiles, tileSize: 256 },
        ]),
      ),
    },
    layers: Object.keys(BASEMAP_TILES).map((key) => ({
      id: `basemap-layer-${key}`,
      type: 'raster',
      source: `basemap-${key}`,
      layout: { visibility: key === basemap ? 'visible' : 'none' },
    })),
  }
}

function buildFeatureFilter({ county, tier, minRvi, requireOffgrid, requireSanitation, requireEducation, requireGeothermal }) {
  const filters = ['all']
  if (county) filters.push(['==', ['get', 'county'], county])
  if (tier) filters.push(['==', ['get', 'priority_tier'], tier])
  if (minRvi > 0) {
    filters.push(['>=', ['to-number', ['get', 'rvi_score'], -1], minRvi])
  }
  if (requireOffgrid) {
    filters.push(['>=', ['to-number', ['get', 'i_energy'], -1], 0.5])
  }
  if (requireSanitation) {
    filters.push(['>=', ['to-number', ['get', 'i_sanitation'], -1], 0.5])
  }
  if (requireEducation) {
    filters.push(['>=', ['to-number', ['get', 'i_education'], -1], 0.5])
  }
  if (requireGeothermal) {
    filters.push(['==', ['get', 'has_geothermal'], true])
  }
  return filters
}

export default function UatMap({
  totalUatCount = 0,
  showGeothermal = true,
  basemap,
  attribution,
  county,
  tier,
  minRvi,
  requireOffgrid,
  requireSanitation,
  requireEducation,
  requireGeothermal,
  selectedSiruta,
  onSelect,
}) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const popupRef = useRef(null)
  const geoPopupRef = useRef(null)
  const hoveredIdRef = useRef(null)
  const onSelectRef = useRef(onSelect)
  const selectedSirutaRef = useRef(selectedSiruta)
  const filter = useMemo(
    () => buildFeatureFilter({ county, tier, minRvi, requireOffgrid, requireSanitation, requireEducation, requireGeothermal }),
    [county, tier, minRvi, requireOffgrid, requireSanitation, requireEducation, requireGeothermal],
  )

  useEffect(() => {
    onSelectRef.current = onSelect
  }, [onSelect])

  useEffect(() => {
    selectedSirutaRef.current = selectedSiruta
    const map = mapRef.current
    if (!map?.getSource('uat-data')) return

    const previousId = map._selectedUatId
    if (previousId !== undefined && previousId !== null) {
      map.setFeatureState(
        { source: 'uat-data', sourceLayer: 'uat', id: previousId },
        { selected: false },
      )
    }
    if (selectedSiruta !== null && selectedSiruta !== undefined) {
      map.setFeatureState(
        { source: 'uat-data', sourceLayer: 'uat', id: Number(selectedSiruta) },
        { selected: true },
      )
      map._selectedUatId = Number(selectedSiruta)
    } else {
      map._selectedUatId = null
    }
  }, [selectedSiruta])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    if (map.getLayer('uat-fill')) map.setFilter('uat-fill', filter)
    if (map.getLayer('uat-outline')) map.setFilter('uat-outline', filter)
  }, [filter])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const vis = showGeothermal ? 'visible' : 'none'
    if (map.getLayer('geothermal-fill')) map.setLayoutProperty('geothermal-fill', 'visibility', vis)
    if (map.getLayer('geothermal-outline')) map.setLayoutProperty('geothermal-outline', 'visibility', vis)
  }, [showGeothermal])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !BASEMAP_TILES[basemap]) return
    Object.keys(BASEMAP_TILES).forEach((key) => {
      const layer = `basemap-layer-${key}`
      if (map.getLayer(layer)) {
        map.setLayoutProperty(layer, 'visibility', key === basemap ? 'visible' : 'none')
      }
    })
    if (map._uatAttribution !== attribution) {
      if (map._uatAttributionControl) map.removeControl(map._uatAttributionControl)
      map._uatAttributionControl = new maplibregl.AttributionControl({
        compact: true,
        customAttribution: attribution,
      })
      map.addControl(map._uatAttributionControl, 'bottom-left')
      map._uatAttribution = attribution
    }
  }, [basemap, attribution])

  useEffect(() => {
    if (!containerRef.current) return undefined

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: emptyStyle(basemap),
      center: [25, 46],
      zoom: 5.4,
      maxZoom: 19,
      attributionControl: false,
      canvasContextAttributes: { antialias: true },
    })
    mapRef.current = map
    containerRef.current._maplibre_map = map
    map._uatAttributionControl = new maplibregl.AttributionControl({
      compact: true,
      customAttribution: attribution,
    })
    map._uatAttribution = attribution
    map.addControl(map._uatAttributionControl, 'bottom-left')
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')

    map.on('load', () => {
      map.addSource('uat-data', {
        type: 'vector',
        url: UAT_TILEJSON_URL,
        promoteId: 'siruta',
      })
      map.addLayer({
        id: 'uat-fill',
        type: 'fill',
        source: 'uat-data',
        'source-layer': 'uat',
        paint: {
          'fill-color': [
            'case',
            ['==', ['get', 'assessment_status'], 'UNAVAILABLE'],
            '#64748b',
            [
              'interpolate',
              ['linear'],
              ['/', ['to-number', ['get', 'rvi_score'], 0], 100],
              0,
              '#22c55e',
              0.5,
              '#eab308',
              1,
              '#b91c1c',
            ],
          ],
          'fill-opacity': [
            'case',
            ['boolean', ['feature-state', 'hover'], false],
            0.85,
            ['boolean', ['feature-state', 'selected'], false],
            0.8,
            0.58,
          ],
        },
      })
      map.addLayer({
        id: 'uat-outline',
        type: 'line',
        source: 'uat-data',
        'source-layer': 'uat',
        paint: {
          'line-color': [
            'case',
            ['boolean', ['feature-state', 'selected'], false],
            '#38bdf8',
            ['boolean', ['feature-state', 'hover'], false],
            '#f8fafc',
            'rgba(255,255,255,0.45)',
          ],
          'line-width': [
            'case',
            ['boolean', ['feature-state', 'selected'], false],
            2.5,
            ['boolean', ['feature-state', 'hover'], false],
            1.75,
            0.6,
          ],
        },
      })
      map.setFilter('uat-fill', filter)
      map.setFilter('uat-outline', filter)

      // Geothermal perimeters share the same MVT request/cache pipeline.
      map.addLayer({
        id: 'geothermal-fill',
        type: 'fill',
        source: 'uat-data',
        'source-layer': 'geothermal',
        layout: { visibility: showGeothermal ? 'visible' : 'none' },
        paint: {
          'fill-color': '#f43f5e',
          'fill-opacity': 0.45,
        },
      })
      map.addLayer({
        id: 'geothermal-outline',
        type: 'line',
        source: 'uat-data',
        'source-layer': 'geothermal',
        layout: { visibility: showGeothermal ? 'visible' : 'none' },
        paint: {
          'line-color': '#fda4af',
          'line-width': 1.8,
          'line-dasharray': [2, 1],
        },
      })

      map.fitBounds(ROMANIA_BOUNDS, { padding: 24, maxZoom: 7, duration: 0 })

      const applySelectedFeatureState = () => {
        const selected = selectedSirutaRef.current
        if (selected !== null && selected !== undefined) {
          map.setFeatureState(
            { source: 'uat-data', sourceLayer: 'uat', id: Number(selected) },
            { selected: true },
          )
          map._selectedUatId = Number(selected)
        }
      }
      applySelectedFeatureState()

      const showPopup = (event) => {
        const feature = event.features?.[0]
        if (!feature) return
        const siruta = Number(feature.properties.siruta)
        if (hoveredIdRef.current !== siruta) {
          if (hoveredIdRef.current !== null) {
            map.setFeatureState(
              { source: 'uat-data', sourceLayer: 'uat', id: hoveredIdRef.current },
              { hover: false },
            )
          }
          hoveredIdRef.current = siruta
          map.setFeatureState(
            { source: 'uat-data', sourceLayer: 'uat', id: siruta },
            { hover: true },
          )
        }
        map.getCanvas().style.cursor = 'pointer'

        const content = document.createElement('div')
        const title = document.createElement('strong')
        title.textContent = `${feature.properties.uat_name} (${feature.properties.county})`
        const detail = document.createElement('div')
        const evidenceStatus = {
          UNAVAILABLE: 'Evaluare indisponibilă',
          ESTIMATED: 'Estimare regională',
          GROUND_VERIFIED: 'Verificat prin date de teren',
        }[feature.properties.assessment_status] || 'Calitatea datelor necunoscută'
        detail.textContent = feature.properties.rvi_score == null
          ? evidenceStatus
          : `RVI ${Number(feature.properties.rvi_score).toFixed(1)} (${feature.properties.priority_tier}) · ${evidenceStatus}`
        content.append(title, detail)
        if (!popupRef.current) {
          popupRef.current = new maplibregl.Popup({
            closeButton: false,
            closeOnClick: false,
            offset: 8,
            className: 'uat-map-popup',
          })
        }
        popupRef.current.setLngLat(event.lngLat).setDOMContent(content).addTo(map)
      }

      map.on('mousemove', 'uat-fill', showPopup)
      map.on('mouseleave', 'uat-fill', () => {
        if (hoveredIdRef.current !== null) {
          map.setFeatureState(
            { source: 'uat-data', sourceLayer: 'uat', id: hoveredIdRef.current },
            { hover: false },
          )
          hoveredIdRef.current = null
        }
        map.getCanvas().style.cursor = ''
        popupRef.current?.remove()
      })
      map.on('click', (event) => {
        const point = [Math.round(event.point.x), Math.round(event.point.y)]
        const feature = map.queryRenderedFeatures(point, { layers: ['uat-fill'] })[0]
        if (feature) onSelectRef.current?.(Number(feature.properties.siruta))
      })
      window.selectUat = (siruta) => onSelectRef.current?.(Number(siruta))
      window._uatMap = map

      const showGeothermalPopup = (event) => {
        const feature = event.features?.[0]
        if (!feature) return
        map.getCanvas().style.cursor = 'pointer'

        const p = feature.properties || {}
        const content = document.createElement('div')
        content.className = 'uat-geo-popup'

        const title = document.createElement('strong')
        title.style.color = '#fb7185'
        title.style.display = 'block'
        title.style.marginBottom = '2px'
        title.textContent = `♨️ ${p.perimeter_name || 'Perimetru Geotermal'}`

        const stage = document.createElement('div')
        stage.style.fontSize = '12px'
        stage.style.color = '#f1f5f9'
        stage.textContent = `${p.stage || 'LICENȚĂ'} · ${p.substance || 'Ape geotermale'}`

        const operator = document.createElement('div')
        operator.style.fontSize = '11px'
        operator.style.color = '#94a3b8'
        operator.textContent = `Titular: ${p.operator || 'Nespecificat'}`

        content.append(title, stage, operator)

        if (!geoPopupRef.current) {
          geoPopupRef.current = new maplibregl.Popup({
            closeButton: false,
            closeOnClick: false,
            offset: 8,
            className: 'uat-map-popup',
          })
        }
        geoPopupRef.current.setLngLat(event.lngLat).setDOMContent(content).addTo(map)
      }

      map.on('mousemove', 'geothermal-fill', showGeothermalPopup)
      map.on('mouseleave', 'geothermal-fill', () => {
        map.getCanvas().style.cursor = ''
        geoPopupRef.current?.remove()
      })
      map.on('click', 'geothermal-fill', (event) => {
        const point = [Math.round(event.point.x), Math.round(event.point.y)]
        const feature = map.queryRenderedFeatures(point, { layers: ['uat-fill'] })[0]
        if (feature) onSelectRef.current?.(Number(feature.properties.siruta))
      })
    })

    const resizeObserver = new ResizeObserver(() => map.resize())
    resizeObserver.observe(containerRef.current)
    return () => {
      resizeObserver.disconnect()
      popupRef.current?.remove()
      popupRef.current = null
      geoPopupRef.current?.remove()
      geoPopupRef.current = null
      map.remove()
      mapRef.current = null
    }
  }, [])

  return (
    <div
      ref={containerRef}
      className="h-full w-full bg-slate-950"
      aria-label="Map of Romanian UATs"
      data-uat-count={totalUatCount}
    />
  )
}
