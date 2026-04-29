import { useState } from 'react'
import { X, CheckCircle2 } from 'lucide-react'
import { rupees, OPT_COLORS, PROFITABILITY_COLOR } from '../utils/mapUtils'

export default function OptimizeModal({ routes, onClose, onSelectRoute }) {
  const [selected, setSelected] = useState(null)

  if (!routes?.length) {
    return (
      <div className="modal-overlay" onClick={e => e.target === e.currentTarget && onClose()}>
        <div className="modal">
          <ModalHeader title="⚡ Optimized Routes" onClose={onClose} />
          <div className="modal-body">
            <div className="empty-state">
              <p>No optimized routes returned. Try adjusting filters.</p>
            </div>
          </div>
        </div>
      </div>
    )
  }

  const badge = (status) => {
    const map = { profitable: 'badge-green', borderline: 'badge-yellow', loss: 'badge-red' }
    return `badge ${map[status] || 'badge-blue'}`
  }

  return (
    <div className="modal-overlay" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="modal">
        <ModalHeader title={`⚡ Optimized Routes — ${routes.length} option${routes.length > 1 ? 's' : ''}`}
                     onClose={onClose} />
        <div className="modal-body">
          {routes.map(route => {
            const p        = route.profitability || {}
            const color    = OPT_COLORS[route.route_index % OPT_COLORS.length]
            const isActive = selected === route.route_index
            return (
              <div
                key={route.route_index}
                onClick={() => { setSelected(route.route_index); onSelectRoute(route) }}
                style={{
                  border       : `1px solid ${isActive ? color : 'var(--color-border, #cbd5e1)'}`,
                  borderRadius : 10,
                  padding      : 14,
                  marginBottom : 12,
                  cursor       : 'pointer',
                  background   : isActive
                    ? `color-mix(in oklab, ${color} 8%, var(--color-surface-2, #f8fafc))`
                    : 'var(--color-surface-2, #f8fafc)',
                  boxShadow    : isActive ? `0 0 0 2px color-mix(in oklab, ${color} 30%, transparent)` : 'none',
                  transition   : 'all 180ms ease',
                }}
              >
                {/* Row 1: label + badges */}
                <div style={{ display: 'flex', justifyContent: 'space-between',
                              alignItems: 'center', marginBottom: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span style={{ width: 12, height: 12, borderRadius: '50%',
                                   background: color, display: 'inline-block' }} />
                    <span style={{ fontWeight: 700, fontSize: 14 }}>{route.label}</span>
                  </div>
                  <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                    <span className={badge(p.status)}>{p.status}</span>
                    {isActive && <CheckCircle2 size={16} color="var(--color-primary, #0f766e)" />}
                  </div>
                </div>

                {/* Stats grid */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3,1fr)', gap: 8 }}>
                  {[
                    ['Route Cost',  rupees(p.route_cost)],
                    ['Cost/Order',  rupees(p.cost_per_order)],
                    ['Profit',      rupees(p.profit),     PROFITABILITY_COLOR[p.status]],
                    ['Distance',    `${route.total_distance_km ?? 0} km`],
                    ['Orders',      p.total_orders ?? 0],
                    ['Customers',   route.customers?.length ?? 0],
                  ].map(([label, value, vc]) => (
                    <div key={label} style={{
                      background   : 'var(--color-surface, #fff)',
                      border       : '1px solid var(--color-divider, #e2e8f0)',
                      borderRadius : 7,
                      padding      : '7px 10px',
                      textAlign    : 'center',
                    }}>
                      <div style={{ fontSize: 13, fontWeight: 700,
                                    fontFamily: 'monospace',
                                    color: vc || 'var(--color-text, #0f172a)' }}>
                        {value}
                      </div>
                      <div style={{ fontSize: 10, color: '#64748b', marginTop: 1 }}>{label}</div>
                    </div>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
        <div className="modal-footer">
          <button className="btn btn-secondary" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  )
}

function ModalHeader({ title, onClose }) {
  return (
    <div className="modal-header">
      <span className="modal-title">{title}</span>
      <button className="btn btn-secondary" style={{ padding: '5px 9px' }} onClick={onClose}>
        <X size={15} />
      </button>
    </div>
  )
}