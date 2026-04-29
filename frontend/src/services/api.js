import axios from 'axios'

const api = axios.create({
  // Use env var if set (absolute URL), otherwise use Vite proxy (/api)
  baseURL: import.meta.env.VITE_API_BASE || '/api',
  timeout: 60000,
})

api.interceptors.response.use(
  (res) => res,
  (err) => {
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