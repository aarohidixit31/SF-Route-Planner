import { useState, useCallback, useEffect } from 'react'
import { fetchRoutes, analyzeRoute, optimizeRoute } from '../services/api'

export function useRouteAnalysis() {
  const [routes,         setRoutes]         = useState([])
  const [routesLoading,  setRoutesLoading]  = useState(false)
  const [analysisResult, setAnalysisResult] = useState(null)
  const [analyzing,      setAnalyzing]      = useState(false)
  const [optimizedRoutes,setOptimizedRoutes]= useState([])
  const [optimizing,     setOptimizing]     = useState(false)
  const [toasts,         setToasts]         = useState([])

  // ── Toast helpers ────────────────────────────────────────────────
  const addToast = useCallback((msg, type = 'error') => {
    const id = Date.now() + Math.random()
    setToasts(prev => [...prev, { id, msg, type }])
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 5500)
  }, [])

  const dismiss = useCallback((id) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  // ── Load routes (auto on mount + callable manually) ───────────────
  const loadRoutes = useCallback(async () => {
    setRoutesLoading(true)
    try {
      const data = await fetchRoutes()
      setRoutes(data.routes || [])
    } catch (e) {
      addToast(`Could not load routes: ${e.message}`)
    } finally {
      setRoutesLoading(false)
    }
  }, [addToast])

  // Auto-fetch routes when hook mounts
  useEffect(() => {
    loadRoutes()
  }, [loadRoutes])

  // ── Analyze ───────────────────────────────────────────────────────
  const runAnalysis = useCallback(async (filters) => {
    if (!filters.route_id) {
      addToast('Please select a route first', 'warning')
      return
    }
    setAnalyzing(true)
    setAnalysisResult(null)
    setOptimizedRoutes([])
    try {
      const result = await analyzeRoute(filters)
      console.log('[Analysis] Result received:', result)
      console.log('[Analysis] on_route_customers:', result?.on_route_customers?.length)
      console.log('[Analysis] profitability:', result?.profitability)
      setAnalysisResult(result)
    } catch (e) {
      console.error('[Analysis] Error:', e)
      addToast(`Analysis failed: ${e.message}`)
    } finally {
      setAnalyzing(false)
    }
  }, [addToast])

  // ── Optimize ──────────────────────────────────────────────────────
const runOptimize = useCallback(async (route_id, num_routes, min_orders, radius_km, after_date) => {
  setOptimizing(true)
  try {
    const result = await optimizeRoute({
      route_id,
      num_routes,
      min_orders,
      radius_km:  radius_km  ?? 5,
      after_date: after_date ?? null,
    })
    const opts = result.optimized_routes || []
    setOptimizedRoutes(opts)
    return opts
  } catch (e) {
    addToast(`Optimization failed: ${e.message}`)
    return []
  } finally {
    setOptimizing(false)
  }
}, [addToast])

  return {
    routes, routesLoading, loadRoutes,
    analysisResult, analyzing, runAnalysis,
    optimizedRoutes, optimizing, runOptimize,
    toasts, dismiss,
  }
}