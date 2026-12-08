import { useEffect, useMemo, useState } from 'react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AlertTriangle, RefreshCw } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { JsonContractInspector } from '@/components/shared/JsonContractInspector'
import { SortableTable, type ColumnDef } from '@/components/shared/SortableTable'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Card, CardDescription, CardHeader, CardPanel, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { useAppState } from '@/context/AppStateContext'
import { api } from '@/lib/api'
import {
  formatMoney,
  formatPct,
  formatSignedPct,
  PROPERTY_TYPES,
  TYPE_LABEL_MAP,
} from '@/lib/format'
import type { DistrictSummary, IndexPoint } from '@/types/fairvalue'

type IndexScale = 'index' | 'log_index'

function IndexTooltip({
  active,
  payload,
  scale,
}: {
  active?: boolean
  payload?: ReadonlyArray<{ payload?: IndexPoint }>
  scale: IndexScale
}) {
  if (!active || !payload?.length || !payload[0]?.payload) return null
  const pt = payload[0].payload
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <div className="font-mono-tech font-semibold">{pt.month}</div>
      <div className="mt-1 space-y-0.5 tabular-nums">
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">
            {scale === 'index' ? 'Index (base=100)' : 'log_index'}
          </span>
          <span className="font-mono-tech font-semibold">
            {scale === 'index' ? pt.index.toFixed(2) : pt.log_index.toFixed(4)}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Secondary</span>
          <span className="font-mono-tech text-muted-foreground">
            {scale === 'index'
              ? `log=${pt.log_index.toFixed(4)}`
              : `idx=${pt.index.toFixed(2)}`}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">n_window</span>
          <span className="font-mono-tech">{pt.n_window.toLocaleString('en-GB')}</span>
        </div>
      </div>
    </div>
  )
}

function WindowTooltip({
  active,
  payload,
}: {
  active?: boolean
  payload?: ReadonlyArray<{ payload?: IndexPoint }>
}) {
  if (!active || !payload?.length || !payload[0]?.payload) return null
  const pt = payload[0].payload
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-1.5 text-xs text-popover-foreground shadow-md">
      <span className="font-mono-tech">{pt.month}</span>:{' '}
      <span className="font-mono-tech font-semibold tabular-nums">
        n_window={pt.n_window.toLocaleString('en-GB')}
      </span>
    </div>
  )
}

export function DevAreaIndexView() {
  const {
    areas,
    explorerBorough,
    setExplorerBorough,
    explorerType,
    setExplorerType,
  } = useAppState()

  const [scale, setScale] = useState<IndexScale>('index')
  const [reloadTick, setReloadTick] = useState(0)
  const [fetchState, setFetchState] = useState<{
    key: string
    data: IndexPoint[]
    error: string | null
  } | null>(null)

  const matchingDistricts = useMemo(() => {
    if (!areas?.districts || !explorerBorough) return []
    return areas.districts.filter(
      (d) => d.lad_name === explorerBorough && d.property_type === explorerType,
    )
  }, [areas, explorerBorough, explorerType])

  const currentLad = useMemo(() => {
    if (!areas) return ''
    const byBorough = areas.boroughs.find((b) => b.lad_name === explorerBorough)
    if (byBorough) return byBorough.lad
    return matchingDistricts[0]?.lad ?? ''
  }, [areas, explorerBorough, matchingDistricts])

  const requestKey = currentLad ? `${currentLad}|${explorerType}|${reloadTick}` : ''

  useEffect(() => {
    if (!requestKey || !currentLad) return
    let active = true
    api
      .indexSeries(currentLad, explorerType)
      .then((res) => {
        if (!active) return
        setFetchState({ key: requestKey, data: res, error: null })
      })
      .catch((err) => {
        if (!active) return
        setFetchState({
          key: requestKey,
          data: [],
          error: err instanceof Error ? err.message : 'Unable to fetch area index series.',
        })
      })
    return () => {
      active = false
    }
  }, [requestKey, currentLad, explorerType])

  const seriesLoading = Boolean(requestKey && fetchState?.key !== requestKey)
  const series = useMemo(
    () => (requestKey && fetchState?.key === requestKey ? fetchState.data : []),
    [requestKey, fetchState],
  )
  const seriesError = requestKey && fetchState?.key === requestKey ? fetchState.error : null

  const summaryRow = matchingDistricts[0] ?? null

  const avgWindow = useMemo(() => {
    if (series.length === 0) return null
    const sum = series.reduce((acc, p) => acc + p.n_window, 0)
    return Math.round(sum / series.length)
  }, [series])

  const districtColumns = useMemo<ColumnDef<DistrictSummary>[]>(
    () => [
      {
        key: 'district',
        header: 'District',
        type: 'text',
        sortValue: (row) => row.district,
        render: (row) => (
          <span className="font-mono-tech text-xs font-semibold text-foreground">
            {row.district}
          </span>
        ),
      },
      {
        key: 'price_mid',
        header: 'Price Mid',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.price_mid,
        render: (row) => (
          <span className="font-mono-tech text-xs font-medium tabular-nums">
            {formatMoney(row.price_mid)}
          </span>
        ),
      },
      {
        key: 'band_80',
        header: '80% Band (lo80..hi80)',
        type: 'number',
        align: 'right',
        sortValue: (row) =>
          row.hi80 != null && row.lo80 != null ? row.hi80 - row.lo80 : null,
        render: (row) => (
          <span className="font-mono-tech text-xs text-muted-foreground tabular-nums">
            {formatMoney(row.lo80)} – {formatMoney(row.hi80)}
          </span>
        ),
      },
      {
        key: 'yield_mid',
        header: 'Gross Yield Mid',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.yield_mid,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(row.yield_mid, 2)}
          </span>
        ),
      },
      {
        key: 'imd_decile',
        header: 'IMD Decile',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.imd_decile,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {row.imd_decile != null ? row.imd_decile.toFixed(1) : '–'}
          </span>
        ),
      },
      {
        key: 'n_sales_12m',
        header: 'Sales (12m)',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.n_sales_12m,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {row.n_sales_12m != null ? row.n_sales_12m.toLocaleString('en-GB') : '–'}
          </span>
        ),
      },
      {
        key: 'dist_km',
        header: 'Dist (km)',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.dist_km,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {row.dist_km != null ? `${row.dist_km.toFixed(1)} km` : '–'}
          </span>
        ),
      },
    ],
    [],
  )

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-foreground">
            Local Area Price Index (Contract 3) &amp; District Scorecard
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Past-only trailing local index by local authority and property type (Rung B), paired
            with district-level fair bands, yield, and deprivation metrics.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="font-mono-tech">
            GET /index
          </Badge>
          {currentLad && (
            <Badge variant="secondary" className="font-mono-tech">
              lad={currentLad}
            </Badge>
          )}
        </div>
      </div>

      <Card className="border border-border">
        <CardPanel>
          <div className="grid grid-cols-1 items-end gap-4 md:grid-cols-12">
            <div className="space-y-1.5 md:col-span-6">
              <Label htmlFor="ml-explorer-borough">Borough / Local Authority (lad_name)</Label>
              <select
                id="ml-explorer-borough"
                value={explorerBorough}
                onChange={(e) => setExplorerBorough(e.target.value)}
                disabled={!areas?.boroughs?.length}
                className="h-9 w-full rounded-lg border border-input bg-background px-3 text-sm text-foreground outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/30"
              >
                {!areas?.boroughs?.length ? (
                  <option value="">Loading boroughs...</option>
                ) : (
                  areas.boroughs.map((b) => (
                    <option key={b.lad} value={b.lad_name}>
                      {b.lad_name} ({b.lad})
                    </option>
                  ))
                )}
              </select>
            </div>

            <div className="space-y-1.5 md:col-span-6">
              <Label>Property Type (D / S / T / F)</Label>
              <div className="grid grid-cols-4 gap-1.5">
                {PROPERTY_TYPES.map((pt) => {
                  const active = explorerType === pt.code
                  return (
                    <button
                      key={pt.code}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setExplorerType(pt.code)}
                      className={`flex h-9 items-center justify-center gap-1 rounded-lg border px-2 text-xs font-medium transition-colors ${
                        active
                          ? 'border-primary bg-primary/12 text-foreground'
                          : 'border-input bg-background text-muted-foreground hover:bg-accent/50'
                      }`}
                    >
                      <span className="font-mono-tech font-semibold">{pt.code}</span>
                      <span className="hidden sm:inline truncate">{pt.label.split(' ')[0]}</span>
                    </button>
                  )
                })}
              </div>
            </div>
          </div>
        </CardPanel>
      </Card>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Card className="border border-border p-4">
          <div className="text-xs text-muted-foreground">Appreciation (5y / yr)</div>
          <div
            className="mt-1 font-mono-tech text-2xl font-semibold tabular-nums"
            style={{
              color:
                summaryRow?.appreciation != null && summaryRow.appreciation >= 0
                  ? 'var(--telemetry-positive)'
                  : 'var(--telemetry-negative)',
            }}
          >
            {formatSignedPct(summaryRow?.appreciation)}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            Annualized trailing index growth
          </div>
        </Card>

        <Card className="border border-border p-4">
          <div className="text-xs text-muted-foreground">Volatility (sd yearly)</div>
          <div className="mt-1 font-mono-tech text-2xl font-semibold tabular-nums text-foreground">
            {formatPct(summaryRow?.volatility)}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            Standard deviation of YoY index changes
          </div>
        </Card>

        <Card className="border border-border p-4">
          <div className="text-xs text-muted-foreground">Growth (12m)</div>
          <div
            className="mt-1 font-mono-tech text-2xl font-semibold tabular-nums"
            style={{
              color:
                summaryRow?.growth_1y != null && summaryRow.growth_1y >= 0
                  ? 'var(--telemetry-positive)'
                  : 'var(--telemetry-negative)',
            }}
          >
            {formatSignedPct(summaryRow?.growth_1y)}
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            {explorerBorough || 'Selected borough'} ({TYPE_LABEL_MAP[explorerType]})
          </div>
        </Card>
      </div>

      <Card className="border border-border">
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="text-base">
                Contract 3 Monthly Area Index ({explorerBorough || '–'} / {explorerType})
              </CardTitle>
              <CardDescription>
                Strictly past-only trailing median shrunk toward borough level, paired with monthly
                trailing window sample counts (<span className="font-mono-tech">n_window</span>).
              </CardDescription>
            </div>

            <div className="flex items-center gap-1 rounded-lg border border-border bg-muted p-0.5">
              <button
                type="button"
                aria-pressed={scale === 'index'}
                onClick={() => setScale('index')}
                className={`rounded-md px-2.5 py-1 font-mono-tech text-xs font-medium transition-colors ${
                  scale === 'index'
                    ? 'bg-background text-foreground shadow-xs'
                    : 'text-muted-foreground hover:text-foreground'
                }`}
              >
                index (base=100)
              </button>
              <button
                type="button"
                aria-pressed={scale === 'log_index'}
                onClick={() => setScale('log_index')}
                className={`rounded-md px-2.5 py-1 font-mono-tech text-xs font-medium transition-colors ${
                  scale === 'log_index'
                    ? 'bg-background text-foreground shadow-xs'
                    : 'text-muted-foreground hover:text-foreground'
                }`}
              >
                log_index
              </button>
            </div>
          </div>
        </CardHeader>
        <CardPanel className="space-y-4">
          {seriesLoading ? (
            <div className="flex h-72 items-center justify-center text-sm text-muted-foreground">
              Loading Contract 3 series for <span className="ml-1 font-mono-tech">{currentLad}</span>
              ...
            </div>
          ) : seriesError ? (
            <Alert variant="warning">
              <AlertIcon>
                <AlertTriangle />
              </AlertIcon>
              <AlertTitle>Index series unavailable</AlertTitle>
              <AlertDescription className="flex flex-wrap items-center justify-between gap-3">
                <span>{seriesError}</span>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setReloadTick((n) => n + 1)}
                >
                  <RefreshCw className="mr-1.5 size-3.5" />
                  Retry
                </Button>
              </AlertDescription>
            </Alert>
          ) : series.length === 0 ? (
            <div className="flex h-64 items-center justify-center text-sm text-muted-foreground">
              No index observations available for this borough and property type.
            </div>
          ) : (
            <>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={series} margin={{ top: 10, right: 16, left: 4, bottom: 4 }}>
                    <defs>
                      <linearGradient id="areaIndexGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="var(--telemetry-accent)" stopOpacity={0.28} />
                        <stop offset="95%" stopColor="var(--telemetry-accent)" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
                    <XAxis
                      dataKey="month"
                      stroke="var(--border)"
                      tick={{
                        fill: 'var(--muted-foreground)',
                        fontSize: 11,
                        fontFamily: 'var(--font-mono)',
                      }}
                      minTickGap={32}
                    />
                    <YAxis
                      domain={['auto', 'auto']}
                      stroke="var(--border)"
                      tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                      tickFormatter={(v: number) =>
                        scale === 'index' ? v.toFixed(0) : v.toFixed(2)
                      }
                    />
                    <ReferenceLine
                      y={scale === 'index' ? 100 : 0}
                      stroke="var(--muted-foreground)"
                      strokeDasharray="4 4"
                      strokeOpacity={0.7}
                    />
                    <Tooltip content={<IndexTooltip scale={scale} />} />
                    <Area
                      type="monotone"
                      dataKey={scale}
                      stroke="var(--telemetry-accent)"
                      strokeWidth={2}
                      fill="url(#areaIndexGrad)"
                      isAnimationActive={false}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>

              <div>
                <div className="mb-1 flex items-center justify-between text-xs text-muted-foreground">
                  <span>
                    Trailing Window Sample Size (<span className="font-mono-tech">n_window</span>)
                  </span>
                  {avgWindow !== null && (
                    <span className="font-mono-tech tabular-nums">
                      mean={avgWindow.toLocaleString('en-GB')} sales/window
                    </span>
                  )}
                </div>
                <div className="h-32 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={series} margin={{ top: 4, right: 16, left: 4, bottom: 4 }}>
                      <CartesianGrid
                        strokeDasharray="3 3"
                        vertical={false}
                        stroke="var(--border)"
                      />
                      <XAxis
                        dataKey="month"
                        stroke="var(--border)"
                        tick={{
                          fill: 'var(--muted-foreground)',
                          fontSize: 10,
                          fontFamily: 'var(--font-mono)',
                        }}
                        minTickGap={36}
                      />
                      <YAxis
                        stroke="var(--border)"
                        tick={{ fill: 'var(--muted-foreground)', fontSize: 10 }}
                      />
                      {avgWindow !== null && (
                        <ReferenceLine
                          y={avgWindow}
                          stroke="var(--muted-foreground)"
                          strokeDasharray="3 3"
                          strokeOpacity={0.7}
                        />
                      )}
                      <Tooltip content={<WindowTooltip />} />
                      <Bar
                        dataKey="n_window"
                        fill="var(--telemetry-positive)"
                        fillOpacity={0.65}
                        radius={[2, 2, 0, 0]}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </>
          )}
        </CardPanel>
      </Card>

      <Card className="border border-border">
        <CardHeader className="pb-2">
          <CardTitle className="text-base">
            District Scorecard in {explorerBorough || 'Selected Borough'} (
            {TYPE_LABEL_MAP[explorerType] ?? explorerType})
          </CardTitle>
          <CardDescription>
            {matchingDistricts.length} postcode districts matched in Contract 5 scorecard table.
          </CardDescription>
        </CardHeader>
        <CardPanel>
          <SortableTable
            caption={`District scorecard for ${explorerBorough} (${explorerType})`}
            rows={matchingDistricts}
            columns={districtColumns}
            rowKey={(row) => `${row.district}-${row.property_type}`}
            initialSortKey="price_mid"
            initialSortDir="asc"
            emptyMessage="No district scorecard rows for this borough and property type combination."
          />
        </CardPanel>
      </Card>

      <JsonContractInspector
        title="Contract 3: GET /index"
        endpoint={
          currentLad
            ? `GET /index?lad=${encodeURIComponent(currentLad)}&property_type=${explorerType}`
            : 'GET /index'
        }
        responsePayload={series.length > 0 ? series.slice(-12) : undefined}
      />
    </div>
  )
}
