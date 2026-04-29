import L from 'leaflet'

export const PROFITABILITY_COLOR = {
  profitable: '#16a34a',
  borderline: '#d97706',
  loss:       '#dc2626',
}

export const OPT_COLORS = ['#6366f1', '#f59e0b', '#10b981', '#ef4444', '#8b5cf6']

export function rupees(val) {
  if (val === undefined || val === null) return '—'
  return `₹${Number(val).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function createCustomMarker(color) {
  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" width="26" height="34" viewBox="0 0 26 34">
      <path d="M13 0C5.82 0 0 5.82 0 13c0 8.67 13 21 13 21S26 21.67 26 13C26 5.82 20.18 0 13 0z"
            fill="${color}" stroke="white" stroke-width="1.5"/>
      <circle cx="13" cy="13" r="4.5" fill="white" opacity="0.92"/>
    </svg>`
  return L.divIcon({
    html:       svg,
    className:  '',
    iconSize:   [26, 34],
    iconAnchor: [13, 34],
    popupAnchor:[0, -34],
  })
}

export function buildPopupContent(c) {
  const name   = c.customer_name || c.name || 'Customer'
  const orders = c.total_orders ?? '—'
  const rev    = c.total_revenue ? rupees(c.total_revenue) : '—'
  const dist   = c.road_distance_km ? `${c.road_distance_km} km` : '—'
  const cls    = c.classification === 'on_route' ? '#2563eb' : '#dc2626'
  return `
    <div style="font-family:Inter,sans-serif;min-width:170px;font-size:13px">
      <div style="font-weight:700;margin-bottom:6px;color:#0f172a">${name}</div>
      <div style="display:flex;flex-direction:column;gap:3px;color:#64748b;font-size:12px">
        <span>📦 Orders: <b style="color:#0f172a">${orders}</b></span>
        <span>💰 Revenue: <b style="color:#0f172a">${rev}</b></span>
        <span>📍 Road dist: <b style="color:#0f172a">${dist}</b></span>
        <span>🏷 Status: <b style="color:${cls}">${(c.classification || 'unknown').replace('_',' ')}</b></span>
      </div>
    </div>`
}