import { useMemo, useState, type FormEvent } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AlertTriangle, CheckCircle2, Info } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { JsonContractInspector } from '@/components/shared/JsonContractInspector'
import { LocationAutocomplete } from '@/components/shared/LocationAutocomplete'
import { PriceRangeBar } from '@/components/shared/PriceRangeBar'
import { SortableTable, type ColumnDef } from '@/components/shared/SortableTable'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Card, CardDescription, CardHeader, CardPanel, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { useAppState } from '@/context/AppStateContext'
import { formatExactCurrency, formatMoney, PROPERTY_TYPES, TYPE_LABEL_MAP } from '@/lib/format'
import type {
  ComparableSale,
  DriverItem,
  LocationSuggestion,
  PropertyProfile,
  PropertyTypeCode,
  SamplePostcode,
  TenureCode,
} from '@/types/fairvalue'

const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/

function DriverTooltip({
  active,
  payload,
}: {
  active?: boolean
  payload?: ReadonlyArray<{ payload?: DriverItem }>
}) {
  if (!active || !payload?.length || !payload[0]?.payload) return null
  const item = payload[0].payload
  const sign = item.effect_pct > 0 ? '+' : ''
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <div className="font-mono-tech text-[11px] text-muted-foreground">{item.feature}</div>
      <div className="mt-0.5 font-medium">{item.label}</div>
      <div
        className="mt-1 font-mono-tech tabular-nums font-semibold"
        style={{
          color: item.effect_pct >= 0 ? 'var(--telemetry-positive)' : 'var(--telemetry-negative)',
        }}
      >
        {sign}
        {item.effect_pct.toFixed(1)}% log-price effect
      </div>
    </div>
  )
}

export function DevPredictView() {
  const {
    info,
    areas,
    profile,
    setProfile,
    prediction,
    predictLoading,
    predictError,
    runPredict,
  } = useAppState()

  const [prevPriceDraft, setPrevPriceDraft] = useState<string | null>(null)
  const [prevDateDraft, setPrevDateDraft] = useState<string | null>(null)
  const [askingDraft, setAskingDraft] = useState<string | null>(null)
  const [floorAreaDraft, setFloorAreaDraft] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [lastSubmitted, setLastSubmitted] = useState<PropertyProfile | null>(null)

  const prevPriceText =
    prevPriceDraft ?? (profile.previous_price != null ? String(profile.previous_price) : '')
  const prevDateText = prevDateDraft ?? (profile.previous_date ?? '')
  const askingText =
    askingDraft ?? (profile.asking_price != null ? String(profile.asking_price) : '')
  const floorAreaText =
    floorAreaDraft ?? (profile.floor_area != null ? String(profile.floor_area) : '')

  const epcUsed = Boolean(info?.meta?.epc_used)

  const buildPayload = (): { payload?: PropertyProfile; error?: string } => {
    const cleanPc = profile.postcode.trim()
    if (!cleanPc) return { error: 'Postcode is required inside the 50 km London catchment.' }

    const parsedPrevPrice = prevPriceText.trim() ? Number(prevPriceText.trim()) : null
    if (parsedPrevPrice !== null && (!Number.isFinite(parsedPrevPrice) || parsedPrevPrice <= 0)) {
      return { error: 'Previous price must be a positive GBP amount.' }
    }

    const cleanPrevDate = prevDateText.trim() ? prevDateText.trim() : null
    if (cleanPrevDate && !MONTH_RE.test(cleanPrevDate)) {
      return { error: 'Previous sale date must match YYYY-MM (for example, 2019-06).' }
    }

    if (
      (parsedPrevPrice !== null && !cleanPrevDate) ||
      (parsedPrevPrice === null && cleanPrevDate)
    ) {
      return {
        error: 'Provide both previous price and previous sale month (YYYY-MM), or leave both empty.',
      }
    }

    const parsedAsking = askingText.trim() ? Number(askingText.trim()) : null
    if (parsedAsking !== null && (!Number.isFinite(parsedAsking) || parsedAsking <= 0)) {
      return { error: 'Asking price must be a positive GBP amount.' }
    }

    const parsedFloorArea = floorAreaText.trim() ? Number(floorAreaText.trim()) : null
    if (parsedFloorArea !== null && (!Number.isFinite(parsedFloorArea) || parsedFloorArea <= 0)) {
      return { error: 'Floor area must be a positive number in m².' }
    }

    return {
      payload: {
        ...profile,
        postcode: cleanPc,
        previous_price: parsedPrevPrice,
        previous_date: cleanPrevDate,
        floor_area: parsedFloorArea,
        asking_price: parsedAsking,
      },
    }
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    const { payload, error } = buildPayload()
    if (error || !payload) {
      setFormError(error ?? 'Invalid form inputs.')
      return
    }
    setFormError(null)
    setPrevPriceDraft(null)
    setPrevDateDraft(null)
    setAskingDraft(null)
    setFloorAreaDraft(null)
    setLastSubmitted(payload)
    await runPredict(payload)
  }

  const handleSelectSuggestion = (item: LocationSuggestion) => {
    setFormError(null)
    if (item.kind === 'postcode') {
      setProfile({ ...profile, postcode: item.value })
      return
    }
    const matchingSample = areas?.sample_postcodes.find(
      (s) =>
        (item.district && s.district === item.district) ||
        (item.lad && s.lad === item.lad),
    )
    if (matchingSample) {
      setProfile({ ...profile, postcode: matchingSample.postcode })
    } else {
      setProfile({ ...profile, postcode: item.value })
    }
  }

  const handlePickSample = (sample: SamplePostcode) => {
    const nextTenure: TenureCode = sample.suggested_type === 'F' ? 'L' : 'F'
    const parsedFloorArea = floorAreaText.trim() ? Number(floorAreaText.trim()) : null
    const parsedAsking = askingText.trim() ? Number(askingText.trim()) : null
    const nextPayload: PropertyProfile = {
      postcode: sample.postcode,
      property_type: sample.suggested_type,
      tenure: nextTenure,
      new_build: false,
      previous_price: null,
      previous_date: null,
      floor_area:
        parsedFloorArea !== null && Number.isFinite(parsedFloorArea) && parsedFloorArea > 0
          ? parsedFloorArea
          : null,
      asking_price:
        parsedAsking !== null && Number.isFinite(parsedAsking) && parsedAsking > 0
          ? parsedAsking
          : null,
    }
    setPrevPriceDraft(null)
    setPrevDateDraft(null)
    setAskingDraft(null)
    setFloorAreaDraft(null)
    setFormError(null)
    setProfile(nextPayload)
    setLastSubmitted(nextPayload)
    void runPredict(nextPayload)
  }

  const bandWidth80Pct = useMemo(() => {
    if (!prediction || prediction.point <= 0) return null
    return ((prediction.hi80 - prediction.lo80) / prediction.point) * 100
  }, [prediction])

  const bandWidth90Pct = useMemo(() => {
    if (!prediction || prediction.point <= 0) return null
    return ((prediction.hi90 - prediction.lo90) / prediction.point) * 100
  }, [prediction])

  const comparableColumns = useMemo<ColumnDef<ComparableSale>[]>(
    () => [
      {
        key: 'date',
        header: 'Date',
        type: 'text',
        sortValue: (row) => row.date,
        render: (row) => <span className="font-mono-tech text-xs tabular-nums">{row.date}</span>,
      },
      {
        key: 'price',
        header: 'Sale Price',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.price,
        render: (row) => (
          <span className="font-mono-tech text-xs font-medium tabular-nums">
            {formatExactCurrency(row.price)}
          </span>
        ),
      },
      {
        key: 'street',
        header: 'Street',
        type: 'text',
        sortValue: (row) => row.street ?? '',
        render: (row) => <span className="text-xs">{row.street ?? '–'}</span>,
      },
      {
        key: 'sector',
        header: 'Sector',
        type: 'text',
        sortValue: (row) => row.sector,
        render: (row) => <span className="font-mono-tech text-xs">{row.sector}</span>,
      },
      {
        key: 'property_type',
        header: 'Type',
        type: 'text',
        sortValue: (row) => row.property_type,
        render: (row) => <span className="text-xs">{row.property_type}</span>,
      },
      {
        key: 'tenure',
        header: 'Tenure',
        type: 'text',
        sortValue: (row) => row.tenure,
        render: (row) => <span className="text-xs">{row.tenure}</span>,
      },
      {
        key: 'new_build',
        header: 'New Build',
        type: 'text',
        sortValue: (row) => (row.new_build ? 'Y' : 'N'),
        render: (row) =>
          row.new_build ? (
            <Badge variant="info" size="sm">
              Yes
            </Badge>
          ) : (
            <span className="text-xs text-muted-foreground">No</span>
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
            Fair Price Inference &amp; TreeSHAP Telemetry
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Contract 4 inference workbench: point estimate, normalized Mondrian conformal bounds,
            log-price TreeSHAP drivers, and sector comparables.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="font-mono-tech">
            POST /predict
          </Badge>
          {info?.meta?.serving_month && (
            <Badge variant="secondary" className="font-mono-tech tabular-nums">
              serving_month={String(info.meta.serving_month)}
            </Badge>
          )}
        </div>
      </div>

      <Card className="border border-border">
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Contract 4 Request (PropertyProfile)</CardTitle>
          <CardDescription>
            Provide a catchment postcode and property specification to evaluate fair price bounds.
          </CardDescription>
        </CardHeader>
        <CardPanel>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
              <div className="md:col-span-4">
                <LocationAutocomplete
                  id="ml-predict-postcode"
                  label="Postcode"
                  value={profile.postcode}
                  onChange={(next: string) => {
                    setFormError(null)
                    setProfile({ ...profile, postcode: next })
                  }}
                  onSelectSuggestion={handleSelectSuggestion}
                  samplePostcodes={areas?.sample_postcodes}
                  onPickSample={handlePickSample}
                  placeholder="e.g. SW11 6AA"
                  hint="50 km Charing Cross catchment"
                  required
                  mono
                />
              </div>

              <div className="space-y-1.5 md:col-span-4">
                <Label>Property Type (D / S / T / F)</Label>
                <div className="grid grid-cols-4 gap-1.5" role="group" aria-label="Property type">
                  {PROPERTY_TYPES.map((pt) => {
                    const active = profile.property_type === pt.code
                    return (
                      <button
                        key={pt.code}
                        type="button"
                        aria-pressed={active}
                        onClick={() =>
                          setProfile({
                            ...profile,
                            property_type: pt.code as PropertyTypeCode,
                          })
                        }
                        className={`flex h-9 items-center justify-center gap-1 rounded-lg border px-2 text-xs font-medium transition-colors ${
                          active
                            ? 'border-primary bg-primary/12 text-foreground'
                            : 'border-input bg-background text-muted-foreground hover:bg-accent/50'
                        }`}
                      >
                        <span className="font-mono-tech font-semibold">{pt.code}</span>
                        <span className="hidden xl:inline truncate">{pt.label.split(' ')[0]}</span>
                      </button>
                    )
                  })}
                </div>
                <p className="text-xs text-muted-foreground">
                  Selected: {TYPE_LABEL_MAP[profile.property_type] ?? profile.property_type}
                </p>
              </div>

              <div className="space-y-1.5 md:col-span-2">
                <Label>Tenure (F / L)</Label>
                <div className="grid grid-cols-2 gap-1.5" role="group" aria-label="Tenure">
                  {(['F', 'L'] as TenureCode[]).map((code) => {
                    const active = profile.tenure === code
                    return (
                      <button
                        key={code}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setProfile({ ...profile, tenure: code })}
                        className={`flex h-9 items-center justify-center gap-1.5 rounded-lg border px-2 text-xs font-medium transition-colors ${
                          active
                            ? 'border-primary bg-primary/12 text-foreground'
                            : 'border-input bg-background text-muted-foreground hover:bg-accent/50'
                        }`}
                      >
                        <span className="font-mono-tech font-semibold">{code}</span>
                        <span>{code === 'F' ? 'Freehold' : 'Leasehold'}</span>
                      </button>
                    )
                  })}
                </div>
              </div>

              <div className="flex flex-col justify-start space-y-2 md:col-span-2">
                <Label htmlFor="ml-new-build">New Build</Label>
                <div className="flex h-9 items-center gap-2.5 rounded-lg border border-input bg-background/50 px-3">
                  <Switch
                    id="ml-new-build"
                    checked={profile.new_build}
                    onCheckedChange={(checked) =>
                      setProfile({ ...profile, new_build: Boolean(checked) })
                    }
                  />
                  <span className="font-mono-tech text-xs text-muted-foreground">
                    {profile.new_build ? 'true' : 'false'}
                  </span>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 border-t border-border pt-4 md:grid-cols-12">
              <div className="space-y-1.5 md:col-span-3">
                <Label htmlFor="ml-prev-price">Previous Sale Price (£)</Label>
                <Input
                  id="ml-prev-price"
                  type="number"
                  min={1}
                  step={1000}
                  placeholder="Optional, e.g. 385000"
                  value={prevPriceText}
                  onChange={(e) => setPrevPriceDraft(e.target.value)}
                  className="font-mono-tech tabular-nums"
                />
                <p className="text-xs text-muted-foreground">Rung C repeat-sale anchor</p>
              </div>

              <div className="space-y-1.5 md:col-span-3">
                <Label htmlFor="ml-prev-date">Previous Sale Month (YYYY-MM)</Label>
                <Input
                  id="ml-prev-date"
                  type="text"
                  placeholder="Optional, e.g. 2019-06"
                  value={prevDateText}
                  onChange={(e) => setPrevDateDraft(e.target.value)}
                  className="font-mono-tech tabular-nums"
                />
                <p className="text-xs text-muted-foreground">Index-adjusted to serving month</p>
              </div>

              <div className="space-y-1.5 md:col-span-3">
                <Label htmlFor="ml-asking-price">Asking Price (£)</Label>
                <Input
                  id="ml-asking-price"
                  type="number"
                  min={1}
                  step={5000}
                  placeholder="Optional quote check"
                  value={askingText}
                  onChange={(e) => setAskingDraft(e.target.value)}
                  className="font-mono-tech tabular-nums"
                />
                <p className="text-xs text-muted-foreground">Evaluates position vs 80%/90% bands</p>
              </div>

              <div className="space-y-1.5 md:col-span-3">
                <Label htmlFor="ml-floor-area">
                  Floor Area (m²)
                  <Badge variant={epcUsed ? 'success' : 'secondary'} size="sm" className="font-mono-tech">
                    epc_used={String(epcUsed)}
                  </Badge>
                </Label>
                <Input
                  id="ml-floor-area"
                  type="number"
                  min={1}
                  step={1}
                  placeholder="Optional m²"
                  value={floorAreaText}
                  onChange={(e) => setFloorAreaDraft(e.target.value)}
                  className="font-mono-tech tabular-nums"
                />
                <p className="text-xs text-muted-foreground">
                  {epcUsed
                    ? 'Active: floor_area enters the EPC feature vector.'
                    : 'EPC bulk disabled in this build; passed in payload, unused by model.'}
                </p>
              </div>
            </div>

            {(formError || predictError) && (
              <Alert variant="warning">
                <AlertIcon>
                  <AlertTriangle />
                </AlertIcon>
                <AlertTitle>Validation or API error</AlertTitle>
                <AlertDescription>{formError ?? predictError}</AlertDescription>
              </Alert>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div className="text-xs text-muted-foreground">
                Target space:{' '}
                <span className="font-mono-tech">log(price) - log_index</span> with Rung D conformal
                intervals.
              </div>
              <Button type="submit" variant="primary" size="md" loading={predictLoading}>
                Run prediction
              </Button>
            </div>
          </form>
        </CardPanel>
      </Card>

      {!prediction && !predictLoading && (
        <Card className="border border-dashed border-border">
          <CardPanel className="py-8 text-center">
            <p className="text-sm font-medium text-foreground">
              No prediction payload evaluated yet
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Submit the Contract 4 form above or pick a sample postcode to inspect bounds, TreeSHAP
              effects, and sector comparables.
            </p>
          </CardPanel>
        </Card>
      )}

      {prediction && (
        <>
          <Card className="border border-border">
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-base">
                    {prediction.lad_name} (
                    {TYPE_LABEL_MAP[profile.property_type] ?? profile.property_type})
                  </CardTitle>
                  <CardDescription className="mt-1 flex flex-wrap items-center gap-2">
                    <span className="font-mono-tech text-foreground">{prediction.postcode}</span>
                    <span>Sector</span>
                    <span className="font-mono-tech text-foreground">{prediction.sector}</span>
                    <span>District</span>
                    <span className="font-mono-tech text-foreground">{prediction.district}</span>
                    <span>LAD</span>
                    <span className="font-mono-tech text-foreground">{prediction.lad}</span>
                  </CardDescription>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge
                    variant={prediction.location_precision === 'postcode' ? 'success' : 'warning'}
                    className="font-mono-tech"
                  >
                    precision={prediction.location_precision}
                  </Badge>
                  <Badge variant="outline" className="font-mono-tech tabular-nums">
                    valuation_month={prediction.valuation_month}
                  </Badge>
                </div>
              </div>
            </CardHeader>
            <CardPanel className="space-y-5">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="rounded-lg border border-border bg-muted/40 p-3.5">
                  <div className="text-xs text-muted-foreground">Point Estimate</div>
                  <div className="mt-1 text-2xl font-semibold tabular-nums text-foreground">
                    {formatExactCurrency(prediction.point)}
                  </div>
                  <div className="mt-1 font-mono-tech text-xs text-muted-foreground tabular-nums">
                    point={Math.round(prediction.point)}
                  </div>
                </div>

                <div className="rounded-lg border border-border bg-muted/40 p-3.5">
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span>80% Conformal Band</span>
                    {bandWidth80Pct !== null && (
                      <span className="font-mono-tech tabular-nums">
                        width {bandWidth80Pct.toFixed(1)}%
                      </span>
                    )}
                  </div>
                  <div className="mt-1 text-lg font-semibold tabular-nums text-foreground">
                    {formatMoney(prediction.lo80)} – {formatMoney(prediction.hi80)}
                  </div>
                  <div className="mt-1 font-mono-tech text-xs text-muted-foreground tabular-nums">
                    [{formatExactCurrency(prediction.lo80)}, {formatExactCurrency(prediction.hi80)}]
                  </div>
                </div>

                <div className="rounded-lg border border-border bg-muted/40 p-3.5">
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span>90% Conformal Band</span>
                    {bandWidth90Pct !== null && (
                      <span className="font-mono-tech tabular-nums">
                        width {bandWidth90Pct.toFixed(1)}%
                      </span>
                    )}
                  </div>
                  <div className="mt-1 text-lg font-semibold tabular-nums text-foreground">
                    {formatMoney(prediction.lo90)} – {formatMoney(prediction.hi90)}
                  </div>
                  <div className="mt-1 font-mono-tech text-xs text-muted-foreground tabular-nums">
                    [{formatExactCurrency(prediction.lo90)}, {formatExactCurrency(prediction.hi90)}]
                  </div>
                </div>
              </div>

              <PriceRangeBar
                point={prediction.point}
                lo80={prediction.lo80}
                hi80={prediction.hi80}
                lo90={prediction.lo90}
                hi90={prediction.hi90}
                askingPrice={prediction.quote_check?.asking_price ?? profile.asking_price ?? undefined}
                variant="ml"
              />

              {prediction.quote_check && (
                <Alert
                  variant={
                    prediction.quote_check.position.startsWith('within') ? 'success' : 'warning'
                  }
                >
                  <AlertIcon>
                    {prediction.quote_check.position.startsWith('within') ? (
                      <CheckCircle2 />
                    ) : (
                      <AlertTriangle />
                    )}
                  </AlertIcon>
                  <AlertTitle className="flex flex-wrap items-center gap-2">
                    <span>Quote Check</span>
                    <Badge variant="outline" className="font-mono-tech tabular-nums">
                      vs_point_pct={prediction.quote_check.vs_point_pct > 0 ? '+' : ''}
                      {prediction.quote_check.vs_point_pct.toFixed(1)}%
                    </Badge>
                    <Badge variant="secondary" className="font-mono-tech">
                      {prediction.quote_check.position}
                    </Badge>
                  </AlertTitle>
                  <AlertDescription>
                    Asking {formatExactCurrency(prediction.quote_check.asking_price)} —{' '}
                    {prediction.quote_check.message}
                  </AlertDescription>
                </Alert>
              )}

              {prediction.warnings.length > 0 && (
                <div className="space-y-2">
                  {prediction.warnings.map((w, idx) => (
                    <Alert key={idx} variant="warning">
                      <AlertIcon>
                        <Info />
                      </AlertIcon>
                      <AlertTitle>Model Warning</AlertTitle>
                      <AlertDescription>{w}</AlertDescription>
                    </Alert>
                  ))}
                </div>
              )}
            </CardPanel>
          </Card>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
            <Card className="border border-border xl:col-span-6">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">TreeSHAP Log-Price Drivers</CardTitle>
                <CardDescription>
                  Per-feature approximate percentage shift relative to model bias in log-price space.
                </CardDescription>
              </CardHeader>
              <CardPanel className="space-y-4">
                {prediction.drivers.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    TreeSHAP explanations are only available for the LightGBM model family.
                  </p>
                ) : (
                  <>
                    <div className="h-72 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={prediction.drivers}
                          layout="vertical"
                          margin={{ top: 6, right: 24, left: 8, bottom: 6 }}
                        >
                          <CartesianGrid
                            strokeDasharray="3 3"
                            horizontal={false}
                            stroke="var(--border)"
                          />
                          <XAxis
                            type="number"
                            stroke="var(--border)"
                            tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                            tickFormatter={(v: number) => `${v > 0 ? '+' : ''}${v}%`}
                          />
                          <YAxis
                            type="category"
                            dataKey="feature"
                            width={150}
                            stroke="var(--border)"
                            tick={{
                              fill: 'var(--muted-foreground)',
                              fontSize: 11,
                              fontFamily: 'var(--font-mono)',
                            }}
                          />
                          <ReferenceLine x={0} stroke="var(--muted-foreground)" strokeOpacity={0.6} />
                          <Tooltip content={<DriverTooltip />} />
                          <Bar dataKey="effect_pct" radius={[3, 3, 3, 3]}>
                            {prediction.drivers.map((entry) => (
                              <Cell
                                key={entry.feature}
                                fill={
                                  entry.effect_pct >= 0
                                    ? 'var(--telemetry-positive)'
                                    : 'var(--telemetry-negative)'
                                }
                              />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>

                    <div className="divide-y divide-border rounded-lg border border-border">
                      {prediction.drivers.map((d) => (
                        <div
                          key={d.feature}
                          className="flex items-center justify-between gap-3 px-3 py-1.5 text-xs"
                        >
                          <div className="min-w-0">
                            <span className="font-mono-tech text-[11px] text-foreground">
                              {d.feature}
                            </span>
                            <span className="ml-2 text-muted-foreground">{d.label}</span>
                          </div>
                          <span
                            className="shrink-0 font-mono-tech font-medium tabular-nums"
                            style={{
                              color:
                                d.effect_pct >= 0
                                  ? 'var(--telemetry-positive)'
                                  : 'var(--telemetry-negative)',
                            }}
                          >
                            {d.effect_pct > 0 ? '+' : ''}
                            {d.effect_pct.toFixed(1)}%
                          </span>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </CardPanel>
            </Card>

            <Card className="border border-border xl:col-span-6">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">Sector Comparables</CardTitle>
                <CardDescription>
                  Recent registered sales in{' '}
                  <span className="font-mono-tech">{prediction.sector}</span> (street level; house
                  numbers omitted).
                </CardDescription>
              </CardHeader>
              <CardPanel>
                <SortableTable
                  caption={`Recent comparables in sector ${prediction.sector}`}
                  rows={prediction.comparables}
                  columns={comparableColumns}
                  rowKey={(row, idx) => `${row.date}-${row.sector}-${row.price}-${idx}`}
                  initialSortKey="date"
                  initialSortDir="desc"
                  emptyMessage="No recent comparable sales recorded in this postcode sector."
                />
              </CardPanel>
            </Card>
          </div>
        </>
      )}

      <JsonContractInspector
        title="Contract 4: POST /predict"
        endpoint="POST /predict"
        requestPayload={lastSubmitted ?? profile}
        responsePayload={prediction ?? undefined}
      />
    </div>
  )
}
