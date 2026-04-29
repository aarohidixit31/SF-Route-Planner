import { useState } from 'react'
import DatePicker from 'react-datepicker'
import 'react-datepicker/dist/react-datepicker.css'
import { Search, RefreshCw, Zap, RotateCcw } from 'lucide-react'

export default function FiltersPanel({
  routes, routesLoading, analyzing, optimizing,
  onAnalyze, onOptimize, onLoadRoutes,
}) {
  const [routeId,   setRouteId]   = useState('')
  const [search,    setSearch]    = useState('')
  const [radiusKm,  setRadiusKm]  = useState(5)
  const [minOrders, setMinOrders] = useState(1)
  const [afterDate, setAfterDate] = useState(null)
  const [numRoutes, setNumRoutes] = useState(3)
  const [open,      setOpen]      = useState(false)

  const filtered = routes.filter(r =>
    !search ||
    r.route_name?.toLowerCase().includes(search.toLowerCase()) ||
    String(r.route_id).includes(search)
  )

  const selected = routes.find(r => String(r.route_id) === String(routeId))

  const handleAnalyze = () => {
    onAnalyze({
      route_id:   routeId,
      radius_km:  parseFloat(radiusKm) || 5,
      min_orders: parseInt(minOrders)  || 1,
      after_date: afterDate ? afterDate.toISOString().slice(0, 10) : null,
    })
  }

const handleOptimize = () => {
  if (!routeId) return
  onOptimize(
    routeId,
    parseInt(numRoutes)  || 3,
    parseInt(minOrders)  || 1,
    parseFloat(radiusKm) || 5,
    afterDate ? afterDate.toISOString().slice(0, 10) : null,
  )
}

  return (
    <div className="fp-root">

      {/* ── Header ─────────────────────────────────── */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{
          fontSize: 11, fontWeight: 700, textTransform: 'uppercase',
          letterSpacing: '0.07em', color: 'var(--color-text-muted, #64748b)'
        }}>
          Route Intelligence
        </div>
        <button
          className="btn btn-secondary"
          style={{ padding: '4px 8px', fontSize: 11 }}
          onClick={onLoadRoutes}
          disabled={routesLoading}
          title="Reload routes"
        >
          <RotateCcw size={13} className={routesLoading ? 'spin' : ''} />
        </button>
      </div>

      {/* ── Route custom dropdown ───────────────────── */}
      <div>
        <label style={{
          display: 'block', fontSize: 11, fontWeight: 700,
          textTransform: 'uppercase', letterSpacing: '0.06em',
          color: 'var(--color-text-muted,#64748b)', marginBottom: 6
        }}>
          Route
        </label>

        <div style={{ position: 'relative' }}>
          {/* Trigger button */}
          <button
            type="button"
            onClick={() => setOpen(o => !o)}
            style={{
              width: '100%', display: 'flex', alignItems: 'center',
              justifyContent: 'space-between',
              padding: '7px 10px',
              background: 'var(--color-surface-2,#f8fafc)',
              border: '1px solid var(--color-border,#cbd5e1)',
              borderRadius: 7, cursor: 'pointer', fontSize: 13,
              color: selected ? 'var(--color-text,#0f172a)' : 'var(--color-text-muted,#64748b)',
            }}
          >
            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {routesLoading
                ? 'Loading routes…'
                : selected
                  ? selected.route_name || selected.route_id
                  : 'Select a route…'}
            </span>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
              stroke="currentColor" strokeWidth="2"
              style={{ flexShrink: 0, transform: open ? 'rotate(180deg)' : 'none', transition: '200ms' }}>
              <path d="M6 9l6 6 6-6" />
            </svg>
          </button>

          {/* Dropdown panel */}
          {open && (
            <div style={{
              position: 'absolute', top: '100%', left: 0, right: 0,
              background: 'var(--color-surface,#fff)',
              border: '1px solid var(--color-border,#cbd5e1)',
              borderRadius: 8, marginTop: 4,
              boxShadow: '0 8px 24px rgba(0,0,0,0.12)',
              zIndex: 999, maxHeight: 280, display: 'flex', flexDirection: 'column',
            }}>
              {/* Search */}
              <div style={{ padding: '8px 8px 4px' }}>
                <input
                  autoFocus
                  type="text"
                  placeholder="Search name, ID or city…"
                  value={search}
                  onChange={e => setSearch(e.target.value)}
                  style={{
                    width: '100%', padding: '6px 10px', fontSize: 12,
                    border: '1px solid var(--color-border,#cbd5e1)',
                    borderRadius: 6, outline: 'none',
                    background: 'var(--color-surface-2,#f8fafc)',
                    color: 'var(--color-text,#0f172a)',
                  }}
                />
              </div>

              {/* List */}
              <div style={{ overflowY: 'auto', flex: 1 }}>
                {routesLoading ? (
                  <div style={{ padding: '12px 12px', fontSize: 12,
                    color: 'var(--color-text-muted,#64748b)', textAlign: 'center' }}>
                    Loading…
                  </div>
                ) : filtered.length === 0 ? (
                  <div style={{ padding: '12px', fontSize: 12,
                    color: 'var(--color-text-muted,#64748b)', textAlign: 'center' }}>
                    No routes found
                  </div>
                ) : (
                  filtered.map(r => (
                    <button
                      key={r.route_id}
                      type="button"
                      onClick={() => {
                        setRouteId(String(r.route_id))
                        setOpen(false)
                        setSearch('')
                      }}
                      style={{
                        width: '100%', textAlign: 'left',
                        padding: '8px 12px', fontSize: 12, cursor: 'pointer',
                        background: String(r.route_id) === String(routeId)
                          ? 'var(--color-primary-light,#ccfbf1)'
                          : 'transparent',
                        color: 'var(--color-text,#0f172a)',
                        border: 'none',
                        borderBottom: '1px solid var(--color-divider,#e2e8f0)',
                      }}
                    >
                      <div style={{ fontWeight: 600 }}>{r.route_name || r.route_id}</div>
                      <div style={{ fontSize: 11, color: 'var(--color-text-muted,#64748b)', marginTop: 1 }}>
                        {r.city_cd && `${r.city_cd} · `}
                        {r.delivery_count} orders ·&nbsp;
                        {r.waypoint_count} stops
                      </div>
                    </button>
                  ))
                )}
              </div>

              {/* Count footer */}
              <div style={{
                padding: '5px 10px', fontSize: 11,
                color: 'var(--color-text-muted,#64748b)',
                borderTop: '1px solid var(--color-divider,#e2e8f0)',
                textAlign: 'right',
              }}>
                {filtered.length} / {routes.length} routes
              </div>
            </div>
          )}
        </div>
      </div>

      {/* ── Filters ─────────────────────────────────── */}
      <div>
        <div style={{
          fontSize: 11, fontWeight: 700, textTransform: 'uppercase',
          letterSpacing: '0.06em', color: 'var(--color-text-muted,#64748b)',
          borderBottom: '1px solid var(--color-divider,#e2e8f0)',
          paddingBottom: 6, marginBottom: 12
        }}>
          Filters
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <Field label="Ground Radius (km — road distance)">
            <input className="fp-input" type="number" min="0.1" step="0.5" value={radiusKm}
              onChange={e => setRadiusKm(e.target.value)} />
          </Field>

          <Field label="Minimum Orders">
            <input className="fp-input" type="number" min="1" value={minOrders}
              onChange={e => setMinOrders(e.target.value)} />
          </Field>

          <Field label="Orders After Date">
            <DatePicker
              selected={afterDate}
              onChange={d => setAfterDate(d)}
              placeholderText="Pick a date…"
              dateFormat="dd MMM yyyy"
              isClearable
              maxDate={new Date()}
              wrapperClassName="dp-full"
            />
          </Field>
        </div>
      </div>

      {/* ── Analyze button ───────────────────────────── */}
      <button
        className="btn btn-primary btn-full"
        onClick={handleAnalyze}
        disabled={analyzing || !routeId}
      >
        {analyzing
          ? <><RefreshCw size={14} className="spin" /> Analyzing…</>
          : <><Search size={14} /> Analyze Route</>}
      </button>

      {/* ── VRP Optimization ────────────────────────── */}
      <div style={{ borderTop: '1px solid var(--color-divider,#e2e8f0)', paddingTop: 14 }}>
        <div style={{
          fontSize: 11, fontWeight: 700, textTransform: 'uppercase',
          letterSpacing: '0.06em', color: 'var(--color-text-muted,#64748b)',
          marginBottom: 10
        }}>
          VRP Optimization
        </div>

        <Field label="Route Options to Generate">
          <input className="fp-input" type="number" min="1" max="5" value={numRoutes}
            onChange={e => setNumRoutes(e.target.value)} />
        </Field>

        <button
          className="btn btn-full"
          onClick={handleOptimize}
          disabled={optimizing || !routeId}
          style={{
            marginTop: 10,
            background: 'linear-gradient(135deg, #6366f1, #8b5cf6)',
            color: '#fff', border: 'none',
            opacity: (optimizing || !routeId) ? 0.55 : 1,
          }}
        >
          {optimizing
            ? <><RefreshCw size={14} className="spin" /> Optimizing…</>
            : <><Zap size={14} /> Optimize Route</>}
        </button>
      </div>

      <style>{`
        .spin { animation: spin 0.9s linear infinite; }
        @keyframes spin { to { transform: rotate(360deg) } }
        .btn-full { width: 100%; }
        .dp-full { width: 100%; }
        .dp-full input { width: 100%; }
      `}</style>
    </div>
  )
}

function Field({ label, children }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
      <label style={{
        fontSize: 11, fontWeight: 600, textTransform: 'uppercase',
        letterSpacing: '0.05em', color: 'var(--color-text-muted,#64748b)'
      }}>
        {label}
      </label>
      {children}
    </div>
  )
}