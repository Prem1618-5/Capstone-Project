import { useMemo, useState, type FormEvent } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AlertTriangle, Check, ChevronDown, Info, Layers } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { CatchmentMap } from '@/components/shared/CatchmentMap'
import { JsonContractInspector } from '@/components/shared/JsonContractInspector'
import { SortableTable, type ColumnDef } from '@/components/shared/SortableTable'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Card, CardDescription, CardHeader, CardPanel, CardTitle } from '@/components/ui/card'
import {
  Collapsible,
  CollapsiblePanel,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Slider } from '@/components/ui/slider'
import { Switch } from '@/components/ui/switch'
import { useAppState } from '@/context/AppStateContext'
import {
  formatExactCurrency,
  formatMoney,
  formatPct,
  formatSignedPct,
  PROPERTY_TYPES,
  TYPE_LABEL_MAP,
} from '@/lib/format'
import type {
  CriterionWeights,
  OptimizeOption,
  OptimizeRequest,
  PropertyTypeCode,
} from '@/types/fairvalue'

const CRITERIA_META: {
  key: keyof CriterionWeights
  label: string
  hint: string
  color: string
}[] = [
  {
    key: 'appreciation',
    label: 'Appreciation',
    hint: '5y historical index CAGR',
    color: 'var(--telemetry-accent)',
  },
  {
    key: 'yield',
    label: 'Gross Yield',
    hint: 'Annualised rent / price',
    color: 'var(--telemetry-positive)',
  },
  {
    key: 'neighbourhood',
    label: 'Neighbourhood',
    hint: 'IoD 2025 percentile rank',
    color: '#8b5cf6',
  },
  {
    key: 'stability',
    label: 'Stability',
    hint: 'Inverse yearly volatility',
    color: '#d97706',
  },
]

interface ContributionDatum {
  option: string
  district: string
  total_score: number
  appreciation: number
  yield: number
  neighbourhood: number
  stability: number
}

function ContributionTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean
  payload?: ReadonlyArray<{ name?: string; value?: number; color?: string; payload?: ContributionDatum }>
  label?: string
}) {
  if (!active || !payload?.length) return null
  const total = payload[0]?.payload?.total_score
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <div className="mb-1.5 font-mono-tech font-semibold">{label}</div>
      <div className="space-y-1">
        {payload.map((entry, idx) => (
          <div key={idx} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-muted-foreground">
              <span
                className="inline-block size-2 rounded-xs"
                style={{ backgroundColor: entry.color }}
              />
              {entry.name}
            </span>
            <span className="font-mono-tech tabular-nums font-medium">
              {typeof entry.value === 'number' ? entry.value.toFixed(3) : '–'}
            </span>
          </div>
        ))}
      </div>
      {typeof total === 'number' && (
        <div className="mt-1.5 flex items-center justify-between gap-4 border-t border-border pt-1 font-medium">
          <span>Total Score</span>
          <span className="font-mono-tech tabular-nums">{total.toFixed(3)}</span>
        </div>
      )}
    </div>
  )
}

export function DevOptimizerView() {
  const {
    optimizeRequest,
    setOptimizeRequest,
    optimizeResult,
    optimizeLoading,
    optimizeError,
    runOptimize,
  } = useAppState()

  const [budgetDraft, setBudgetDraft] = useState<string | null>(null)
  const [portfolioOpen, setPortfolioOpen] = useState<boolean>(
    optimizeRequest.portfolio_budget != null,
  )
  const [usePortfolioDraft, setUsePortfolioDraft] = useState<boolean | null>(null)
  const [portfolioBudgetDraft, setPortfolioBudgetDraft] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [selectedDistrict, setSelectedDistrict] = useState<string | null>(null)
  const [lastSubmitted, setLastSubmitted] = useState<OptimizeRequest | null>(null)

  const budgetText = budgetDraft ?? String(optimizeRequest.budget)
  const usePortfolio = usePortfolioDraft ?? optimizeRequest.portfolio_budget != null
  const portfolioBudgetText =
    portfolioBudgetDraft ?? String(optimizeRequest.portfolio_budget ?? 1_200_000)
  const minImdDecile = optimizeRequest.min_imd_decile ?? 1

  const weightSum = useMemo(
    () =>
      optimizeRequest.weights.appreciation +
      optimizeRequest.weights.yield +
      optimizeRequest.weights.neighbourhood +
      optimizeRequest.weights.stability,
    [optimizeRequest.weights],
  )

  const togglePropertyType = (code: PropertyTypeCode) => {
    const next = optimizeRequest.property_types.includes(code)
      ? optimizeRequest.property_types.filter((item) => item !== code)
      : [...optimizeRequest.property_types, code]
    setOptimizeRequest({ ...optimizeRequest, property_types: next })
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    const budget = Number(budgetText.trim())
    if (!Number.isFinite(budget) || budget <= 0) {
      setFormError('Budget must be a positive GBP amount.')
      return
    }
    if (optimizeRequest.property_types.length === 0) {
      setFormError('Select at least one property type (D, S, T, or F).')
      return
    }
    if (weightSum <= 0) {
      setFormError('Assign a weight above 0.0 to at least one optimization criterion.')
      return
    }
    let parsedPortfolioBudget: number | null = null
    if (usePortfolio) {
      parsedPortfolioBudget = Number(portfolioBudgetText.trim())
      if (!Number.isFinite(parsedPortfolioBudget) || parsedPortfolioBudget <= 0) {
        setFormError('Portfolio budget must be a positive GBP amount when portfolio mode is active.')
        return
      }
    }

    setFormError(null)
    const req: OptimizeRequest = {
      ...optimizeRequest,
      budget,
      min_imd_decile: minImdDecile > 1 ? minImdDecile : null,
      portfolio_budget: parsedPortfolioBudget,
    }
    setBudgetDraft(null)
    setPortfolioBudgetDraft(null)
    setUsePortfolioDraft(null)
    setLastSubmitted(req)
    setSelectedDistrict(null)
    await runOptimize(req)
  }

  const optionColumns = useMemo<ColumnDef<OptimizeOption>[]>(
    () => [
      {
        key: 'rank',
        header: 'Rank',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.rank,
        render: (row) => (
          <span className="font-mono-tech text-xs font-semibold tabular-nums">#{row.rank}</span>
        ),
      },
      {
        key: 'district',
        header: 'District',
        type: 'text',
        sortValue: (row) => row.district,
        render: (row) => (
          <button
            type="button"
            onClick={() => setSelectedDistrict(row.district)}
            className={`font-mono-tech text-xs font-semibold underline-offset-2 hover:underline ${
              selectedDistrict === row.district ? 'text-primary' : 'text-foreground'
            }`}
          >
            {row.district}
          </button>
        ),
      },
      {
        key: 'lad_name',
        header: 'Borough',
        type: 'text',
        sortValue: (row) => row.lad_name,
        render: (row) => <span className="text-xs">{row.lad_name}</span>,
      },
      {
        key: 'property_type',
        header: 'Type',
        type: 'text',
        sortValue: (row) => row.property_type,
        render: (row) => (
          <span className="inline-flex items-center gap-1.5 text-xs">
            <Badge variant="outline" size="sm" className="font-mono-tech">
              {row.property_type}
            </Badge>
            <span className="text-muted-foreground">
              {TYPE_LABEL_MAP[row.property_type] ?? row.property_type}
            </span>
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
        header: '80% Band',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.hi80 - row.lo80,
        render: (row) => (
          <span className="font-mono-tech text-xs text-muted-foreground tabular-nums">
            {formatMoney(row.lo80)} – {formatMoney(row.hi80)}
          </span>
        ),
      },
      {
        key: 'yield_mid',
        header: 'Gross Yield',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.yield_mid,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(row.yield_low)} – {formatPct(row.yield_high)}
          </span>
        ),
      },
      {
        key: 'appreciation',
        header: '5y Growth/yr',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.appreciation,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatSignedPct(row.appreciation)}
          </span>
        ),
      },
      {
        key: 'volatility',
        header: 'Volatility',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.volatility,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(row.volatility)}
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
        key: 'total_score',
        header: 'Total Score',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.total_score,
        render: (row) => (
          <span
            className="font-mono-tech text-xs font-semibold tabular-nums"
            style={{ color: 'var(--telemetry-accent)' }}
          >
            {row.total_score.toFixed(3)}
          </span>
        ),
      },
      {
        key: 'robustness',
        header: 'Robustness %',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.robustness,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {Math.round(row.robustness * 100)}%
          </span>
        ),
      },
      {
        key: 'pareto',
        header: 'Pareto',
        type: 'text',
        align: 'right',
        sortValue: (row) => (row.pareto ? 1 : 0),
        render: (row) =>
          row.pareto ? (
            <Badge variant="success" size="sm" className="font-mono-tech">
              ✓
            </Badge>
          ) : (
            <span className="text-xs text-muted-foreground">–</span>
          ),
      },
    ],
    [selectedDistrict],
  )

  const contributionData = useMemo<ContributionDatum[]>(() => {
    if (!optimizeResult?.options) return []
    return optimizeResult.options.map((opt) => ({
      option: `#${opt.rank} ${opt.district} ${opt.property_type}`,
      district: opt.district,
      total_score: opt.total_score,
      appreciation: opt.contributions?.appreciation ?? 0,
      yield: opt.contributions?.yield ?? 0,
      neighbourhood: opt.contributions?.neighbourhood ?? 0,
      stability: opt.contributions?.stability ?? 0,
    }))
  }, [optimizeResult])

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-foreground">
            Multi-Criteria Optimizer &amp; MILP Portfolio Solver
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Contract 5 ranking over district-by-type profiles with catchment percentile scoring,
            200-draw Dirichlet robustness, Pareto frontier flags, and binary integer portfolio
            selection.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="font-mono-tech">
            POST /optimize
          </Badge>
          <Badge variant="secondary" className="font-mono-tech">
            scipy.optimize.milp
          </Badge>
        </div>
      </div>

      <Card className="border border-border">
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Contract 5 Constraints &amp; Weights</CardTitle>
          <CardDescription>
            Criterion scores are percentile-ranked over the full catchment universe before
            filtering, keeping scores invariant to budget shifts.
          </CardDescription>
        </CardHeader>
        <CardPanel>
          <form onSubmit={handleSubmit} className="space-y-5">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
              <div className="space-y-1.5 md:col-span-3">
                <Label htmlFor="ml-opt-budget">Budget (£)</Label>
                <Input
                  id="ml-opt-budget"
                  type="number"
                  min={50000}
                  step={25000}
                  value={budgetText}
                  onChange={(e) => {
                    const raw = e.target.value
                    setBudgetDraft(raw)
                    const num = Number(raw)
                    if (Number.isFinite(num) && num > 0) {
                      setOptimizeRequest({ ...optimizeRequest, budget: num })
                    }
                  }}
                  onBlur={() => setBudgetDraft(null)}
                  className="font-mono-tech tabular-nums"
                />
                <p className="text-xs text-muted-foreground">
                  {optimizeRequest.conservative
                    ? 'Applied against hi80 upper bound'
                    : 'Applied against price_mid'}
                </p>
              </div>

              <div className="space-y-1.5 md:col-span-5">
                <Label>Property Types (multi-select)</Label>
                <div className="grid grid-cols-4 gap-1.5">
                  {PROPERTY_TYPES.map((pt) => {
                    const active = optimizeRequest.property_types.includes(pt.code)
                    return (
                      <button
                        key={pt.code}
                        type="button"
                        aria-pressed={active}
                        onClick={() => togglePropertyType(pt.code)}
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

              <div className="space-y-2 md:col-span-4">
                <div className="flex items-center justify-between">
                  <Label>Max Distance from Charing Cross</Label>
                  <span className="font-mono-tech text-xs font-semibold tabular-nums">
                    {optimizeRequest.max_distance_km} km
                  </span>
                </div>
                <Slider
                  value={optimizeRequest.max_distance_km}
                  min={5}
                  max={50}
                  step={1}
                  onValueChange={(val) => {
                    const next = Array.isArray(val) ? val[0] : val
                    if (typeof next === 'number') {
                      setOptimizeRequest({ ...optimizeRequest, max_distance_km: next })
                    }
                  }}
                />
                <div className="flex justify-between font-mono-tech text-[11px] text-muted-foreground tabular-nums">
                  <span>5 km</span>
                  <span>50 km</span>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 border-t border-border pt-4 sm:grid-cols-2 lg:grid-cols-4">
              {CRITERIA_META.map((crit) => {
                const rawVal = optimizeRequest.weights[crit.key]
                const share = weightSum > 0 ? (rawVal / weightSum) * 100 : 25
                return (
                  <div
                    key={crit.key}
                    className="space-y-2 rounded-lg border border-border bg-muted/30 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Label className="text-xs">{crit.label}</Label>
                      <span className="font-mono-tech text-xs font-semibold tabular-nums">
                        {rawVal.toFixed(1)} ({share.toFixed(0)}%)
                      </span>
                    </div>
                    <Slider
                      value={rawVal}
                      min={0}
                      max={5}
                      step={0.5}
                      onValueChange={(val) => {
                        const next = Array.isArray(val) ? val[0] : val
                        if (typeof next === 'number') {
                          setOptimizeRequest({
                            ...optimizeRequest,
                            weights: { ...optimizeRequest.weights, [crit.key]: next },
                          })
                        }
                      }}
                    />
                    <p className="text-[11px] text-muted-foreground">{crit.hint}</p>
                  </div>
                )
              })}
            </div>

            <div className="grid grid-cols-1 gap-4 border-t border-border pt-4 md:grid-cols-12">
              <div className="space-y-2 md:col-span-4">
                <div className="flex items-center justify-between">
                  <Label>Minimum IMD Decile</Label>
                  <span className="font-mono-tech text-xs font-semibold tabular-nums">
                    {minImdDecile === 1 ? '1 (no filter)' : `>= ${minImdDecile}`}
                  </span>
                </div>
                <Slider
                  value={minImdDecile}
                  min={1}
                  max={10}
                  step={1}
                  onValueChange={(val) => {
                    const next = Array.isArray(val) ? val[0] : val
                    if (typeof next === 'number') {
                      setOptimizeRequest({
                        ...optimizeRequest,
                        min_imd_decile: next > 1 ? next : null,
                      })
                    }
                  }}
                />
                <p className="text-xs text-muted-foreground">
                  1 = most deprived decile (no filter), 10 = least deprived
                </p>
              </div>

              <div className="space-y-2 md:col-span-4">
                <div className="flex items-center justify-between">
                  <Label>Top Results (n_results)</Label>
                  <span className="font-mono-tech text-xs font-semibold tabular-nums">
                    {optimizeRequest.n_results}
                  </span>
                </div>
                <Slider
                  value={optimizeRequest.n_results}
                  min={3}
                  max={25}
                  step={1}
                  onValueChange={(val) => {
                    const next = Array.isArray(val) ? val[0] : val
                    if (typeof next === 'number') {
                      setOptimizeRequest({ ...optimizeRequest, n_results: next })
                    }
                  }}
                />
                <p className="text-xs text-muted-foreground">Range 3 to 25 ranked options</p>
              </div>

              <div className="flex flex-col justify-between space-y-2 md:col-span-4">
                <Label htmlFor="ml-opt-conservative">Conservative Budget Gate</Label>
                <div className="flex h-10 items-center justify-between rounded-lg border border-input bg-background/50 px-3">
                  <span className="font-mono-tech text-xs text-muted-foreground">
                    {optimizeRequest.conservative ? 'hi80 <= budget' : 'price_mid <= budget'}
                  </span>
                  <Switch
                    id="ml-opt-conservative"
                    checked={optimizeRequest.conservative}
                    onCheckedChange={(checked) =>
                      setOptimizeRequest({ ...optimizeRequest, conservative: Boolean(checked) })
                    }
                  />
                </div>
              </div>
            </div>

            <Collapsible
              open={portfolioOpen}
              onOpenChange={setPortfolioOpen}
              className="rounded-lg border border-border bg-muted/20"
            >
              <CollapsibleTrigger className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-medium text-foreground hover:bg-accent/40">
                <span className="flex items-center gap-2">
                  <Layers className="size-4 text-muted-foreground" />
                  <span>Portfolio Mode</span>
                  <Badge variant="outline" size="sm" className="font-mono-tech">
                    scipy.optimize.milp
                  </Badge>
                  {usePortfolio && (
                    <Badge variant="success" size="sm" className="font-mono-tech">
                      enabled
                    </Badge>
                  )}
                </span>
                <ChevronDown
                  className={`size-4 text-muted-foreground transition-transform ${
                    portfolioOpen ? 'rotate-180' : ''
                  }`}
                />
              </CollapsibleTrigger>
              <CollapsiblePanel>
                <div className="grid grid-cols-1 gap-4 border-t border-border p-4 md:grid-cols-12">
                  <div className="flex flex-col justify-between space-y-2 md:col-span-3">
                    <Label htmlFor="ml-use-portfolio">Solve Portfolio MILP</Label>
                    <div className="flex h-9 items-center justify-between rounded-lg border border-input bg-background px-3">
                      <span className="font-mono-tech text-xs text-muted-foreground">
                        {usePortfolio ? 'active' : 'off'}
                      </span>
                      <Switch
                        id="ml-use-portfolio"
                        checked={usePortfolio}
                        onCheckedChange={(checked) => {
                          const on = Boolean(checked)
                          setUsePortfolioDraft(on)
                          const parsed = Number(portfolioBudgetText)
                          setOptimizeRequest({
                            ...optimizeRequest,
                            portfolio_budget: on
                              ? Number.isFinite(parsed) && parsed > 0
                                ? parsed
                                : 1_200_000
                              : null,
                          })
                        }}
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5 md:col-span-3">
                    <Label htmlFor="ml-port-budget">Total Portfolio Budget (£)</Label>
                    <Input
                      id="ml-port-budget"
                      type="number"
                      min={100000}
                      step={50000}
                      disabled={!usePortfolio}
                      value={portfolioBudgetText}
                      onChange={(e) => {
                        const raw = e.target.value
                        setPortfolioBudgetDraft(raw)
                        const num = Number(raw)
                        if (usePortfolio && Number.isFinite(num) && num > 0) {
                          setOptimizeRequest({ ...optimizeRequest, portfolio_budget: num })
                        }
                      }}
                      onBlur={() => setPortfolioBudgetDraft(null)}
                      className="font-mono-tech tabular-nums"
                    />
                  </div>

                  <div className="space-y-2 md:col-span-3">
                    <div className="flex items-center justify-between">
                      <Label>Max Portfolio Size</Label>
                      <span className="font-mono-tech text-xs font-semibold tabular-nums">
                        {optimizeRequest.portfolio_size}
                      </span>
                    </div>
                    <Slider
                      value={optimizeRequest.portfolio_size}
                      min={2}
                      max={6}
                      step={1}
                      disabled={!usePortfolio}
                      onValueChange={(val) => {
                        const next = Array.isArray(val) ? val[0] : val
                        if (typeof next === 'number') {
                          setOptimizeRequest({ ...optimizeRequest, portfolio_size: next })
                        }
                      }}
                    />
                  </div>

                  <div className="space-y-2 md:col-span-3">
                    <div className="flex items-center justify-between">
                      <Label>Max per Borough (LAD)</Label>
                      <span className="font-mono-tech text-xs font-semibold tabular-nums">
                        {optimizeRequest.max_per_lad}
                      </span>
                    </div>
                    <Slider
                      value={optimizeRequest.max_per_lad}
                      min={1}
                      max={3}
                      step={1}
                      disabled={!usePortfolio}
                      onValueChange={(val) => {
                        const next = Array.isArray(val) ? val[0] : val
                        if (typeof next === 'number') {
                          setOptimizeRequest({ ...optimizeRequest, max_per_lad: next })
                        }
                      }}
                    />
                  </div>
                </div>
              </CollapsiblePanel>
            </Collapsible>

            {(formError || optimizeError) && (
              <Alert variant="warning">
                <AlertIcon>
                  <AlertTriangle />
                </AlertIcon>
                <AlertTitle>Optimizer request error</AlertTitle>
                <AlertDescription>{formError ?? optimizeError}</AlertDescription>
              </Alert>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="text-xs text-muted-foreground">
                Robustness uses 200 Dirichlet weight draws centred on normalized preferences.
              </div>
              <Button type="submit" variant="primary" size="md" loading={optimizeLoading}>
                Run optimization
              </Button>
            </div>
          </form>
        </CardPanel>
      </Card>

      {!optimizeResult && !optimizeLoading && (
        <Card className="border border-dashed border-border">
          <CardPanel className="py-8 text-center">
            <p className="text-sm font-medium text-foreground">No optimization run executed yet</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Configure budget, property types, and criterion weights above, then run optimization to
              inspect ranked districts, Pareto trade-offs, and optional MILP portfolios.
            </p>
          </CardPanel>
        </Card>
      )}

      {optimizeResult && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-3">
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span className="font-mono-tech font-semibold tabular-nums text-foreground">
                n_feasible={optimizeResult.n_feasible}
              </span>
              {optimizeResult.n_universe != null && (
                <span className="font-mono-tech text-xs text-muted-foreground tabular-nums">
                  n_universe={optimizeResult.n_universe}
                </span>
              )}
              <span className="text-muted-foreground">
                Showing top{' '}
                <span className="font-mono-tech tabular-nums text-foreground">
                  {optimizeResult.options.length}
                </span>{' '}
                ranked profiles
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {Object.entries(optimizeResult.weights).map(([k, v]) => (
                <Badge key={k} variant="outline" size="sm" className="font-mono-tech tabular-nums">
                  {k}={(Number(v) * 100).toFixed(0)}%
                </Badge>
              ))}
            </div>
          </div>

          {optimizeResult.options.length === 0 ? (
            <Alert variant="warning">
              <AlertIcon>
                <AlertTriangle />
              </AlertIcon>
              <AlertTitle>Zero feasible options</AlertTitle>
              <AlertDescription>
                No district profiles satisfy the current constraints. Increase budget, widen
                max_distance_km, include more property types, or disable conservative hi80 filtering.
              </AlertDescription>
            </Alert>
          ) : (
            <>
              <Card className="border border-border">
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">Ranked District Profiles</CardTitle>
                  <CardDescription>
                    Click any district code to focus it on the catchment map below. Pareto ✓ marks
                    non-dominated options across all 4 criteria.
                  </CardDescription>
                </CardHeader>
                <CardPanel>
                  <SortableTable
                    caption="Ranked district by property type investment options"
                    rows={optimizeResult.options}
                    columns={optionColumns}
                    rowKey={(row) => `${row.rank}-${row.district}-${row.property_type}`}
                    initialSortKey="rank"
                    initialSortDir="asc"
                  />
                </CardPanel>
              </Card>

              <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
                <Card className="border border-border xl:col-span-6">
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between gap-2">
                      <CardTitle className="text-base">Catchment Spatial Distribution</CardTitle>
                      {selectedDistrict && (
                        <Badge variant="info" size="sm" className="font-mono-tech">
                          selected={selectedDistrict}
                        </Badge>
                      )}
                    </div>
                    <CardDescription>
                      Feasible top-ranked districts relative to the 50 km Charing Cross ring.
                    </CardDescription>
                  </CardHeader>
                  <CardPanel>
                    <CatchmentMap
                      options={optimizeResult.options}
                      mode="ml"
                      selectedDistrict={selectedDistrict ?? undefined}
                      onSelectDistrict={(item: OptimizeOption | string) =>
                        setSelectedDistrict(typeof item === 'string' ? item : item.district)
                      }
                      height={380}
                    />
                  </CardPanel>
                </Card>

                <Card className="border border-border xl:col-span-6">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base">
                      Stacked Weighted Score Contributions
                    </CardTitle>
                    <CardDescription>
                      Additive decomposition of total_score across normalized criterion weights.
                    </CardDescription>
                  </CardHeader>
                  <CardPanel>
                    <div className="h-[380px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={contributionData}
                          margin={{ top: 10, right: 16, left: 4, bottom: 36 }}
                        >
                          <CartesianGrid
                            strokeDasharray="3 3"
                            vertical={false}
                            stroke="var(--border)"
                          />
                          <XAxis
                            dataKey="option"
                            stroke="var(--border)"
                            tick={{
                              fill: 'var(--muted-foreground)',
                              fontSize: 10,
                              fontFamily: 'var(--font-mono)',
                            }}
                            angle={-25}
                            textAnchor="end"
                            height={58}
                            interval={0}
                          />
                          <YAxis
                            domain={[0, 1]}
                            stroke="var(--border)"
                            tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                          />
                          <Tooltip content={<ContributionTooltip />} />
                          <Legend wrapperStyle={{ fontSize: 12 }} />
                          {CRITERIA_META.map((crit) => (
                            <Bar
                              key={crit.key}
                              dataKey={crit.key}
                              name={crit.label}
                              stackId="score"
                              fill={crit.color}
                            />
                          ))}
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </CardPanel>
                </Card>
              </div>
            </>
          )}

          {optimizeResult.portfolio && (
            <Card className="border border-border">
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-base">MILP Portfolio Solution</CardTitle>
                    <CardDescription>
                      Binary integer program maximizing sum(total_score) subject to total price,
                      cardinality, district uniqueness, and LAD cap constraints.
                    </CardDescription>
                  </div>
                  <Badge
                    variant={optimizeResult.portfolio.status === 'optimal' ? 'success' : 'warning'}
                    className="font-mono-tech"
                  >
                    status={optimizeResult.portfolio.status}
                  </Badge>
                </div>
              </CardHeader>
              <CardPanel className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="rounded-lg border border-border bg-muted/40 p-3">
                    <div className="text-xs text-muted-foreground">Allocated Capital</div>
                    <div className="mt-1 font-mono-tech text-lg font-semibold tabular-nums">
                      {formatExactCurrency(optimizeResult.portfolio.total_price)}
                    </div>
                    <div className="mt-0.5 font-mono-tech text-xs text-muted-foreground tabular-nums">
                      budget={formatExactCurrency(optimizeResult.portfolio.budget)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-muted/40 p-3">
                    <div className="text-xs text-muted-foreground">Cumulative Score</div>
                    <div
                      className="mt-1 font-mono-tech text-lg font-semibold tabular-nums"
                      style={{ color: 'var(--telemetry-accent)' }}
                    >
                      {optimizeResult.portfolio.total_score.toFixed(3)}
                    </div>
                    <div className="mt-0.5 text-xs text-muted-foreground">
                      Sum across {optimizeResult.portfolio.options.length} properties
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-muted/40 p-3">
                    <div className="text-xs text-muted-foreground">Remaining Headroom</div>
                    <div className="mt-1 font-mono-tech text-lg font-semibold tabular-nums">
                      {formatExactCurrency(
                        optimizeResult.portfolio.budget - optimizeResult.portfolio.total_price,
                      )}
                    </div>
                    <div className="mt-0.5 text-xs text-muted-foreground">
                      Solver status: {optimizeResult.portfolio.status}
                    </div>
                  </div>
                </div>

                <SortableTable
                  caption="Selected MILP portfolio properties"
                  rows={optimizeResult.portfolio.options}
                  columns={optionColumns}
                  rowKey={(row) => `port-${row.district}-${row.property_type}`}
                  emptyMessage="No feasible portfolio combination found under the given MILP constraints."
                />
              </CardPanel>
            </Card>
          )}

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <Card className="border border-border">
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Check className="size-4" style={{ color: 'var(--telemetry-positive)' }} />
                  <span>Check Before You Decide</span>
                </CardTitle>
              </CardHeader>
              <CardPanel>
                <ul className="space-y-1.5 text-xs text-muted-foreground">
                  {optimizeResult.check_before_you_decide.map((item, idx) => (
                    <li key={idx} className="flex gap-2">
                      <span className="font-mono-tech text-foreground">{idx + 1}.</span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </CardPanel>
            </Card>

            <Card className="border border-border">
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Info className="size-4 text-muted-foreground" />
                  <span>Model &amp; Data Caveats</span>
                </CardTitle>
              </CardHeader>
              <CardPanel>
                <ul className="space-y-1.5 text-xs text-muted-foreground">
                  {optimizeResult.caveats.map((item, idx) => (
                    <li key={idx} className="flex gap-2">
                      <span className="font-mono-tech text-foreground">-</span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </CardPanel>
            </Card>
          </div>
        </>
      )}

      <JsonContractInspector
        title="Contract 5: POST /optimize"
        endpoint="POST /optimize"
        requestPayload={lastSubmitted ?? optimizeRequest}
        responsePayload={optimizeResult ?? undefined}
      />
    </div>
  )
}
