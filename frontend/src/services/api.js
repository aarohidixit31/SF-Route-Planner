import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 120000,  // 2 min — cold Redash + GraphHopper can take 90s+
})

api.interceptors.request.use((config) => {
  console.log(`[API] ${config.method?.toUpperCase()} ${config.baseURL}${config.url}`, config.data || '')
  return config
})

api.interceptors.response.use(
  (res) => {
    console.log(`[API] ✅ ${res.config.url} →`, res.data)
    return res
  },
  (err) => {
    console.error(`[API] ❌ ${err.config?.url}`, err.response?.status, err.response?.data || err.message)
    const message =
      err.response?.data?.detail ||
      err.response?.data?.message ||
      err.message ||
      'Unknown error'
    return Promise.reject(new Error(message))
  }
)

export const fetchRoutes   = ()       => api.get('/routes').then(r => r.data)
export const fetchCustomers= (params) => api.get('/customers', { params }).then(r => r.data)
export const analyzeRoute  = (body)   => api.post('/analyze-route', body).then(r => r.data)
export const optimizeRoute = (body)   => api.post('/optimize-route', body).then(r => r.data)