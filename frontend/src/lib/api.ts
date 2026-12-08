import type {
  AreasResponse,
  IndexPoint,
  InfoResponse,
  LocationSuggestion,
  MLDiagnosticsResponse,
  OptimizeRequest,
  OptimizeResponse,
  PredictResponse,
  PropertyProfile,
  PropertyTypeCode,
  RentResponse,
} from '@/types/fairvalue'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') detail = body.detail
    } catch {
      // keep status text
    }
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}

export const api = {
  health: () => requestJson<{ status: string; version: string }>('/health'),
  info: () => requestJson<InfoResponse>('/info'),
  areas: () => requestJson<AreasResponse>('/areas'),
  searchLocations: (q: string, limit = 8) =>
    requestJson<LocationSuggestion[]>(
      `/locations/search?q=${encodeURIComponent(q)}&limit=${limit}`,
    ),
  predict: (profile: PropertyProfile) =>
    requestJson<PredictResponse>('/predict', {
      method: 'POST',
      body: JSON.stringify(profile),
    }),
  rent: (params: { postcode?: string; lad?: string }) => {
    const qs = new URLSearchParams()
    if (params.postcode) qs.set('postcode', params.postcode)
    if (params.lad) qs.set('lad', params.lad)
    return requestJson<RentResponse>(`/rent?${qs.toString()}`)
  },
  scorecard: (district: string, propertyType: PropertyTypeCode) =>
    requestJson<Record<string, any>>(
      `/scorecard?district=${encodeURIComponent(district)}&property_type=${propertyType}`,
    ),
  optimize: (req: OptimizeRequest) =>
    requestJson<OptimizeResponse>('/optimize', {
      method: 'POST',
      body: JSON.stringify(req),
    }),
  indexSeries: (lad: string, propertyType: PropertyTypeCode) =>
    requestJson<IndexPoint[]>(
      `/index?lad=${encodeURIComponent(lad)}&property_type=${propertyType}`,
    ),
  mlDiagnostics: () => requestJson<MLDiagnosticsResponse>('/ml/diagnostics'),
}
