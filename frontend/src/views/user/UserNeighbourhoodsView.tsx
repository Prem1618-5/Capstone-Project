import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, ChevronDown } from 'lucide-react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from 'recharts'
import { Button } from '@/components/arc/button/button'
import { SortableTable, type ColumnDef } from '@/components/shared/SortableTable'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { useAppState } from '@/context/AppStateContext'
import { api } from '@/lib/api'
import {
  PROPERTY_TYPES,
  formatMoney,
  formatPct,
  formatSignedPct,
  plainNeighbourhoodLabel,
  plainSteadinessLabel,
} from '@/lib/format'
import { cn } from '@/lib/utils'
import type { DistrictSummary, IndexPoint, PropertyProfile, PropertyTypeCode } from '@/types/fairvalue'

interface ChartPoint extends IndexPoint {
  label: string
  changeSinceStartPct: number
}

const EMPTY_SERIES: IndexPoint[] = []

function formatMonthShort(ym: string): string {
  const m = /^(\d{4})-(\d{2})$/.exec(ym.trim())
  if (!m) return ym
  const dt = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, 1))
  return new Intl.DateTimeFormat('en-GB', {
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(dt)
}

function formatAxisTick(ym: string): string {
  const m = /^(\d{4})-(\d{2})$/.exec(ym.trim())
  if (!m) return ym
  return m[1]
}

function MarketTrendTooltip({
  active,
  payload,
}: {
  active?: boolean
  payload?: TooltipContentProps<number, string>['payload']
}) {
  if (!active || !payload || payload.length === 0) return null
  const point = payload[0]?.payload as ChartPoint | undefined
  if (!point) return null

  const signed =
    point.changeSinceStartPct >= 0
      ? `+${point.changeSinceStartPct.toFixed(0)}%`
      : `${point.changeSinceStartPct.toFixed(0)}%`

  return (
    <div className="rounded-lg border border-border bg-card px-3.5 py-2.5 shadow-sm text-xs space-y-1">
      <p className="font-semibold text-foreground">{point.label}</p>
      <p className="text-muted-foreground tabular-nums">
        Price level:{' '}
        <span className="font-semibold text-foreground">{point.index.toFixed(1)}</span>{' '}
        <span>({signed} since start)</span>
      </p>
    </div>
  )
}

export function UserNeighbourhoodsView() {
  const {
    areas,
    explorerBorough,
    setExplorerBorough,
    explorerType,
    setExplorerType,
    profile,
    setProfile,
    runPredict,
    setUserTab,
  } = useAppState()

  const [fetchState, setFetchState] = useState<{
    key: string
    series: IndexPoint[]
    error: string | null
  }>({ key: '', series: [], error: null })
  const [checkingDistrict, setCheckingDistrict] = useState<string | null>(null)

  const sortedBoroughs = useMemo(
    () =>
      [...(areas?.boroughs ?? [])].sort((a, b) =>
        a.lad_name.localeCompare(b.lad_name),
      ),
    [areas],
  )

  const activeBorough = useMemo(() => {
    if (!sortedBoroughs.length) return null
    return (
      sortedBoroughs.find((b) => b.lad_name === explorerBorough) ?? sortedBoroughs[0]
    )
  }, [sortedBoroughs, explorerBorough])

  const requestKey = activeBorough ? `${activeBorough.lad}:${explorerType}` : ''
  const seriesLoading = Boolean(requestKey) && fetchState.key !== requestKey
  const series = fetchState.key === requestKey ? fetchState.series : EMPTY_SERIES
  const seriesError = fetchState.key === requestKey ? fetchState.error : null

  useEffect(() => {
    if (!activeBorough) return
    const key = `${activeBorough.lad}:${explorerType}`
    let active = true
    api
      .indexSeries(activeBorough.lad, explorerType)
      .then((res) => {
        if (!active) return
        setFetchState({ key, series: res, error: null })
      })
      .catch((err) => {
        if (!active) return
        setFetchState({
          key,
          series: [],
          error:
            err instanceof Error
              ? err.message
              : 'Unable to load price history for this borough.',
        })
      })

    return () => {
      active = false
    }
  }, [activeBorough, explorerType])

  const chartData = useMemo<ChartPoint[]>(() => {
    if (!series.length) return []
    const base = series[0].index > 0 ? series[0].index : 100
    return series.map((pt) => ({
      ...pt,
      label: formatMonthShort(pt.month),
      changeSinceStartPct: ((pt.index / base) - 1) * 100,
    }))
  }, [series])

  const boroughDistricts = useMemo(() => {
    if (!areas?.districts || !activeBorough) return []
    return areas.districts.filter(
      (d) => d.lad === activeBorough.lad && d.property_type === explorerType,
    )
  }, [areas, activeBorough, explorerType])

  const summary = useMemo(() => {
    const first =
      boroughDistricts.find(
        (d) => d.appreciation != null || d.volatility != null || d.growth_1y != null,
      ) ?? boroughDistricts[0]
    return {
      appreciation: first?.appreciation ?? null,
      volatility: first?.volatility ?? null,
      growth1y: first?.growth_1y ?? null,
    }
  }, [boroughDistricts])

  const steadiness = plainSteadinessLabel(summary.volatility)
  const activeTypeLabel =
    PROPERTY_TYPES.find((t) => t.code === explorerType)?.userLabel ?? 'Home'

  const handleCheckHomeInDistrict = useCallback(
    async (row: DistrictSummary) => {
      setCheckingDistrict(row.district)
      try {
        const sample = areas?.sample_postcodes.find((s) => s.district === row.district)
        let targetPostcode = sample?.postcode ?? ''

        if (!targetPostcode) {
          const suggestions = await api.searchLocations(row.district, 15)
          const pcMatch = suggestions.find(
            (s) => s.kind === 'postcode' && (s.district === row.district || !s.district),
          )
          if (pcMatch) {
            targetPostcode = pcMatch.value
          }
        }

        const nextProfile: PropertyProfile = {
          ...profile,
          postcode: targetPostcode || row.district,
          property_type: row.property_type,
          tenure: row.property_type === 'F' ? 'L' : 'F',
          previous_price: null,
          previous_date: null,
          asking_price: null,
        }
        setProfile(nextProfile)
        setUserTab('home-price')
        if (targetPostcode) {
          void runPredict(nextProfile)
        }
      } catch {
        setProfile({
          ...profile,
          postcode: row.district,
          property_type: row.property_type,
          tenure: row.property_type === 'F' ? 'L' : 'F',
        })
        setUserTab('home-price')
      } finally {
        setCheckingDistrict(null)
      }
    },
    [areas, profile, runPredict, setProfile, setUserTab],
  )

  const districtColumns = useMemo<ColumnDef<DistrictSummary>[]>(
    () => [
      {
        key: 'district',
        header: 'Area code',
        type: 'text',
        sortValue: (row: DistrictSummary) => row.district,
        render: (row: DistrictSummary) => (
          <div>
            <div className="font-semibold text-foreground">{row.district}</div>
            <div className="text-xs text-muted-foreground">
              {plainNeighbourhoodLabel(row.imd_decile, row.neighbourhood_score)}
            </div>
          </div>
        ),
      },
      {
        key: 'price_mid',
        header: 'Typical price',
        type: 'number',
        align: 'right',
        sortValue: (row: DistrictSummary) => row.price_mid,
        render: (row: DistrictSummary) => (
          <span className="font-semibold tabular-nums text-foreground">
            {formatMoney(row.price_mid)}
          </span>
        ),
      },
      {
        key: 'range',
        header: 'Typical range',
        type: 'number',
        align: 'right',
        sortValue: (row: DistrictSummary) => row.lo80,
        render: (row: DistrictSummary) => (
          <span className="tabular-nums text-muted-foreground">
            {formatMoney(row.lo80)} to {formatMoney(row.hi80)}
          </span>
        ),
      },
      {
        key: 'yield_mid',
        header: 'Estimated return',
        type: 'number',
        align: 'right',
        sortValue: (row: DistrictSummary) => row.yield_mid,
        render: (row: DistrictSummary) => (
          <span className="tabular-nums text-foreground">{formatPct(row.yield_mid)}</span>
        ),
      },
      {
        key: 'n_sales_12m',
        header: 'Recent sales',
        type: 'number',
        align: 'right',
        sortValue: (row: DistrictSummary) => row.n_sales_12m,
        render: (row: DistrictSummary) => (
          <span className="tabular-nums text-muted-foreground">
            {row.n_sales_12m != null ? row.n_sales_12m.toLocaleString('en-GB') : '–'}
          </span>
        ),
      },
      {
        key: 'action',
        header: 'Check',
        sortable: false,
        align: 'right',
        render: (row: DistrictSummary) => (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            loading={checkingDistrict === row.district}
            onClick={() => void handleCheckHomeInDistrict(row)}
          >
            Check a home
          </Button>
        ),
      },
    ],
    [checkingDistrict, handleCheckHomeInDistrict],
  )

  return (
    <div className="space-y-6">
      <header className="max-w-2xl space-y-1.5">
        <h1 className="font-display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
          Explore London boroughs and districts
        </h1>
        <p className="text-base text-muted-foreground leading-relaxed">
          Compare long-term local price movements, price steadiness, and postcode district prices
          side by side.
        </p>
      </header>

      <div className="rounded-xl border border-border bg-card p-5 grid grid-cols-1 lg:grid-cols-12 gap-5 items-end">
        <div className="lg:col-span-5 space-y-1.5">
          <label
            htmlFor="user-borough-select"
            className="block text-sm font-medium text-foreground"
          >
            Borough or local council
          </label>
          <div className="relative">
            <select
              id="user-borough-select"
              value={activeBorough?.lad_name ?? ''}
              onChange={(e) => setExplorerBorough(e.target.value)}
              disabled={!sortedBoroughs.length}
              className="h-10 w-full appearance-none rounded-lg border border-input bg-background pl-3.5 pr-9 text-sm font-medium text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {sortedBoroughs.map((b) => (
                <option key={b.lad} value={b.lad_name}>
                  {b.lad_name}
                </option>
              ))}
            </select>
            <ChevronDown
              aria-hidden="true"
              className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 size-4 text-muted-foreground"
            />
          </div>
        </div>

        <fieldset className="lg:col-span-7 space-y-1.5">
          <legend className="text-sm font-medium text-foreground">Home type</legend>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {PROPERTY_TYPES.map((item) => {
              const selected = explorerType === item.code
              return (
                <label
                  key={item.code}
                  className={cn(
                    'flex cursor-pointer items-center justify-center rounded-lg border px-3 py-2 text-center text-sm font-medium transition-colors',
                    selected
                      ? 'border-primary bg-accent text-accent-foreground'
                      : 'border-border bg-background text-foreground hover:bg-muted/60',
                  )}
                >
                  <input
                    type="radio"
                    name="user-explorer-type"
                    value={item.code}
                    checked={selected}
                    onChange={() => setExplorerType(item.code as PropertyTypeCode)}
                    className="sr-only"
                  />
                  <span>{item.userLabel}</span>
                </label>
              )
            })}
          </div>
        </fieldset>
      </div>

      {activeBorough && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="rounded-xl border border-border bg-card p-5 space-y-1">
              <p className="text-sm font-medium text-muted-foreground">
                5-year growth (per year)
              </p>
              <p className="font-display text-3xl font-semibold tabular-nums text-foreground">
                {formatSignedPct(summary.appreciation)}
              </p>
              <p className="text-xs text-muted-foreground">
                Average annual price change for {activeTypeLabel.toLowerCase()}s
              </p>
            </div>

            <div className="rounded-xl border border-border bg-card p-5 space-y-1">
              <p className="text-sm font-medium text-muted-foreground">Price steadiness</p>
              <p className="font-display text-3xl font-semibold text-foreground">
                {steadiness.label}
              </p>
              <p className="text-xs text-muted-foreground tabular-nums">
                {summary.volatility != null
                  ? `Typical yearly swing around ${formatPct(summary.volatility)}`
                  : 'Not enough historical data to rate swings'}
              </p>
            </div>

            <div className="rounded-xl border border-border bg-card p-5 space-y-1">
              <p className="text-sm font-medium text-muted-foreground">Past 12 months</p>
              <p className="font-display text-3xl font-semibold tabular-nums text-foreground">
                {formatSignedPct(summary.growth1y)}
              </p>
              <p className="text-xs text-muted-foreground">
                Recent yearly price movement across {activeBorough.lad_name}
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-border bg-card p-6 space-y-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div className="space-y-1">
                <h2 className="text-lg sm:text-xl font-semibold text-foreground">
                  Market trend over time in {activeBorough.lad_name}
                </h2>
                <p className="text-sm text-muted-foreground">
                  Relative price change for {activeTypeLabel.toLowerCase()}s (first month = 100).
                  Historical sales summary, not a forecast.
                </p>
              </div>
              {chartData.length > 0 && (
                <span className="text-xs text-muted-foreground tabular-nums">
                  {chartData[0].label} to {chartData[chartData.length - 1].label}
                </span>
              )}
            </div>

            {seriesError && (
              <Alert variant="error">
                <AlertIcon>
                  <AlertTriangle />
                </AlertIcon>
                <AlertTitle>Unable to load price trend</AlertTitle>
                <AlertDescription>{seriesError}</AlertDescription>
              </Alert>
            )}

            {seriesLoading && (
              <div className="h-[300px] w-full rounded-lg bg-muted animate-pulse" />
            )}

            {!seriesLoading && !seriesError && chartData.length > 0 && (
              <div className="h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData} margin={{ top: 10, right: 12, left: 0, bottom: 4 }}>
                    <defs>
                      <linearGradient id="user-area-trend-fill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="var(--telemetry-accent)" stopOpacity={0.24} />
                        <stop offset="95%" stopColor="var(--telemetry-accent)" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke="var(--border)"
                    />
                    <XAxis
                      dataKey="month"
                      tickFormatter={formatAxisTick}
                      minTickGap={42}
                      tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
                      axisLine={{ stroke: 'var(--border)' }}
                      tickLine={false}
                    />
                    <YAxis
                      domain={['auto', 'auto']}
                      width={46}
                      tickFormatter={(v) => String(Math.round(Number(v)))}
                      tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      content={(props) => (
                        <MarketTrendTooltip active={props.active} payload={props.payload} />
                      )}
                    />
                    <Area
                      type="monotone"
                      dataKey="index"
                      stroke="var(--telemetry-accent)"
                      strokeWidth={2.25}
                      fill="url(#user-area-trend-fill)"
                      activeDot={{
                        r: 4.5,
                        fill: 'var(--telemetry-accent)',
                        stroke: 'var(--card)',
                        strokeWidth: 2,
                      }}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-border bg-card p-6 space-y-4">
            <div className="space-y-1">
              <h2 className="text-lg sm:text-xl font-semibold text-foreground">
                Postcode districts in {activeBorough.lad_name}
              </h2>
              <p className="text-sm text-muted-foreground">
                Compare typical prices and estimated rental returns across local districts, or
                check a sample home directly.
              </p>
            </div>

            <SortableTable
              caption={`Postcode districts in ${activeBorough.lad_name}`}
              rows={boroughDistricts}
              columns={districtColumns}
              rowKey={(row: DistrictSummary) => `${row.district}-${row.property_type}`}
              initialSortKey="price_mid"
              initialSortDir="asc"
              emptyMessage={`No recent ${activeTypeLabel.toLowerCase()} sales records found in ${activeBorough.lad_name}. Try another home type.`}
            />
          </div>
        </>
      )}
    </div>
  )
}
