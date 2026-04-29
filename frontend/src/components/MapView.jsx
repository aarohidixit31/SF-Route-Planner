import { useEffect, useLayoutEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import {
  createCustomMarker, buildPopupContent,
  PROFITABILITY_COLOR, OPT_COLORS,
} from '../utils/mapUtils'

// Fix Leaflet default icon paths broken by bundlers
delete L.Icon.Default.prototype._getIconUrl
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
  iconUrl:       'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
  shadowUrl:     'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
})

const HYD_CENTER = [17.385, 78.486]
const DEFAULT_ZOOM = 12

export default function MapView({ result, optimizedRoutes, selectedOpt }) {
  const containerRef  = useRef(null)
  const mapRef        = useRef(null)
  const layersRef     = useRef({ base: null, customers: null, optimized: [] })

  // ── Init map once using useLayoutEffect so the div is measured ──
  useLayoutEffect(() => {
    if (mapRef.current) return
    const map = L.map(containerRef.current, {
      center:      HYD_CENTER,
      zoom:        DEFAULT_ZOOM,
      zoomControl: true,
    })
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© <a href="https://openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }).addTo(map)
    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // ── Render analysis result ──────────────────────────────────────
  useEffect(() => {
    const map = mapRef.current
    if (!map) return

    if (layersRef.current.base)      { map.removeLayer(layersRef.current.base);      layersRef.current.base = null }
    if (layersRef.current.customers) { map.removeLayer(layersRef.current.customers); layersRef.current.customers = null }

    if (!result) return

    const { waypoints, on_route_customers, off_route_customers, profitability } = result
    const color = PROFITABILITY_COLOR[profitability?.status] || '#64748b'

    // Base route polyline
    if (waypoints?.length > 1) {
      const line = L.polyline(waypoints.map(w => [w.lat, w.lng]), {
        color, weight: 5, opacity: 0.9,
      })
      line.bindTooltip(
        `${result.route_name || result.route_id} · ${profitability?.status}`,
        { sticky: true }
      )
      line.addTo(map)
      layersRef.current.base = line
    }

    // Customer markers — try MarkerClusterGroup, fall back to LayerGroup
    let group
    try {
      // eslint-disable-next-line no-undef
      group = L.markerClusterGroup({ maxClusterRadius: 50 })
    } catch {
      group = L.layerGroup()
    }

    const addMarkers = (customers, color) => {
      customers?.forEach(c => {
        const lat = parseFloat(c.latitude)
        const lng = parseFloat(c.longitude)
        if (isNaN(lat) || isNaN(lng)) return
        L.marker([lat, lng], { icon: createCustomMarker(color) })
          .bindPopup(buildPopupContent(c))
          .addTo(group)
      })
    }
    addMarkers(on_route_customers,  '#2563eb')  // blue
    addMarkers(off_route_customers, '#dc2626')  // red

    group.addTo(map)
    layersRef.current.customers = group

    // Fit to waypoints
    if (waypoints?.length) {
      map.fitBounds(L.latLngBounds(waypoints.map(w => [w.lat, w.lng])), { padding: [40, 40] })
    }
  }, [result])

  // ── Render optimized routes ─────────────────────────────────────
  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    layersRef.current.optimized.forEach(l => map.removeLayer(l))
    layersRef.current.optimized = []
    if (!optimizedRoutes?.length) return

    optimizedRoutes.forEach((route, i) => {
      if (!route.waypoints?.length) return
      const color    = OPT_COLORS[i % OPT_COLORS.length]
      const isActive = selectedOpt?.route_index === route.route_index
      const line = L.polyline(route.waypoints.map(w => [w.lat, w.lng]), {
        color,
        weight:    isActive ? 6 : 3,
        opacity:   isActive ? 0.95 : 0.55,
        dashArray: isActive ? null : '8 5',
      })
      line.bindTooltip(`${route.label} · ${route.profitability?.status}`, { sticky: true })
      line.addTo(map)
      layersRef.current.optimized.push(line)
    })
  }, [optimizedRoutes, selectedOpt])

  return (
    <div style={{ width: '100%', height: '100%', position: 'relative' }}>
      {/* The Leaflet target div MUST have explicit height */}
      <div
        ref={containerRef}
        style={{ width: '100%', height: '100%', minHeight: 400 }}
      />

      {/* Legend */}
      <div style={{
        position: 'absolute', bottom: 24, left: 12,
        background: 'var(--color-surface,#fff)',
        border: '1px solid var(--color-border,#cbd5e1)',
        borderRadius: 10, padding: '10px 14px',
        boxShadow: '0 4px 12px rgba(0,0,0,0.1)', zIndex: 400,
        fontSize: 12, minWidth: 160,
      }}>
        <div style={{ fontWeight: 700, fontSize: 11, textTransform: 'uppercase',
          letterSpacing: '0.06em', color: '#64748b', marginBottom: 8 }}>
          Legend
        </div>
        {[
          ['#16a34a', 'Profitable route'],
          ['#d97706', 'Borderline route'],
          ['#dc2626', 'Loss-making route'],
        ].map(([c, l]) => <LegendRow key={l} color={c} label={l} shape="line" />)}
        <div style={{ borderTop: '1px solid #e2e8f0', margin: '6px 0' }} />
        {[
          ['#2563eb', 'On-route customer'],
          ['#dc2626', 'Off-route customer'],
        ].map(([c, l]) => <LegendRow key={l} color={c} label={l} shape="dot" />)}
      </div>
    </div>
  )
}

function LegendRow({ color, label, shape }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 7,
      color: '#475569', marginBottom: 4 }}>
      {shape === 'dot'
        ? <span style={{ width: 10, height: 10, borderRadius: '50%',
            background: color, flexShrink: 0 }} />
        : <span style={{ width: 18, height: 3, background: color,
            borderRadius: 2, flexShrink: 0 }} />
      }
      {label}
    </div>
  )
}