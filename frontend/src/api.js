async function j(res) {
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body.error || `Request failed (${res.status})`)
  return body
}
const post = (url, body, method = 'POST') => fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) }).then(j)
export const createAnalysis = (form) => fetch('/api/analyses', { method: 'POST', body: form }).then(j)
export const getAnalysis = (id) => fetch(`/api/analyses/${id}`).then(j)
export const approve = (id, payload) => post(`/api/analyses/${id}/approve`, payload)
export const saveInsights = (id, narrative) => post(`/api/analyses/${id}/insights`, narrative, 'PUT')
export const reviseInsights = (id, instruction) => post(`/api/analyses/${id}/insights/revise`, { instruction })
export const approveInsights = (id) => post(`/api/analyses/${id}/insights/approve`)
export const saveReport = (id, name) => post(`/api/analyses/${id}/save`, { name })
export const listReports = () => fetch('/api/reports').then(j)
export const chat = (id, question, sources) => post(`/api/analyses/${id}/chat`, { question, sources })
export const health = () => fetch('/api/health').then(j)
export const dl = (id, kind) => `/api/analyses/${id}/download/${kind}`
