import { useState, useCallback } from 'react'
import FiltersPanel  from './components/FiltersPanel.jsx'
import MapView       from './components/MapView.jsx'
import SidePanel     from './components/SidePanel.jsx'
import OptimizeModal from './components/OptimizeModal.jsx'
import Toasts        from './components/Toasts.jsx'
import { useRouteAnalysis } from './hooks/useRouteAnalysis.js'

export default function App() {
  const {
    routes, routesLoading, loadRoutes,
    analysisResult, analyzing, runAnalysis,
    optimizedRoutes, optimizing, runOptimize,
    toasts, dismiss,
  } = useRouteAnalysis()

  const [showModal,    setShowModal]    = useState(false)
  const [selectedOpt,  setSelectedOpt]  = useState(null)

const handleOptimize = useCallback(async (routeId, numRoutes, minOrders, radiusKm, afterDate) => {
  const opts = await runOptimize(routeId, numRoutes, minOrders, radiusKm, afterDate)
  if (opts.length > 0) setShowModal(true)
}, [runOptimize])

  const handleSelectOpt = (route) => {
    setSelectedOpt(route)
    setShowModal(false)
  }

  const busy = analyzing || optimizing

  return (
    <>
      <div className="app-shell">

        {/* ── Top Bar ──────────────────────────────────── */}
        <header className="topbar">
          <div className="topbar-logo">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="var(--primary)" strokeWidth="2.2">
              <path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7z"/>
              <circle cx="12" cy="9" r="2.5" fill="var(--primary)"/>
              <path d="M4 20l3-3M20 20l-3-3" strokeLinecap="round"/>
            </svg>
            <span>Route Intelligence</span>
          </div>

          <div className="topbar-chips">
            <span className="chip">GraphHopper</span>
            <span className="chip">OR-Tools</span>
            <span className="chip">OSM Leaflet</span>
          </div>

          <div style={{ flex: 1 }} />

          {busy && (
            <div className="topbar-status">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"
                style={{ animation: 'spin 0.9s linear infinite' }}>
                <path d="M21 12a9 9 0 11-6.2-8.6"/>
              </svg>
              {analyzing ? 'Analyzing route…' : 'Running VRP optimization…'}
            </div>
          )}

          {optimizedRoutes.length > 0 && !optimizing && (
            <button className="btn btn-outline" onClick={() => setShowModal(true)}>
              View {optimizedRoutes.length} Optimized Routes
            </button>
          )}
        </header>

        {/* ── Loading Bar ───────────────────────────────── */}
        {busy && <div className="loading-bar" />}

        {/* ── Left Panel ───────────────────────────────── */}
        <aside className="left-panel">
          <FiltersPanel
            routes={routes}
            routesLoading={routesLoading}
            analyzing={analyzing}
            optimizing={optimizing}
            onAnalyze={runAnalysis}
            onOptimize={handleOptimize}
            onLoadRoutes={loadRoutes}
          />
        </aside>

        {/* ── Map ──────────────────────────────────────── */}
        <main className="map-area">
          <MapView
            result={analysisResult}
            optimizedRoutes={optimizedRoutes}
            selectedOpt={selectedOpt}
          />
        </main>

        {/* ── Right Panel ──────────────────────────────── */}
        <aside className="right-panel">
          <SidePanel result={analysisResult} analyzing={analyzing} />
        </aside>

      </div>

      {/* ── Modal ────────────────────────────────────── */}
      {showModal && (
        <OptimizeModal
          routes={optimizedRoutes}
          onClose={() => setShowModal(false)}
          onSelectRoute={handleSelectOpt}
        />
      )}

      {/* ── Toasts ───────────────────────────────────── */}
      <Toasts toasts={toasts} onDismiss={dismiss} />

      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
    </>
  )
}