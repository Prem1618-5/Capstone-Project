import L from 'leaflet'
import { useEffect, useMemo } from 'react'
import { Circle, CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet'
import {
  formatExactCurrency,
  formatMoney,
  formatPct,
  formatSignedPct,
  plainSteadinessLabel,
  TYPE_LABEL_MAP,
} from '@/lib/format'
import type { OptimizeOption, PropertyTypeCode } from '@/types/fairvalue'

export interface CatchmentMapProps {
  options: OptimizeOption[]
  mode: 'user' | 'ml'
  selectedDistrict?: string | null
  onSelectDistrict?: (option: OptimizeOption) => void
  height?: number
}

const CHARING_CROSS: [number, number] = [51.508, -0.1281]

const TYPE_STYLES: Record<
  PropertyTypeCode,
  { stroke: string; fill: string; label: string }
> = {
  F: { stroke: '#0369a1', fill: '#0ea5e9', label: 'Flat / maisonette' },
  T: { stroke: '#0f766e', fill: '#14b8a6', label: 'Terraced' },
  S: { stroke: '#b45309', fill: '#f59e0b', label: 'Semi-detached' },
  D: { stroke: '#b91c1c', fill: '#ef4444', label: 'Detached' },
}

interface PlottedOption {
  option: OptimizeOption
  lat: number
  lon: number
}

function MapBoundsSync({ plotted }: { plotted: PlottedOption[] }) {
  const map = useMap()

  const signature = useMemo(
    () => plotted.map((p) => `${p.option.district}:${p.option.property_type}:${p.lat.toFixed(4)},${p.lon.toFixed(4)}`).join('|'),
    [plotted],
  )

  useEffect(() => {
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches

    if (plotted.length === 0) {
      map.setView(CHARING_CROSS, 9, { animate: !reduced })
      return
    }

    const bounds = L.latLngBounds(plotted.map((p) => [p.lat, p.lon] as [number, number]))
    map.fitBounds(bounds, {
      padding: [36, 36],
      maxZoom: 12,
      animate: !reduced,
    })
  }, [map, signature, plotted])

  return null
}

export function CatchmentMap({
  options,
  mode,
  selectedDistrict,
  onSelectDistrict,
  height = 400,
}: CatchmentMapProps) {
  const plotted = useMemo<PlottedOption[]>(() => {
    const valid = options.filter(
      (opt): opt is OptimizeOption & { lat: number; lon: number } =>
        opt.lat != null &&
        opt.lon != null &&
        Number.isFinite(opt.lat) &&
        Number.isFinite(opt.lon),
    )

    const counts = new Map<string, number>()
    for (const opt of valid) {
      const key = `${opt.lat.toFixed(4)},${opt.lon.toFixed(4)}`
      counts.set(key, (counts.get(key) ?? 0) + 1)
    }

    const seen = new Map<string, number>()
    return valid.map((opt) => {
      const key = `${opt.lat.toFixed(4)},${opt.lon.toFixed(4)}`
      const total = counts.get(key) ?? 1
      const index = seen.get(key) ?? 0
      seen.set(key, index + 1)

      if (total <= 1) {
        return { option: opt, lat: opt.lat, lon: opt.lon }
      }

      const angle = (index * 2 * Math.PI) / total
      const offset = 0.0022
      return {
        option: opt,
        lat: opt.lat + Math.sin(angle) * offset,
        lon: opt.lon + Math.cos(angle) * offset * 1.45,
      }
    })
  }, [options])

  return (
    <figure className="flex flex-col gap-2.5 rounded-xl border border-border bg-card p-3">
      <div
        className="relative w-full overflow-hidden rounded-lg border border-border"
        style={{ height }}
      >
        <MapContainer
          center={CHARING_CROSS}
          zoom={9}
          scrollWheelZoom={false}
          style={{ height: '100%', width: '100%' }}
        >
          <TileLayer
            attribution='&copy; OpenStreetMap contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          <MapBoundsSync plotted={plotted} />

          <Circle
            center={CHARING_CROSS}
            radius={50000}
            pathOptions={{
              color: mode === 'ml' ? '#0284c7' : '#0e5a4a',
              weight: 1.5,
              dashArray: '6 6',
              fillColor: mode === 'ml' ? '#0284c7' : '#0e5a4a',
              fillOpacity: 0.04,
            }}
          />

          {plotted.map(({ option: opt, lat, lon }) => {
            const style = TYPE_STYLES[opt.property_type] ?? TYPE_STYLES.F
            const isSelected = Boolean(selectedDistrict && selectedDistrict === opt.district)
            const steadiness = plainSteadinessLabel(opt.volatility)

            return (
              <CircleMarker
                key={`${opt.rank}-${opt.district}-${opt.property_type}`}
                center={[lat, lon]}
                radius={isSelected ? 10 : 7}
                pathOptions={{
                  color: isSelected ? '#0f172a' : style.stroke,
                  weight: isSelected ? 3 : 1.75,
                  fillColor: style.fill,
                  fillOpacity: isSelected ? 0.95 : 0.8,
                }}
                eventHandlers={{
                  click: () => onSelectDistrict?.(opt),
                }}
              >
                <Popup>
                  <div className="min-w-48 space-y-1.5 text-xs text-slate-900">
                    <div className="flex items-baseline justify-between gap-2 border-b border-slate-200 pb-1">
                      <span
                        className={
                          mode === 'ml'
                            ? 'font-mono-tech text-sm font-semibold text-slate-900'
                            : 'text-sm font-semibold tabular-nums text-slate-900'
                        }
                      >
                        {opt.district}
                      </span>
                      <span className="text-slate-600">
                        {TYPE_LABEL_MAP[opt.property_type] ?? opt.property_type}
                      </span>
                    </div>
                    <p className="font-medium text-slate-700">{opt.lad_name}</p>

                    {mode === 'user' ? (
                      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 pt-0.5 tabular-nums">
                        <dt className="text-slate-600">Typical price</dt>
                        <dd className="text-right font-semibold">{formatMoney(opt.price_mid, false)}</dd>
                        <dt className="text-slate-600">Est. yield</dt>
                        <dd className="text-right font-semibold">{formatPct(opt.yield_mid)}</dd>
                        <dt className="text-slate-600">1y change</dt>
                        <dd className="text-right font-semibold">{formatSignedPct(opt.growth_1y)}</dd>
                        <dt className="text-slate-600">Price pattern</dt>
                        <dd className="text-right font-medium">{steadiness.label}</dd>
                        <dt className="text-slate-600">Distance</dt>
                        <dd className="text-right">
                          {opt.dist_km != null ? `${opt.dist_km.toFixed(1)} km` : '–'}
                        </dd>
                      </dl>
                    ) : (
                      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 pt-0.5 tabular-nums">
                        <dt className="text-slate-600">Score</dt>
                        <dd className="text-right font-semibold">{opt.total_score.toFixed(3)}</dd>
                        <dt className="text-slate-600">Robustness</dt>
                        <dd className="text-right font-semibold">{formatPct(opt.robustness, 0)}</dd>
                        <dt className="text-slate-600">Pareto</dt>
                        <dd className="text-right font-semibold">{opt.pareto ? 'Yes' : 'No'}</dd>
                        <dt className="text-slate-600">IMD decile</dt>
                        <dd className="text-right font-semibold">
                          {opt.imd_decile != null ? `${opt.imd_decile}/10` : '–'}
                        </dd>
                        <dt className="text-slate-600">Mid price</dt>
                        <dd className="text-right">{formatExactCurrency(opt.price_mid)}</dd>
                      </dl>
                    )}
                  </div>
                </Popup>
              </CircleMarker>
            )
          })}
        </MapContainer>
      </div>

      <figcaption className="flex flex-wrap items-center justify-between gap-2 px-1 text-xs text-muted-foreground">
        <div className="flex flex-wrap items-center gap-3">
          {(Object.keys(TYPE_STYLES) as PropertyTypeCode[]).map((code) => {
            const item = TYPE_STYLES[code]
            return (
              <span key={code} className="inline-flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className="inline-block size-2.5 rounded-full border"
                  style={{ backgroundColor: item.fill, borderColor: item.stroke }}
                />
                <span>{item.label}</span>
              </span>
            )
          })}
        </div>
        <span className="tabular-nums">
          50 km catchment from Charing Cross ({plotted.length} plotted)
        </span>
      </figcaption>
    </figure>
  )
}
