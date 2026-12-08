import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { AlertTriangle, Info } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { LocationAutocomplete } from '@/components/shared/LocationAutocomplete'
import { SortableTable, type ColumnDef } from '@/components/shared/SortableTable'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { useAppState } from '@/context/AppStateContext'
import {
  PROPERTY_TYPES,
  SERVICE_TYPE_NAME_MAP,
  formatExactCurrency,
  formatMoney,
  formatPct,
} from '@/lib/format'
import { cn } from '@/lib/utils'
import type {
  LocationSuggestion,
  PropertyTypeCode,
  RentRow,
  SamplePostcode,
} from '@/types/fairvalue'

function normalizePostcodeKey(pc: string): string {
  return pc.replace(/\s+/g, '').toUpperCase()
}

function friendlyCategoryName(category: string): string {
  if (category === 'Flat/maisonette') return 'Flat or apartment'
  if (category === 'Terraced') return 'Terraced house'
  if (category === 'Semi-detached') return 'Semi-detached house'
  if (category === 'Detached') return 'Detached house'
  if (category === 'All') return 'All home sizes'
  return category
}

function formatMonthYear(ym: string | undefined): string | null {
  if (!ym) return null
  const m = /^(\d{4})-(\d{2})$/.exec(ym.trim())
  if (!m) return null
  const dt = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, 1))
  return new Intl.DateTimeFormat('en-GB', {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(dt)
}

export function UserRentReturnView() {
  const {
    areas,
    info,
    profile,
    prediction,
    rentPostcode,
    setRentPostcode,
    rentData,
    rentScorecard,
    rentLoading,
    rentError,
    runRent,
  } = useAppState()

  const [selectedType, setSelectedType] = useState<PropertyTypeCode>(profile.property_type)
  const [formHint, setFormHint] = useState<string | null>(null)

  useEffect(() => {
    if (!rentData && !rentLoading && !rentError && rentPostcode.trim()) {
      void runRent(rentPostcode, selectedType)
    }
  }, [rentData, rentLoading, rentError, rentPostcode, runRent, selectedType])

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    const clean = rentPostcode.trim()
    if (!clean) {
      setFormHint('Enter a postcode inside Greater London or nearby commuter towns.')
      return
    }
    setFormHint(null)
    setRentPostcode(clean)
    void runRent(clean, selectedType)
  }

  const handlePickSample = (sample: SamplePostcode) => {
    setFormHint(null)
    setSelectedType(sample.suggested_type)
    setRentPostcode(sample.postcode)
    void runRent(sample.postcode, sample.suggested_type)
  }

  const handleSelectSuggestion = (suggestion: LocationSuggestion) => {
    if (suggestion.kind === 'postcode') {
      setFormHint(null)
      setRentPostcode(suggestion.value)
      void runRent(suggestion.value, selectedType)
      return
    }
    const matchingSample = areas?.sample_postcodes.find(
      (s) =>
        (suggestion.district && s.district === suggestion.district) ||
        (suggestion.lad && s.lad === suggestion.lad),
    )
    if (matchingSample) {
      setFormHint(`Showing local rents using ${matchingSample.postcode} in ${matchingSample.lad_name}.`)
      setRentPostcode(matchingSample.postcode)
      void runRent(matchingSample.postcode, selectedType)
      return
    }
    setFormHint('Enter a full street postcode (for example, SW11 6AA) to look up borough rents.')
    setRentPostcode(suggestion.value)
  }

  const handleSelectType = (nextType: PropertyTypeCode) => {
    setSelectedType(nextType)
    if (rentPostcode.trim()) {
      void runRent(rentPostcode, nextType)
    }
  }

  const maxBedroomRent = useMemo(() => {
    if (!rentData?.by_bedroom.length) return 3000
    const values = rentData.by_bedroom
      .map((r) => r.uq ?? r.median ?? r.lq ?? 0)
      .filter((v) => v > 0)
    return values.length ? Math.max(...values) : 3000
  }, [rentData])

  const typeColumns = useMemo<ColumnDef<RentRow>[]>(
    () => [
      {
        key: 'category',
        header: 'Home type',
        type: 'text',
        sortValue: (row: RentRow) => friendlyCategoryName(row.category),
        render: (row: RentRow) => {
          const isCurrent = row.category === SERVICE_TYPE_NAME_MAP[selectedType]
          return (
            <span className="inline-flex items-center gap-2 font-medium text-foreground">
              <span>{friendlyCategoryName(row.category)}</span>
              {isCurrent && (
                <span className="rounded bg-accent px-1.5 py-0.5 text-xs font-medium text-accent-foreground">
                  Selected
                </span>
              )}
            </span>
          )
        },
      },
      {
        key: 'lq',
        header: 'Lower end',
        type: 'number',
        align: 'right',
        sortValue: (row: RentRow) => row.lq,
        render: (row: RentRow) => (
          <span className="tabular-nums text-muted-foreground">
            {formatExactCurrency(row.lq)}
          </span>
        ),
      },
      {
        key: 'median',
        header: 'Typical',
        type: 'number',
        align: 'right',
        sortValue: (row: RentRow) => row.median,
        render: (row: RentRow) => (
          <span className="font-semibold tabular-nums text-foreground">
            {formatExactCurrency(row.median)}
          </span>
        ),
      },
      {
        key: 'uq',
        header: 'Higher end',
        type: 'number',
        align: 'right',
        sortValue: (row: RentRow) => row.uq,
        render: (row: RentRow) => (
          <span className="tabular-nums text-muted-foreground">
            {formatExactCurrency(row.uq)}
          </span>
        ),
      },
    ],
    [selectedType],
  )

  const matchingHomeEstimate = useMemo(() => {
    if (!prediction || !rentData) return null
    const samePc =
      normalizePostcodeKey(prediction.postcode) === normalizePostcodeKey(rentPostcode)
    const sameType = profile.property_type === selectedType
    if (!samePc || !sameType) return null
    const rentRow = rentData.by_type.find(
      (r) => r.category === SERVICE_TYPE_NAME_MAP[selectedType],
    )
    if (!rentRow || !rentRow.median) return null
    return {
      low: rentRow.lq && prediction.hi80 > 0 ? (rentRow.lq * 12) / prediction.hi80 : null,
      mid: prediction.point > 0 ? (rentRow.median * 12) / prediction.point : null,
      high: rentRow.uq && prediction.lo80 > 0 ? (rentRow.uq * 12) / prediction.lo80 : null,
      basis: `Based on your ${friendlyCategoryName(SERVICE_TYPE_NAME_MAP[selectedType]).toLowerCase()} estimate of ${formatMoney(prediction.point)} in ${prediction.postcode} (typical range ${formatMoney(prediction.lo80)} to ${formatMoney(prediction.hi80)}).`,
    }
  }, [prediction, rentData, rentPostcode, profile.property_type, selectedType])

  const scorecardReturn = useMemo(() => {
    if (matchingHomeEstimate) return matchingHomeEstimate
    if (!rentScorecard || rentScorecard.property_type !== selectedType) return null
    const low = typeof rentScorecard.yield_low === 'number' ? rentScorecard.yield_low : null
    const mid = typeof rentScorecard.yield_mid === 'number' ? rentScorecard.yield_mid : null
    const high = typeof rentScorecard.yield_high === 'number' ? rentScorecard.yield_high : null
    const priceMid =
      typeof rentScorecard.price_mid === 'number' ? rentScorecard.price_mid : null
    const district =
      typeof rentScorecard.district === 'string' ? rentScorecard.district : 'this area'
    if (low == null && mid == null && high == null) return null
    return {
      low,
      mid,
      high,
      basis: `Based on a typical ${friendlyCategoryName(SERVICE_TYPE_NAME_MAP[selectedType]).toLowerCase()} price of ${formatMoney(priceMid)} in district ${district}.`,
    }
  }, [matchingHomeEstimate, rentScorecard, selectedType])

  const latestRentMonth = formatMonthYear(
    typeof info?.meta?.rent_meta?.pipr_latest_month === 'string'
      ? info.meta.rent_meta.pipr_latest_month
      : undefined,
  )

  return (
    <div className="space-y-6">
      <header className="max-w-2xl space-y-1.5">
        <h1 className="font-display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
          Rent and rental return guide
        </h1>
        <p className="text-base text-muted-foreground leading-relaxed">
          See typical monthly rents across the local borough and estimate gross annual returns
          before ownership and letting expenses.
        </p>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <aside className="lg:col-span-4 lg:sticky lg:top-28">
          <form
            onSubmit={handleSubmit}
            className="rounded-xl border border-border bg-card p-5 space-y-5 shadow-xs"
            noValidate
          >
            <LocationAutocomplete
              id="user-rent-postcode"
              label="Postcode"
              value={rentPostcode}
              onChange={(v: string) => {
                setFormHint(null)
                setRentPostcode(v)
              }}
              onSelectSuggestion={handleSelectSuggestion}
              samplePostcodes={areas?.sample_postcodes}
              onPickSample={handlePickSample}
              placeholder="e.g. SW11 6AA"
              hint={formHint ?? 'Shows official monthly rent ranges for the postcode’s borough'}
              required
            />

            <fieldset className="space-y-2">
              <legend className="text-sm font-medium text-foreground">
                Home type for return estimate
              </legend>
              <div className="grid grid-cols-2 gap-2">
                {PROPERTY_TYPES.map((item) => {
                  const selected = selectedType === item.code
                  return (
                    <label
                      key={item.code}
                      className={cn(
                        'flex cursor-pointer items-center justify-center rounded-lg border px-3 py-2.5 text-center text-sm font-medium transition-colors',
                        selected
                          ? 'border-primary bg-accent text-accent-foreground'
                          : 'border-border bg-background text-foreground hover:bg-muted/60',
                      )}
                    >
                      <input
                        type="radio"
                        name="user-rent-type"
                        value={item.code}
                        checked={selected}
                        onChange={() => handleSelectType(item.code)}
                        className="sr-only"
                      />
                      <span>{item.userLabel}</span>
                    </label>
                  )
                })}
              </div>
            </fieldset>

            <Button
              type="submit"
              variant="primary"
              size="lg"
              className="w-full"
              loading={rentLoading}
            >
              Check local rents
            </Button>

            {rentError && (
              <Alert variant="error">
                <AlertIcon>
                  <AlertTriangle />
                </AlertIcon>
                <AlertTitle>Unable to load borough rents</AlertTitle>
                <AlertDescription>{rentError}</AlertDescription>
              </Alert>
            )}
          </form>
        </aside>

        <section className="lg:col-span-8 min-w-0 space-y-6" aria-live="polite">
          {rentLoading && !rentData && (
            <div className="rounded-xl border border-border bg-card p-6 space-y-4 animate-pulse">
              <div className="h-6 w-1/2 rounded bg-muted" />
              <div className="h-44 w-full rounded bg-muted" />
              <div className="h-36 w-full rounded bg-muted" />
            </div>
          )}

          {rentData && (
            <>
              <div className="rounded-xl border border-border bg-card p-6 space-y-5">
                <div className="space-y-1.5 border-b border-border pb-4">
                  <h2 className="text-xl sm:text-2xl font-semibold text-foreground">
                    Typical monthly rent in {rentData.lad_name}
                  </h2>
                  <p className="text-sm text-muted-foreground max-w-prose">
                    Based on official Office for National Statistics rental figures
                    {latestRentMonth ? ` updated to ${latestRentMonth}` : ''}. These represent broad
                    borough ranges across homes of varying size and condition.
                  </p>
                </div>

                <div className="space-y-3">
                  <h3 className="text-base font-semibold text-foreground">
                    By number of bedrooms
                  </h3>
                  <div className="divide-y divide-border/80 border border-border rounded-lg overflow-hidden">
                    {rentData.by_bedroom.map((row) => {
                      const lo = row.lq ?? 0
                      const mid = row.median ?? 0
                      const hi = row.uq ?? 0
                      const leftPct = maxBedroomRent > 0 ? (lo / maxBedroomRent) * 100 : 0
                      const spanPct =
                        maxBedroomRent > 0 ? Math.max(2, ((hi - lo) / maxBedroomRent) * 100) : 0
                      const midPct = maxBedroomRent > 0 ? (mid / maxBedroomRent) * 100 : 0

                      return (
                        <div
                          key={row.category}
                          className="grid grid-cols-1 sm:grid-cols-12 items-center gap-3 px-4 py-3 bg-background/40"
                        >
                          <div className="sm:col-span-3 text-sm font-medium text-foreground">
                            {friendlyCategoryName(row.category)}
                          </div>

                          <div className="sm:col-span-4 hidden sm:block">
                            <div className="relative h-2.5 w-full rounded-full bg-muted">
                              {hi > lo && (
                                <div
                                  className="absolute top-0 h-full rounded-full bg-primary/25 border border-primary/40"
                                  style={{
                                    left: `${Math.min(100, leftPct)}%`,
                                    width: `${Math.min(100 - leftPct, spanPct)}%`,
                                  }}
                                />
                              )}
                              {mid > 0 && (
                                <div
                                  className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 size-3 rounded-full bg-primary ring-2 ring-card"
                                  style={{ left: `${Math.min(98, Math.max(2, midPct))}%` }}
                                />
                              )}
                            </div>
                          </div>

                          <div className="sm:col-span-5 grid grid-cols-3 gap-2 text-right tabular-nums text-sm">
                            <div>
                              <span className="block text-[11px] text-muted-foreground sm:hidden">
                                Lower end
                              </span>
                              <span className="text-muted-foreground">
                                {formatExactCurrency(row.lq)}
                              </span>
                            </div>
                            <div>
                              <span className="block text-[11px] text-muted-foreground sm:hidden">
                                Typical
                              </span>
                              <span className="font-semibold text-foreground">
                                {formatExactCurrency(row.median)}
                              </span>
                            </div>
                            <div>
                              <span className="block text-[11px] text-muted-foreground sm:hidden">
                                Higher end
                              </span>
                              <span className="text-muted-foreground">
                                {formatExactCurrency(row.uq)}
                              </span>
                            </div>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                  <div className="hidden sm:grid sm:grid-cols-12 px-4 text-xs text-muted-foreground">
                    <div className="col-span-7" />
                    <div className="col-span-5 grid grid-cols-3 gap-2 text-right">
                      <span>Lower end</span>
                      <span className="font-medium text-foreground">Typical</span>
                      <span>Higher end</span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-border bg-card p-6 space-y-4">
                <div className="space-y-1">
                  <h3 className="text-lg font-semibold text-foreground">
                    By home type in {rentData.lad_name}
                  </h3>
                  <p className="text-sm text-muted-foreground">
                    Monthly rent ranges across each property type in the borough.
                  </p>
                </div>

                <SortableTable
                  caption="Monthly borough rents by home type"
                  rows={rentData.by_type}
                  columns={typeColumns}
                  rowKey={(row: RentRow) => row.category}
                  initialSortKey="median"
                  initialSortDir="asc"
                  emptyMessage="Home-type rent figures are not available for this borough."
                />
              </div>

              <div className="rounded-xl border border-border bg-card p-6 space-y-5">
                <div className="space-y-1">
                  <h3 className="text-lg font-semibold text-foreground">
                    Estimated annual rental return
                  </h3>
                  <p className="text-sm text-muted-foreground max-w-prose">
                    {scorecardReturn?.basis ??
                      'Enter a postcode inside the catchment and select a home type to view estimated rental returns.'}
                  </p>
                </div>

                {scorecardReturn ? (
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="rounded-lg border border-border bg-muted/35 p-4 space-y-1">
                      <p className="text-xs font-medium text-muted-foreground">Lower estimate</p>
                      <p className="text-2xl font-semibold tabular-nums text-foreground">
                        {formatPct(scorecardReturn.low)}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Lower borough rent with a higher purchase price
                      </p>
                    </div>
                    <div className="rounded-lg border border-primary/40 bg-accent/45 p-4 space-y-1">
                      <p className="text-xs font-medium text-accent-foreground">Typical return</p>
                      <p className="font-display text-3xl font-semibold tabular-nums text-foreground">
                        {formatPct(scorecardReturn.mid)}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Typical annual rent divided by estimated home value
                      </p>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/35 p-4 space-y-1">
                      <p className="text-xs font-medium text-muted-foreground">Higher estimate</p>
                      <p className="text-2xl font-semibold tabular-nums text-foreground">
                        {formatPct(scorecardReturn.high)}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Higher borough rent with a lower purchase price
                      </p>
                    </div>
                  </div>
                ) : (
                  <Alert variant="info">
                    <AlertIcon>
                      <Info />
                    </AlertIcon>
                    <AlertTitle>No return comparison for this combination</AlertTitle>
                    <AlertDescription>
                      There are too few recent sales of this home type in this postcode district to
                      calculate a reliable purchase benchmark. Try another home type.
                    </AlertDescription>
                  </Alert>
                )}

                <Alert variant="warning">
                  <AlertIcon>
                    <AlertTriangle />
                  </AlertIcon>
                  <AlertTitle>Gross figures exclude real landlord costs</AlertTitle>
                  <AlertDescription>
                    Annual rental returns shown here are before letting agent fees, ground rent and
                    service charges, routine repairs, empty weeks between tenancies, insurance,
                    income tax, and mortgage interest. Real net income is typically 1 to 3 percentage
                    points lower.
                  </AlertDescription>
                </Alert>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
