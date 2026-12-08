import { useMemo, useState, type FormEvent } from 'react'
import { AlertTriangle, CheckCircle2, ChevronDown, Info } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { LocationAutocomplete } from '@/components/shared/LocationAutocomplete'
import { PriceRangeBar } from '@/components/shared/PriceRangeBar'
import { SortableTable, type ColumnDef } from '@/components/shared/SortableTable'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from '@/components/ui/collapsible'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { useAppState } from '@/context/AppStateContext'
import {
  PROPERTY_TYPES,
  SERVICE_TYPE_NAME_MAP,
  formatExactCurrency,
  formatMoney,
  formatPct,
  plainDriverCopy,
  plainPredictionWarning,
  plainQuoteMessage,
  plainQuoteVerdict,
} from '@/lib/format'
import { cn } from '@/lib/utils'
import type {
  ComparableSale,
  LocationSuggestion,
  PropertyProfile,
  PropertyTypeCode,
  SamplePostcode,
  TenureCode,
} from '@/types/fairvalue'

const EXTRA_PLAIN_DRIVERS: Record<string, string> = {
  has_saon: 'Flat or sub-unit address detail',
  paon_is_named: 'Named building or house',
  n_prev_sales: 'Number of past sales on record',
  postcode_n: 'Recent sales activity on this postcode',
  street_n: 'Recent sales activity along this street',
  sector_n: 'Recent sales activity in the immediate area',
  district_n: 'Sales activity across this postcode district',
  postcode_type_n: 'Recent sales of this home type on this postcode',
  sector_type_n: 'Recent sales of this home type nearby',
  imd_score: 'Overall local neighbourhood profile',
  imd_income: 'Local household income profile',
  imd_employment: 'Local employment profile',
  imd_education: 'Local schools and education profile',
  imd_health: 'Local health profile',
  imd_crime: 'Local safety and crime profile',
  imd_barriers: 'Access to housing and local services',
  imd_living_env: 'Local street and housing environment',
  x_km: 'Position within Greater London',
  y_km: 'Position within Greater London',
  rot30_a: 'Position within Greater London',
  rot30_b: 'Position within Greater London',
  rot60_a: 'Position within Greater London',
  rot60_b: 'Position within Greater London',
  bearing: 'Compass direction from central London',
  calendar_month: 'Seasonal market timing',
  floor_area: 'Internal floor area',
  energy_rating_num: 'Energy efficiency rating',
  habitable_rooms: 'Number of rooms',
  age_band_year: 'Approximate building era',
  epc_matched: 'Matched energy certificate record',
}

function toPlainDriverLabel(feature: string, rawLabel: string): string {
  if (EXTRA_PLAIN_DRIVERS[feature]) return EXTRA_PLAIN_DRIVERS[feature]
  return plainDriverCopy(feature, rawLabel)
}

function formatValuationMonth(ym: string): string {
  const match = /^(\d{4})-(\d{2})$/.exec(ym.trim())
  if (!match) return ym
  const year = Number(match[1])
  const month = Number(match[2])
  const dt = new Date(Date.UTC(year, month - 1, 1))
  return new Intl.DateTimeFormat('en-GB', {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(dt)
}

function formatSaleDate(isoDate: string): string {
  const dt = new Date(`${isoDate}T00:00:00Z`)
  if (Number.isNaN(dt.getTime())) return isoDate
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(dt)
}

function friendlyHomeType(codeOrName: string): string {
  const found = PROPERTY_TYPES.find((p) => p.code === codeOrName)
  if (found) return found.userLabel
  if (codeOrName === 'Flat/maisonette') return 'Flat or apartment'
  if (codeOrName === 'Terraced') return 'Terraced house'
  if (codeOrName === 'Semi-detached') return 'Semi-detached house'
  if (codeOrName === 'Detached') return 'Detached house'
  return codeOrName
}

function buildOptionalNumber(raw: string): number | null {
  const trimmed = raw.trim()
  if (!trimmed) return null
  const num = Number(trimmed)
  return Number.isFinite(num) && num > 0 ? num : null
}

export function UserHomePriceView() {
  const {
    areas,
    profile,
    setProfile,
    prediction,
    predictLoading,
    predictError,
    runPredict,
    rentData,
    rentScorecard,
    setUserTab,
    setRentPostcode,
  } = useAppState()

  const [askingInput, setAskingInput] = useState<string>(
    profile.asking_price ? String(profile.asking_price) : '',
  )
  const [prevPriceInput, setPrevPriceInput] = useState<string>(
    profile.previous_price ? String(profile.previous_price) : '',
  )
  const [prevDateInput, setPrevDateInput] = useState<string>(profile.previous_date ?? '')
  const [extrasOpen, setExtrasOpen] = useState<boolean>(
    Boolean(profile.asking_price || profile.previous_price || profile.previous_date),
  )
  const [formError, setFormError] = useState<string | null>(null)
  const [postcodeHint, setPostcodeHint] = useState<string | null>(null)
  const [resultPropertyType, setResultPropertyType] = useState<PropertyTypeCode>(
    profile.property_type,
  )

  const handlePropertyTypeChange = (nextType: PropertyTypeCode) => {
    const suggestedTenure: TenureCode = nextType === 'F' ? 'L' : 'F'
    setProfile({
      ...profile,
      property_type: nextType,
      tenure:
        (profile.property_type === 'F' && nextType !== 'F') ||
        (profile.property_type !== 'F' && nextType === 'F')
          ? suggestedTenure
          : profile.tenure,
    })
  }

  const handlePickSample = (sample: SamplePostcode) => {
    setFormError(null)
    setPostcodeHint(null)
    const nextProfile: PropertyProfile = {
      ...profile,
      postcode: sample.postcode,
      property_type: sample.suggested_type,
      tenure: sample.suggested_type === 'F' ? 'L' : 'F',
      asking_price: buildOptionalNumber(askingInput),
      previous_price: null,
      previous_date: null,
    }
    setPrevPriceInput('')
    setPrevDateInput('')
    setProfile(nextProfile)
    setResultPropertyType(sample.suggested_type)
    void runPredict(nextProfile)
  }

  const handleSelectSuggestion = (suggestion: LocationSuggestion) => {
    setFormError(null)
    if (suggestion.kind === 'postcode') {
      setPostcodeHint(null)
      setProfile({ ...profile, postcode: suggestion.value })
      return
    }
    const matchingSample = areas?.sample_postcodes.find(
      (s) =>
        (suggestion.district && s.district === suggestion.district) ||
        (suggestion.lad && s.lad === suggestion.lad),
    )
    if (matchingSample) {
      setPostcodeHint(
        `Filled an example postcode in ${matchingSample.lad_name}. Replace it with the exact postcode if you know it.`,
      )
      setProfile({ ...profile, postcode: matchingSample.postcode })
      return
    }
    setPostcodeHint(
      'Please enter a full UK postcode (for example, SW11 6AA) to value an individual home.',
    )
    setProfile({ ...profile, postcode: suggestion.value })
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    setFormError(null)

    const cleanPostcode = profile.postcode.trim()
    if (!cleanPostcode) {
      setFormError('Enter a London or commuter-belt postcode to check a home value.')
      return
    }

    const asking = buildOptionalNumber(askingInput)
    const prevPrice = buildOptionalNumber(prevPriceInput)
    const prevDate = prevDateInput.trim() || null

    if ((prevPrice && !prevDate) || (!prevPrice && prevDate)) {
      setFormError(
        'To include a previous sale, enter both the last sale price and the month (YYYY-MM), or leave both blank.',
      )
      setExtrasOpen(true)
      return
    }
    if (prevDate && !/^\d{4}-\d{2}$/.test(prevDate)) {
      setFormError('Enter the previous sale month as YYYY-MM (for example, 2019-06).')
      setExtrasOpen(true)
      return
    }

    const nextProfile: PropertyProfile = {
      ...profile,
      postcode: cleanPostcode,
      asking_price: asking,
      previous_price: prevPrice,
      previous_date: prevDate,
    }
    setProfile(nextProfile)
    setResultPropertyType(nextProfile.property_type)
    void runPredict(nextProfile)
  }

  const comparableColumns = useMemo<ColumnDef<ComparableSale>[]>(
    () => [
      {
        key: 'date',
        header: 'Sale date',
        type: 'text',
        sortValue: (row: ComparableSale) => row.date,
        render: (row: ComparableSale) => (
          <span className="tabular-nums text-foreground">{formatSaleDate(row.date)}</span>
        ),
      },
      {
        key: 'street',
        header: 'Street',
        type: 'text',
        sortValue: (row: ComparableSale) => row.street ?? '',
        render: (row: ComparableSale) => (
          <span className="text-foreground">
            {row.street || 'Street name not listed'}
          </span>
        ),
      },
      {
        key: 'property_type',
        header: 'Home type',
        type: 'text',
        sortValue: (row: ComparableSale) => row.property_type,
        render: (row: ComparableSale) => (
          <span className="text-muted-foreground">{friendlyHomeType(row.property_type)}</span>
        ),
      },
      {
        key: 'tenure',
        header: 'Ownership',
        type: 'text',
        sortValue: (row: ComparableSale) => row.tenure,
        render: (row: ComparableSale) => (
          <span className="inline-flex items-center gap-1.5 text-muted-foreground">
            <span>{row.tenure}</span>
            {row.new_build && (
              <Badge variant="secondary" size="sm">
                New build
              </Badge>
            )}
          </span>
        ),
      },
      {
        key: 'price',
        header: 'Sale price',
        type: 'number',
        align: 'right',
        sortValue: (row: ComparableSale) => row.price,
        render: (row: ComparableSale) => (
          <span className="font-semibold tabular-nums text-foreground">
            {formatExactCurrency(row.price)}
          </span>
        ),
      },
    ],
    [],
  )

  const maxDriverAbs = useMemo(() => {
    if (!prediction?.drivers.length) return 10
    return Math.max(5, ...prediction.drivers.map((d) => Math.abs(d.effect_pct)))
  }, [prediction])

  const inlineRentSnapshot = useMemo(() => {
    if (!prediction) return null
    const matchingRent = rentData && rentData.lad === prediction.lad ? rentData : null
    const serviceTypeName = SERVICE_TYPE_NAME_MAP[resultPropertyType]
    const rentRow = matchingRent?.by_type.find((r) => r.category === serviceTypeName) ?? null
    const matchingScorecard =
      rentScorecard &&
      rentScorecard.district === prediction.district &&
      rentScorecard.property_type === resultPropertyType
        ? rentScorecard
        : null

    const medianRent = rentRow?.median ?? (matchingScorecard?.rent_median as number | null) ?? null
    const lowRent = rentRow?.lq ?? (matchingScorecard?.rent_lq as number | null) ?? null
    const highRent = rentRow?.uq ?? (matchingScorecard?.rent_uq as number | null) ?? null

    const grossMid = medianRent && prediction.point > 0 ? (medianRent * 12) / prediction.point : null
    const grossLow = lowRent && prediction.hi80 > 0 ? (lowRent * 12) / prediction.hi80 : null
    const grossHigh = highRent && prediction.lo80 > 0 ? (highRent * 12) / prediction.lo80 : null

    if (medianRent == null && grossMid == null) return null
    return {
      ladName: matchingRent?.lad_name ?? prediction.lad_name,
      medianRent,
      lowRent,
      highRent,
      grossMid,
      grossLow,
      grossHigh,
    }
  }, [prediction, rentData, rentScorecard, resultPropertyType])

  const quoteVerdict = prediction?.quote_check
    ? plainQuoteVerdict(prediction.quote_check.position)
    : null

  return (
    <div className="space-y-6">
      <header className="max-w-2xl space-y-1.5">
        <h1 className="font-display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
          Check what a home is worth
        </h1>
        <p className="text-base text-muted-foreground leading-relaxed">
          Get an estimated home value, a realistic selling range based on nearby sales, and local
          rental context across London and commuter towns.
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
              id="user-home-postcode"
              label="Postcode"
              value={profile.postcode}
              onChange={(v: string) => {
                setPostcodeHint(null)
                setFormError(null)
                setProfile({ ...profile, postcode: v })
              }}
              onSelectSuggestion={handleSelectSuggestion}
              samplePostcodes={areas?.sample_postcodes}
              onPickSample={handlePickSample}
              placeholder="e.g. SW11 6AA"
              hint={postcodeHint ?? 'Any postcode within 50 km of central London'}
              error={formError}
              required
            />

            <fieldset className="space-y-2">
              <legend className="text-sm font-medium text-foreground">Home type</legend>
              <div className="grid grid-cols-2 gap-2">
                {PROPERTY_TYPES.map((item) => {
                  const selected = profile.property_type === item.code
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
                        name="user-home-type"
                        value={item.code}
                        checked={selected}
                        onChange={() => handlePropertyTypeChange(item.code)}
                        className="sr-only"
                      />
                      <span>{item.userLabel}</span>
                    </label>
                  )
                })}
              </div>
            </fieldset>

            <fieldset className="space-y-2">
              <legend className="text-sm font-medium text-foreground">Ownership</legend>
              <div className="grid grid-cols-2 gap-2">
                {(
                  [
                    { code: 'F', label: 'Freehold' },
                    { code: 'L', label: 'Leasehold' },
                  ] as const
                ).map((item) => {
                  const selected = profile.tenure === item.code
                  return (
                    <label
                      key={item.code}
                      className={cn(
                        'flex cursor-pointer items-center justify-center rounded-lg border px-3 py-2 text-sm font-medium transition-colors',
                        selected
                          ? 'border-primary bg-accent text-accent-foreground'
                          : 'border-border bg-background text-foreground hover:bg-muted/60',
                      )}
                    >
                      <input
                        type="radio"
                        name="user-tenure"
                        value={item.code}
                        checked={selected}
                        onChange={() => setProfile({ ...profile, tenure: item.code })}
                        className="sr-only"
                      />
                      <span>{item.label}</span>
                    </label>
                  )
                })}
              </div>
            </fieldset>

            <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/35 px-3.5 py-2.5">
              <label
                htmlFor="user-new-build"
                className="text-sm font-medium text-foreground cursor-pointer"
              >
                New build home
              </label>
              <Switch
                id="user-new-build"
                checked={profile.new_build}
                onCheckedChange={(checked) =>
                  setProfile({ ...profile, new_build: Boolean(checked) })
                }
              />
            </div>

            <Collapsible open={extrasOpen} onOpenChange={setExtrasOpen}>
              <CollapsibleTrigger className="flex w-full items-center justify-between gap-2 rounded-lg border border-border px-3.5 py-2.5 text-left text-sm font-medium text-foreground hover:bg-muted/50 transition-colors">
                <span>Compare an asking price or previous sale</span>
                <ChevronDown
                  className={cn(
                    'size-4 shrink-0 text-muted-foreground transition-transform duration-200',
                    extrasOpen && 'rotate-180',
                  )}
                />
              </CollapsibleTrigger>
              <CollapsiblePanel>
                <div className="pt-3 space-y-3.5">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="user-asking-price"
                      className="block text-sm font-medium text-foreground"
                    >
                      Asking price (£)
                    </label>
                    <Input
                      id="user-asking-price"
                      type="number"
                      min={10000}
                      step={5000}
                      placeholder="e.g. 525000"
                      value={askingInput}
                      onChange={(e) => setAskingInput(e.target.value)}
                    />
                    <p className="text-xs text-muted-foreground">
                      Optional: see how a seller’s asking price compares with typical local sales.
                    </p>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-1 gap-3 pt-1 border-t border-border/70">
                    <div className="space-y-1.5">
                      <label
                        htmlFor="user-prev-price"
                        className="block text-sm font-medium text-foreground"
                      >
                        Last sale price (£)
                      </label>
                      <Input
                        id="user-prev-price"
                        type="number"
                        min={10000}
                        step={5000}
                        placeholder="e.g. 380000"
                        value={prevPriceInput}
                        onChange={(e) => setPrevPriceInput(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <label
                        htmlFor="user-prev-date"
                        className="block text-sm font-medium text-foreground"
                      >
                        Last sale month (YYYY-MM)
                      </label>
                      <Input
                        id="user-prev-date"
                        type="text"
                        inputMode="numeric"
                        placeholder="e.g. 2019-06"
                        value={prevDateInput}
                        onChange={(e) => setPrevDateInput(e.target.value)}
                      />
                    </div>
                  </div>
                </div>
              </CollapsiblePanel>
            </Collapsible>

            <Button
              type="submit"
              variant="primary"
              size="lg"
              className="w-full"
              loading={predictLoading}
            >
              Check home value
            </Button>

            {predictError && (
              <Alert variant="error">
                <AlertIcon>
                  <AlertTriangle />
                </AlertIcon>
                <AlertTitle>Unable to estimate this postcode</AlertTitle>
                <AlertDescription>{predictError}</AlertDescription>
              </Alert>
            )}
          </form>
        </aside>

        <section className="lg:col-span-8 min-w-0 space-y-6" aria-live="polite">
          {!prediction && !predictLoading && (
            <div className="rounded-xl border border-border bg-card p-6 sm:p-8 space-y-6">
              <div className="max-w-xl space-y-2">
                <h2 className="font-display text-2xl font-semibold text-foreground">
                  Start with a London postcode
                </h2>
                <p className="text-sm sm:text-base text-muted-foreground leading-relaxed">
                  Enter any postcode in Greater London or surrounding commuter towns, or select one
                  of the real examples below to see a full valuation report immediately.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 border-y border-border py-5">
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-foreground">Realistic selling range</p>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    See both a single estimated value and the price bracket where around 8 in 10
                    similar homes sell.
                  </p>
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-foreground">Street-level context</p>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    Review what is pushing the price up or down alongside recent registered sales
                    on nearby streets.
                  </p>
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-foreground">Rent and return view</p>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    See typical monthly rents and an estimated gross annual return for the same
                    borough.
                  </p>
                </div>
              </div>

              {areas?.sample_postcodes && areas.sample_postcodes.length > 0 && (
                <div className="space-y-3">
                  <p className="text-sm font-medium text-foreground">
                    Try a London example with one click
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {areas.sample_postcodes.map((sample) => (
                      <button
                        key={sample.postcode}
                        type="button"
                        onClick={() => handlePickSample(sample)}
                        className="flex items-center justify-between gap-3 rounded-lg border border-border bg-background px-4 py-3 text-left hover:border-primary/60 hover:bg-accent/50 transition-colors"
                      >
                        <div className="min-w-0">
                          <div className="text-sm font-semibold text-foreground tabular-nums">
                            {sample.postcode}
                          </div>
                          <div className="text-xs text-muted-foreground truncate">
                            {sample.lad_name}, {friendlyHomeType(sample.suggested_type)}
                          </div>
                        </div>
                        <span className="text-xs font-medium text-primary shrink-0">
                          Check
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {predictLoading && !prediction && (
            <div className="rounded-xl border border-border bg-card p-6 sm:p-8 space-y-5 animate-pulse">
              <div className="h-6 w-2/3 rounded bg-muted" />
              <div className="h-12 w-1/3 rounded bg-muted" />
              <div className="h-14 w-full rounded bg-muted" />
              <div className="h-44 w-full rounded bg-muted" />
            </div>
          )}

          {prediction && (
            <>
              <div className="rounded-xl border border-border bg-card p-6 sm:p-7 space-y-6">
                <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-border pb-4">
                  <h2 className="text-xl sm:text-2xl font-semibold text-foreground">
                    {friendlyHomeType(resultPropertyType)} in {prediction.postcode},{' '}
                    {prediction.lad_name}
                  </h2>
                  <span className="text-sm text-muted-foreground">
                    Market prices for {formatValuationMonth(prediction.valuation_month)}
                  </span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-end">
                  <div className="space-y-1">
                    <p className="text-sm font-medium text-muted-foreground">
                      Estimated home value
                    </p>
                    <p className="font-display text-4xl sm:text-5xl font-semibold tracking-tight tabular-nums text-foreground">
                      {formatMoney(prediction.point)}
                    </p>
                    <p className="text-xs text-muted-foreground tabular-nums">
                      Rounded estimate ({formatExactCurrency(prediction.point)})
                    </p>
                  </div>

                  <div className="rounded-lg border border-border bg-muted/40 px-4 py-3.5 space-y-1">
                    <p className="text-sm font-medium text-muted-foreground">
                      Typical selling range
                    </p>
                    <p className="text-xl sm:text-2xl font-semibold tabular-nums text-foreground">
                      {formatMoney(prediction.lo80)} to {formatMoney(prediction.hi80)}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      About 8 in 10 similar homes sell within this range.
                    </p>
                  </div>
                </div>

                <div className="pt-1">
                  <PriceRangeBar
                    point={prediction.point}
                    lo80={prediction.lo80}
                    hi80={prediction.hi80}
                    lo90={prediction.lo90}
                    hi90={prediction.hi90}
                    askingPrice={prediction.quote_check?.asking_price ?? profile.asking_price}
                    variant="user"
                  />
                </div>

                {prediction.quote_check && quoteVerdict && (
                  <Alert
                    variant={
                      quoteVerdict.tone === 'success'
                        ? 'success'
                        : quoteVerdict.tone === 'warning'
                          ? 'warning'
                          : 'error'
                    }
                  >
                    <AlertIcon>
                      {quoteVerdict.tone === 'success' ? <CheckCircle2 /> : <AlertTriangle />}
                    </AlertIcon>
                    <AlertTitle>{quoteVerdict.headline}</AlertTitle>
                    <AlertDescription className="space-y-1">
                      <p className="tabular-nums">
                        Asking price of{' '}
                        <span className="font-medium text-foreground">
                          {formatExactCurrency(prediction.quote_check.asking_price)}
                        </span>{' '}
                        is{' '}
                        {prediction.quote_check.vs_point_pct >= 0
                          ? `${prediction.quote_check.vs_point_pct.toFixed(1)}% above`
                          : `${Math.abs(prediction.quote_check.vs_point_pct).toFixed(1)}% below`}{' '}
                        our estimated home value.
                      </p>
                      <p>{plainQuoteMessage(prediction.quote_check.message)}</p>
                    </AlertDescription>
                  </Alert>
                )}

                {prediction.warnings.length > 0 && (
                  <Alert variant="warning">
                    <AlertIcon>
                      <Info />
                    </AlertIcon>
                    <AlertTitle>Worth noting for this home</AlertTitle>
                    <AlertDescription>
                      <ul className="list-disc pl-4 space-y-1 mt-1">
                        {prediction.warnings.map((w, idx) => (
                          <li key={idx}>{plainPredictionWarning(w)}</li>
                        ))}
                      </ul>
                    </AlertDescription>
                  </Alert>
                )}
              </div>

              {prediction.drivers.length > 0 && (
                <div className="rounded-xl border border-border bg-card p-6 space-y-4">
                  <div className="space-y-1">
                    <h3 className="text-lg font-semibold text-foreground">
                      What is pushing this estimate up or down
                    </h3>
                    <p className="text-sm text-muted-foreground max-w-prose">
                      How local street prices, property characteristics, and wider London location
                      shift this figure relative to a typical home.
                    </p>
                  </div>

                  <div className="space-y-3 pt-1">
                    {prediction.drivers.map((driver, idx) => {
                      const isPositive = driver.effect_pct >= 0
                      const widthPct = Math.min(
                        100,
                        Math.max(4, (Math.abs(driver.effect_pct) / maxDriverAbs) * 100),
                      )
                      return (
                        <div key={`${driver.feature}-${idx}`} className="space-y-1.5">
                          <div className="flex items-baseline justify-between gap-3 text-sm">
                            <span className="text-foreground">
                              {toPlainDriverLabel(driver.feature, driver.label)}
                            </span>
                            <span
                              className={cn(
                                'font-medium tabular-nums shrink-0',
                                isPositive
                                  ? 'text-(--telemetry-positive)'
                                  : 'text-(--telemetry-negative)',
                              )}
                            >
                              {driver.effect_pct > 0 ? '+' : ''}
                              {driver.effect_pct.toFixed(1)}%
                            </span>
                          </div>
                          <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                            <div
                              className={cn(
                                'h-full rounded-full transition-all duration-300',
                                isPositive
                                  ? 'bg-(--telemetry-positive)'
                                  : 'bg-(--telemetry-negative)',
                              )}
                              style={{ width: `${widthPct}%` }}
                            />
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}

              <div className="rounded-xl border border-border bg-card p-6 space-y-4">
                <div className="space-y-1">
                  <h3 className="text-lg font-semibold text-foreground">
                    Recent sales nearby
                  </h3>
                  <p className="text-sm text-muted-foreground">
                    Official HM Land Registry completed sales in the same immediate neighbourhood.
                    House numbers are withheld for privacy.
                  </p>
                </div>

                <SortableTable
                  caption="Recent nearby registered property sales"
                  rows={prediction.comparables}
                  columns={comparableColumns}
                  rowKey={(row: ComparableSale, idx: number) =>
                    `${row.date}-${row.street ?? 'unknown'}-${row.price}-${idx}`
                  }
                  initialSortKey="date"
                  initialSortDir="desc"
                  emptyMessage="No recent nearby sales are listed for this small area."
                />
              </div>

              {inlineRentSnapshot && (
                <div className="rounded-xl border border-border bg-accent/35 p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-5">
                  <div className="space-y-2 max-w-xl">
                    <h3 className="text-lg font-semibold text-foreground">
                      Rent and return snapshot for {inlineRentSnapshot.ladName}
                    </h3>
                    <div className="flex flex-wrap gap-x-8 gap-y-2">
                      {inlineRentSnapshot.medianRent != null && (
                        <div>
                          <p className="text-xs text-muted-foreground">
                            Typical monthly rent ({friendlyHomeType(resultPropertyType).toLowerCase()})
                          </p>
                          <p className="text-xl font-semibold tabular-nums text-foreground">
                            {formatExactCurrency(inlineRentSnapshot.medianRent)} / month
                          </p>
                          {inlineRentSnapshot.lowRent != null &&
                            inlineRentSnapshot.highRent != null && (
                              <p className="text-xs text-muted-foreground tabular-nums">
                                Range {formatExactCurrency(inlineRentSnapshot.lowRent)} to{' '}
                                {formatExactCurrency(inlineRentSnapshot.highRent)}
                              </p>
                            )}
                        </div>
                      )}
                      {inlineRentSnapshot.grossMid != null && (
                        <div>
                          <p className="text-xs text-muted-foreground">
                            Estimated gross annual return
                          </p>
                          <p className="text-xl font-semibold tabular-nums text-foreground">
                            {formatPct(inlineRentSnapshot.grossMid)}
                          </p>
                          {inlineRentSnapshot.grossLow != null &&
                            inlineRentSnapshot.grossHigh != null && (
                              <p className="text-xs text-muted-foreground tabular-nums">
                                Range {formatPct(inlineRentSnapshot.grossLow)} to{' '}
                                {formatPct(inlineRentSnapshot.grossHigh)} before costs
                              </p>
                            )}
                        </div>
                      )}
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="secondary"
                    className="shrink-0"
                    onClick={() => {
                      setRentPostcode(prediction.postcode)
                      setUserTab('rent-return')
                    }}
                  >
                    View full rent guide
                  </Button>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  )
}
