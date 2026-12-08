import { useMemo, useState, type FormEvent } from 'react'
import { AlertTriangle, Check, CheckSquare, MapPin } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { CatchmentMap } from '@/components/shared/CatchmentMap'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Slider } from '@/components/ui/slider'
import { Switch } from '@/components/ui/switch'
import { useAppState } from '@/context/AppStateContext'
import {
  PROPERTY_TYPES,
  formatExactCurrency,
  formatMoney,
  formatPct,
  formatSignedPct,
  plainNeighbourhoodLabel,
  plainSteadinessLabel,
} from '@/lib/format'
import { cn } from '@/lib/utils'
import type {
  CriterionWeights,
  OptimizeOption,
  OptimizeRequest,
  PropertyTypeCode,
} from '@/types/fairvalue'

interface PriorityPreset {
  id: string
  label: string
  description: string
  weights: CriterionWeights
}

const PRIORITY_PRESETS: PriorityPreset[] = [
  {
    id: 'balanced',
    label: 'Balanced',
    description: 'Equal weight on rental income, value growth, amenities, and steady prices.',
    weights: { appreciation: 1.0, yield: 1.0, neighbourhood: 1.0, stability: 1.0 },
  },
  {
    id: 'rental-income',
    label: 'Best rental income',
    description: 'Prioritises areas where typical rent goes furthest relative to home price.',
    weights: { appreciation: 0.5, yield: 3.0, neighbourhood: 0.75, stability: 0.75 },
  },
  {
    id: 'long-term-growth',
    label: 'Long-term growth',
    description: 'Focuses on districts with stronger 5-year home price appreciation.',
    weights: { appreciation: 3.0, yield: 0.75, neighbourhood: 0.75, stability: 0.5 },
  },
  {
    id: 'steadiest',
    label: 'Steadiest neighbourhoods',
    description: 'Favours calmer local price histories with smaller year-to-year swings.',
    weights: { appreciation: 0.75, yield: 0.75, neighbourhood: 1.0, stability: 3.0 },
  },
  {
    id: 'amenities',
    label: 'Strongest local amenities',
    description: 'Highlights areas with higher-rated local services, schools, and environment.',
    weights: { appreciation: 0.75, yield: 0.75, neighbourhood: 3.0, stability: 1.0 },
  },
]

const BUDGET_CHIPS: { label: string; value: number }[] = [
  { label: '£350k', value: 350_000 },
  { label: '£450k', value: 450_000 },
  { label: '£600k', value: 600_000 },
  { label: '£850k', value: 850_000 },
  { label: '£1.2m', value: 1_200_000 },
]

function detectPresetId(weights: CriterionWeights): string {
  const match = PRIORITY_PRESETS.find(
    (p) =>
      Math.abs(p.weights.appreciation - weights.appreciation) < 0.05 &&
      Math.abs(p.weights.yield - weights.yield) < 0.05 &&
      Math.abs(p.weights.neighbourhood - weights.neighbourhood) < 0.05 &&
      Math.abs(p.weights.stability - weights.stability) < 0.05,
  )
  return match?.id ?? 'balanced'
}

function friendlyOptionType(code: PropertyTypeCode, rawName?: string): string {
  const found = PROPERTY_TYPES.find((t) => t.code === code)
  if (found) return found.userLabel
  return rawName ?? code
}

function sanitizeBuyerFlag(flag: string): string {
  if (flag.startsWith('Thin evidence:')) {
    return flag.replace('Thin evidence:', 'Fewer recent sales:')
  }
  if (flag.includes('more volatile')) {
    return 'Prices here have moved up and down more than most nearby areas.'
  }
  if (flag.includes('Wide fair-price band:')) {
    return 'Wide local price spread: consider an independent RICS survey or valuation.'
  }
  return flag
}

function sanitizeChecklistItem(item: string): string {
  if (item.startsWith('Gross yield ignores')) {
    return 'Estimated annual return ignores buying fees, service charges, repairs, empty weeks, taxes, and mortgage costs — check your net return first.'
  }
  if (item.includes('price bands')) {
    return item.replace('price bands', 'typical price ranges')
  }
  return sanitizeBuyerFlag(item)
}

export function UserAreaFinderView() {
  const {
    optimizeRequest,
    setOptimizeRequest,
    optimizeResult,
    optimizeLoading,
    optimizeError,
    runOptimize,
    setExplorerBorough,
    setExplorerType,
    setUserTab,
  } = useAppState()

  const [budgetDraft, setBudgetDraft] = useState<string | null>(null)
  const [selectedDistrict, setSelectedDistrict] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)

  const budgetInput = budgetDraft ?? String(optimizeRequest.budget)
  const selectedPresetId = detectPresetId(optimizeRequest.weights)

  const effectiveSelectedDistrict = useMemo(() => {
    if (!optimizeResult?.options.length) return null
    if (
      selectedDistrict &&
      optimizeResult.options.some((o) => o.district === selectedDistrict)
    ) {
      return selectedDistrict
    }
    return optimizeResult.options[0].district
  }, [optimizeResult, selectedDistrict])

  const refineAreaRating = optimizeRequest.min_imd_decile != null

  const togglePropertyType = (code: PropertyTypeCode) => {
    setFormError(null)
    const exists = optimizeRequest.property_types.includes(code)
    const nextTypes = exists
      ? optimizeRequest.property_types.filter((t) => t !== code)
      : [...optimizeRequest.property_types, code]
    setOptimizeRequest({ ...optimizeRequest, property_types: nextTypes })
  }

  const handleSelectPreset = (preset: PriorityPreset) => {
    setOptimizeRequest({ ...optimizeRequest, weights: preset.weights })
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    setFormError(null)

    const parsedBudget = Number(budgetInput)
    if (!Number.isFinite(parsedBudget) || parsedBudget < 50_000) {
      setFormError('Enter a budget of at least £50,000 to search areas.')
      return
    }
    if (optimizeRequest.property_types.length === 0) {
      setFormError('Select at least one home type to include in your search.')
      return
    }

    const activePreset =
      PRIORITY_PRESETS.find((p) => p.id === selectedPresetId) ?? PRIORITY_PRESETS[0]

    const nextReq: OptimizeRequest = {
      ...optimizeRequest,
      budget: parsedBudget,
      weights: activePreset.weights,
      portfolio_budget: null,
    }
    setBudgetDraft(null)
    setOptimizeRequest(nextReq)
    void runOptimize(nextReq)
  }

  const handleExploreBorough = (opt: OptimizeOption) => {
    setExplorerBorough(opt.lad_name)
    setExplorerType(opt.property_type)
    setUserTab('neighbourhoods')
  }

  const checklistItems = useMemo(() => {
    if (!optimizeResult?.check_before_you_decide) return []
    return optimizeResult.check_before_you_decide.map(sanitizeChecklistItem)
  }, [optimizeResult])

  return (
    <div className="space-y-6">
      <header className="max-w-2xl space-y-1.5">
        <h1 className="font-display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
          Find London areas that fit your budget
        </h1>
        <p className="text-base text-muted-foreground leading-relaxed">
          Tell us your budget, preferred home types, and what matters most. We rank London and
          commuter postcode districts using registered sales, local rents, and neighbourhood data.
        </p>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <aside className="lg:col-span-4 lg:sticky lg:top-28">
          <form
            onSubmit={handleSubmit}
            className="rounded-xl border border-border bg-card p-5 space-y-5 shadow-xs"
            noValidate
          >
            <div className="space-y-2">
              <label
                htmlFor="area-finder-budget"
                className="block text-sm font-medium text-foreground"
              >
                Maximum budget (£)
              </label>
              <Input
                id="area-finder-budget"
                type="number"
                min={50000}
                max={10000000}
                step={10000}
                value={budgetInput}
                onChange={(e) => {
                  setFormError(null)
                  const raw = e.target.value
                  setBudgetDraft(raw)
                  const n = Number(raw)
                  if (Number.isFinite(n) && n > 0) {
                    setOptimizeRequest({ ...optimizeRequest, budget: n })
                  }
                }}
                onBlur={() => setBudgetDraft(null)}
                placeholder="e.g. 450000"
              />
              <div className="flex flex-wrap gap-1.5 pt-0.5">
                {BUDGET_CHIPS.map((chip) => {
                  const active = Number(budgetInput) === chip.value
                  return (
                    <button
                      key={chip.value}
                      type="button"
                      onClick={() => {
                        setFormError(null)
                        setBudgetDraft(null)
                        setOptimizeRequest({ ...optimizeRequest, budget: chip.value })
                      }}
                      className={cn(
                        'rounded-md border px-2.5 py-1 text-xs font-medium tabular-nums transition-colors',
                        active
                          ? 'border-primary bg-accent text-accent-foreground'
                          : 'border-border bg-background text-muted-foreground hover:text-foreground hover:bg-muted/60',
                      )}
                    >
                      {chip.label}
                    </button>
                  )
                })}
              </div>
            </div>

            <fieldset className="space-y-2">
              <legend className="text-sm font-medium text-foreground">Home types</legend>
              <div className="grid grid-cols-2 gap-2">
                {PROPERTY_TYPES.map((item) => {
                  const checked = optimizeRequest.property_types.includes(item.code)
                  return (
                    <label
                      key={item.code}
                      className={cn(
                        'flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium transition-colors',
                        checked
                          ? 'border-primary bg-accent text-accent-foreground'
                          : 'border-border bg-background text-foreground hover:bg-muted/60',
                      )}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => togglePropertyType(item.code)}
                        className="sr-only"
                      />
                      <span
                        aria-hidden="true"
                        className={cn(
                          'flex size-4 shrink-0 items-center justify-center rounded border',
                          checked
                            ? 'border-primary bg-primary text-primary-foreground'
                            : 'border-input bg-background',
                        )}
                      >
                        {checked && <Check className="size-3" />}
                      </span>
                      <span className="truncate">{item.userLabel}</span>
                    </label>
                  )
                })}
              </div>
            </fieldset>

            <div className="space-y-2.5">
              <div className="flex items-baseline justify-between gap-2">
                <label
                  htmlFor="area-finder-distance"
                  className="text-sm font-medium text-foreground"
                >
                  Distance from central London
                </label>
                <span className="text-sm font-semibold tabular-nums text-primary">
                  Up to {optimizeRequest.max_distance_km} km
                </span>
              </div>
              <Slider
                id="area-finder-distance"
                min={5}
                max={50}
                step={5}
                value={optimizeRequest.max_distance_km}
                onValueChange={(val) => {
                  const next = Array.isArray(val) ? val[0] : val
                  if (typeof next === 'number' && Number.isFinite(next)) {
                    setOptimizeRequest({ ...optimizeRequest, max_distance_km: next })
                  }
                }}
              />
              <div className="flex justify-between text-xs text-muted-foreground tabular-nums">
                <span>5 km (inner)</span>
                <span>25 km</span>
                <span>50 km (commuter belt)</span>
              </div>
            </div>

            <div className="flex items-start justify-between gap-3 rounded-lg border border-border bg-muted/35 px-3.5 py-3">
              <label
                htmlFor="area-finder-conservative"
                className="text-sm text-foreground leading-snug cursor-pointer"
              >
                Ensure the upper end of the typical price range fits my budget
              </label>
              <Switch
                id="area-finder-conservative"
                checked={optimizeRequest.conservative}
                onCheckedChange={(checked) =>
                  setOptimizeRequest({ ...optimizeRequest, conservative: Boolean(checked) })
                }
              />
            </div>

            <fieldset className="space-y-2">
              <legend className="text-sm font-medium text-foreground">
                What matters most to you
              </legend>
              <div className="space-y-2">
                {PRIORITY_PRESETS.map((preset) => {
                  const selected = selectedPresetId === preset.id
                  return (
                    <label
                      key={preset.id}
                      className={cn(
                        'block cursor-pointer rounded-lg border px-3.5 py-2.5 transition-colors',
                        selected
                          ? 'border-primary bg-accent/60'
                          : 'border-border bg-background hover:bg-muted/50',
                      )}
                    >
                      <input
                        type="radio"
                        name="area-priority-preset"
                        value={preset.id}
                        checked={selected}
                        onChange={() => handleSelectPreset(preset)}
                        className="sr-only"
                      />
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-foreground">
                          {preset.label}
                        </span>
                        {selected && (
                          <span className="size-2 rounded-full bg-primary shrink-0" />
                        )}
                      </div>
                      <p className="text-xs text-muted-foreground mt-0.5 leading-relaxed">
                        {preset.description}
                      </p>
                    </label>
                  )
                })}
              </div>
            </fieldset>

            <div className="space-y-3 rounded-lg border border-border px-3.5 py-3">
              <div className="flex items-center justify-between gap-3">
                <label
                  htmlFor="area-finder-rating-toggle"
                  className="text-sm font-medium text-foreground cursor-pointer"
                >
                  Refine minimum area rating
                </label>
                <Switch
                  id="area-finder-rating-toggle"
                  checked={refineAreaRating}
                  onCheckedChange={(checked) =>
                    setOptimizeRequest({
                      ...optimizeRequest,
                      min_imd_decile: checked ? 5 : null,
                    })
                  }
                />
              </div>

              {refineAreaRating && (
                <fieldset className="grid grid-cols-2 gap-2 pt-1">
                  <legend className="sr-only">Minimum neighbourhood rating</legend>
                  {(
                    [
                      { value: 5, label: 'Balanced or higher' },
                      { value: 7, label: 'Top-rated areas' },
                    ] as const
                  ).map((tier) => {
                    const active = (optimizeRequest.min_imd_decile ?? 5) === tier.value
                    return (
                      <label
                        key={tier.value}
                        className={cn(
                          'flex cursor-pointer items-center justify-center rounded-md border px-2.5 py-1.5 text-center text-xs font-medium transition-colors',
                          active
                            ? 'border-primary bg-accent text-accent-foreground'
                            : 'border-border bg-background text-muted-foreground hover:text-foreground',
                        )}
                      >
                        <input
                          type="radio"
                          name="area-rating-tier"
                          checked={active}
                          onChange={() =>
                            setOptimizeRequest({
                              ...optimizeRequest,
                              min_imd_decile: tier.value,
                            })
                          }
                          className="sr-only"
                        />
                        <span>{tier.label}</span>
                      </label>
                    )
                  })}
                </fieldset>
              )}
            </div>

            {formError && (
              <Alert variant="error">
                <AlertIcon>
                  <AlertTriangle />
                </AlertIcon>
                <AlertTitle>Check your search choices</AlertTitle>
                <AlertDescription>{formError}</AlertDescription>
              </Alert>
            )}

            <Button
              type="submit"
              variant="primary"
              size="lg"
              className="w-full"
              loading={optimizeLoading}
            >
              Find matching areas
            </Button>

            {optimizeError && (
              <Alert variant="error">
                <AlertIcon>
                  <AlertTriangle />
                </AlertIcon>
                <AlertTitle>Unable to search areas</AlertTitle>
                <AlertDescription>{optimizeError}</AlertDescription>
              </Alert>
            )}
          </form>
        </aside>

        <section className="lg:col-span-8 min-w-0 space-y-6" aria-live="polite">
          {!optimizeResult && !optimizeLoading && (
            <div className="rounded-xl border border-border bg-card p-6 sm:p-8 space-y-5">
              <div className="max-w-xl space-y-2">
                <h2 className="font-display text-2xl font-semibold text-foreground">
                  Compare districts across London and the commuter belt
                </h2>
                <p className="text-sm sm:text-base text-muted-foreground leading-relaxed">
                  Adjust your budget, home types, and priority on the left, then select{' '}
                  <span className="font-medium text-foreground">Find matching areas</span> to see
                  where your money goes furthest on a live map.
                </p>
              </div>
              <div>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => void runOptimize()}
                  loading={optimizeLoading}
                >
                  Search with {formatMoney(optimizeRequest.budget)} budget
                </Button>
              </div>
            </div>
          )}

          {optimizeLoading && !optimizeResult && (
            <div className="rounded-xl border border-border bg-card p-6 space-y-4 animate-pulse">
              <div className="h-6 w-2/3 rounded bg-muted" />
              <div className="h-80 w-full rounded bg-muted" />
              <div className="h-44 w-full rounded bg-muted" />
            </div>
          )}

          {optimizeResult && (
            <>
              <div className="rounded-xl border border-border bg-card p-6 space-y-4">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 className="text-xl sm:text-2xl font-semibold text-foreground tabular-nums">
                    {optimizeResult.n_feasible === 0
                      ? 'No London & commuter areas match all current filters'
                      : `${optimizeResult.n_feasible} London & commuter areas fit your budget; showing top ${optimizeResult.options.length}`}
                  </h2>
                  <span className="text-xs text-muted-foreground">
                    Select any pin or card to inspect details
                  </span>
                </div>

                {optimizeResult.options.length === 0 ? (
                  <Alert variant="warning">
                    <AlertIcon>
                      <AlertTriangle />
                    </AlertIcon>
                    <AlertTitle>No postcode districts match all filters</AlertTitle>
                    <AlertDescription>
                      Try raising your budget, adding more home types, widening your distance from
                      central London, or turning off the upper-range budget buffer.
                    </AlertDescription>
                  </Alert>
                ) : (
                  <CatchmentMap
                    options={optimizeResult.options}
                    mode="user"
                    selectedDistrict={effectiveSelectedDistrict}
                    onSelectDistrict={(opt: OptimizeOption) => setSelectedDistrict(opt.district)}
                    height={360}
                  />
                )}
              </div>

              {optimizeResult.options.length > 0 && (
                <div className="space-y-3">
                  {optimizeResult.options.map((opt) => {
                    const isSelected = opt.district === effectiveSelectedDistrict
                    const steadiness = plainSteadinessLabel(opt.volatility)
                    const neighbourhoodText = plainNeighbourhoodLabel(
                      opt.imd_decile,
                      opt.neighbourhood_score,
                    )

                    return (
                      <article
                        key={`${opt.district}-${opt.property_type}`}
                        onClick={() => setSelectedDistrict(opt.district)}
                        className={cn(
                          'cursor-pointer rounded-xl border bg-card p-5 transition-colors space-y-4',
                          isSelected
                            ? 'border-primary ring-1 ring-primary/25'
                            : 'border-border hover:border-primary/40',
                        )}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                aria-pressed={isSelected}
                                onClick={(e) => {
                                  e.stopPropagation()
                                  setSelectedDistrict(opt.district)
                                }}
                                className="inline-flex items-center gap-2 rounded-md text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                              >
                                <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-md bg-primary px-2 text-xs font-semibold text-primary-foreground tabular-nums">
                                  #{opt.rank}
                                </span>
                                <span className="text-lg font-semibold text-foreground hover:underline underline-offset-2">
                                  {opt.district}, {opt.lad_name}
                                </span>
                              </button>
                              <Badge variant="secondary">
                                {friendlyOptionType(opt.property_type, opt.property_type_name)}
                              </Badge>
                            </div>
                            <p className="text-xs text-muted-foreground flex flex-wrap items-center gap-x-3 gap-y-1">
                              <span className="inline-flex items-center gap-1 tabular-nums">
                                <MapPin className="size-3.5 shrink-0" />
                                {opt.dist_km != null
                                  ? `${Math.round(opt.dist_km)} km from central London`
                                  : 'Greater London & commuter catchment'}
                              </span>
                              <span>{neighbourhoodText}</span>
                            </p>
                          </div>

                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            onClick={(e) => {
                              e.stopPropagation()
                              handleExploreBorough(opt)
                            }}
                          >
                            Explore {opt.lad_name}
                          </Button>
                        </div>

                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 border-t border-border/80 pt-3.5">
                          <div className="space-y-0.5">
                            <p className="text-xs text-muted-foreground">Typical price range</p>
                            <p className="text-sm sm:text-base font-semibold tabular-nums text-foreground">
                              {formatMoney(opt.lo80)} to {formatMoney(opt.hi80)}
                            </p>
                            <p className="text-xs text-muted-foreground tabular-nums">
                              Midpoint {formatMoney(opt.price_mid)}
                            </p>
                          </div>

                          <div className="space-y-0.5">
                            <p className="text-xs text-muted-foreground">Typical monthly rent</p>
                            <p className="text-sm sm:text-base font-semibold tabular-nums text-foreground">
                              {opt.rent_median != null
                                ? `${formatExactCurrency(opt.rent_median)} / mo`
                                : '–'}
                            </p>
                            {opt.rent_lq != null && opt.rent_uq != null && (
                              <p className="text-xs text-muted-foreground tabular-nums">
                                {formatExactCurrency(opt.rent_lq)} to{' '}
                                {formatExactCurrency(opt.rent_uq)}
                              </p>
                            )}
                          </div>

                          <div className="space-y-0.5">
                            <p className="text-xs text-muted-foreground">Estimated gross return</p>
                            <p className="text-sm sm:text-base font-semibold tabular-nums text-foreground">
                              {formatPct(opt.yield_mid)}
                            </p>
                            {opt.yield_low != null && opt.yield_high != null && (
                              <p className="text-xs text-muted-foreground tabular-nums">
                                {formatPct(opt.yield_low)} to {formatPct(opt.yield_high)}
                              </p>
                            )}
                          </div>

                          <div className="space-y-0.5">
                            <p className="text-xs text-muted-foreground">5-year growth (per year)</p>
                            <p className="text-sm sm:text-base font-semibold tabular-nums text-foreground">
                              {formatSignedPct(opt.appreciation)}
                            </p>
                            <p className="text-xs text-muted-foreground">{steadiness.label}</p>
                          </div>
                        </div>

                        {opt.flags.length > 0 && (
                          <div className="rounded-lg bg-muted/45 px-3.5 py-2.5 text-xs text-muted-foreground space-y-1">
                            {opt.flags.map((flag, i) => (
                              <p key={i}>{sanitizeBuyerFlag(flag)}</p>
                            ))}
                          </div>
                        )}
                      </article>
                    )
                  })}
                </div>
              )}

              {checklistItems.length > 0 && (
                <div className="rounded-xl border border-border bg-card p-6 space-y-3">
                  <div className="flex items-center gap-2">
                    <CheckSquare className="size-4 text-primary shrink-0" />
                    <h3 className="text-base font-semibold text-foreground">
                      Things to check before making an offer
                    </h3>
                  </div>
                  <ul className="list-disc pl-5 space-y-1.5 text-sm text-muted-foreground leading-relaxed">
                    {checklistItems.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  )
}
