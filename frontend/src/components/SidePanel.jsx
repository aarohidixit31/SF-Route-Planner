import { TrendingUp, TrendingDown, Minus, Route } from 'lucide-react'
import { rupees, PROFITABILITY_COLOR } from '../utils/mapUtils'

export default function SidePanel({ result, analyzing }) {
  if (analyzing) {
    return (
      <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
        {[...Array(5)].map((_, i) => (
          <div key={i} className="skeleton"
            style={{ height: 68, borderRadius: 10 }} />
        ))}
      </div>
    )
  }

  if (!result) {
    return (
      <div className="empty-state">
        <Route size={38} />
        <h3>No Analysis Yet</h3>
        <p>Select a route and click Analyze Route.</p>
      </div>
    )
  }

  const p           = result.profitability || {}
  const statusColor = PROFITABILITY_COLOR[p.status] || '#64748b'
  const Icon        = p.status === 'profitable' ? TrendingUp
                    : p.status === 'loss'        ? TrendingDown
                    :                              Minus

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16, padding: 16 }}>

      {/* Profit hero card */}
      <div style={{
        background   : `color-mix(in oklab, ${statusColor} 10%, var(--color-surface-2, #f8fafc))`,
        border       : `1px solid color-mix(in oklab, ${statusColor} 30%, transparent)`,
        borderLeft   : `4px solid ${statusColor}`,
        borderRadius : 10,
        padding      : 14,
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6 }}>
          <Icon size={16} color={statusColor} />
          <span style={{ fontWeight: 700, color: statusColor, textTransform: 'capitalize', fontSize: 13 }}>
            {p.status || 'unknown'}
          </span>
        </div>
        <div style={{ fontSize: 24, fontWeight: 800, fontFamily: 'monospace', color: statusColor }}>
          {rupees(p.profit)}
        </div>
        <div style={{ fontSize: 11, color: '#64748b', marginTop: 2 }}>Net Profit / Loss</div>
      </div>

      {/* Cost breakdown */}
      <div>
        <div style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase',
          letterSpacing: '0.07em', color: 'var(--text-muted,#64748b)',
          marginBottom: 8 }}>Cost Breakdown</div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
          <KPI label="Route Cost"    value={rupees(p.route_cost)} />
          <KPI label="Fuel Cost"     value={rupees(p.fuel_cost)} />
          <KPI label="Cost / Order"  value={rupees(p.cost_per_order)} />
          <KPI label="Revenue"       value={rupees(p.total_revenue)} />
        </div>
      </div>

      {/* Customer overview */}
      <div>
        <div style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase',
          letterSpacing: '0.07em', color: 'var(--text-muted,#64748b)',
          marginBottom: 8 }}>Customer Overview</div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
          <KPI label="On-Route Eligible"
               value={result.on_route_customers?.length ?? 0}
               valueColor="#2563eb" />
          <KPI label="Off-Route"
               value={result.off_route_customers?.length ?? 0}
               valueColor="#dc2626" />
          <KPI label="Current Orders" value={p.total_orders ?? 0} />
          <KPI label="Distance"       value={`${result.total_distance_km ?? 0} km`} />
        </div>
      </div>

      {/* Nearby eligible list */}
      {result.on_route_customers?.length > 0 && (
        <div>
          <div style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase',
            letterSpacing: '0.07em', color: 'var(--text-muted,#64748b)',
            marginBottom: 8 }}>
            Nearby Eligible ({result.on_route_customers.length})
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6,
                        maxHeight: 260, overflowY: 'auto' }}>
            {result.on_route_customers.slice(0, 25).map((c, i) => (
              <div key={i} style={{
                background   : 'var(--color-surface-2, #f8fafc)',
                border       : '1px solid var(--color-divider, #e2e8f0)',
                borderRadius : 8,
                padding      : '8px 10px',
                fontSize     : 12,
              }}>
                <div style={{ fontWeight: 600, marginBottom: 2 }}>
                  {c.customer_name || c.name || `Customer ${i + 1}`}
                </div>
                <div style={{ color: '#64748b', display: 'flex', gap: 12 }}>
                  <span>📦 {c.total_orders} orders</span>
                  <span>📍 {c.road_distance_km} km</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

    </div>
  )
}

function KPI({ label, value, valueColor }) {
  return (
    <div style={{
      background   : 'var(--color-surface, #fff)',
      border       : '1px solid var(--color-divider, #e2e8f0)',
      borderRadius : 8,
      padding      : 10,
    }}>
      <div style={{
        fontSize    : 16,
        fontWeight  : 700,
        fontFamily  : 'monospace',
        color       : valueColor || 'var(--color-text, #0f172a)',
        lineHeight  : 1.2,
      }}>
        {value}
      </div>
      <div style={{ fontSize: 11, color: '#64748b', marginTop: 2 }}>{label}</div>
    </div>
  )
}