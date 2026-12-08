import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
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
import { AlertTriangle, Info } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { JsonContractInspector } from '@/components/shared/JsonContractInspector'
import { LocationAutocomplete } from '@/components/shared/LocationAutocomplete'
import { SortableTable, type ColumnDef } from '@/components/shared/SortableTable'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Card, CardDescription, CardHeader, CardPanel, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { useAppState } from '@/context/AppStateContext'
import {
  formatExactCurrency,
  formatMoney,
  formatPct,
  PROPERTY_TYPES,
  SERVICE_TYPE_NAME_MAP,
  TYPE_LABEL_MAP,
} from '@/lib/format'
import type {
  LocationSuggestion,
  PropertyTypeCode,
  RentRow,
  SamplePostcode,
} from '@/types/fairvalue'

function normPostcode(pc: string): string {
  return pc.replace(/\s+/g, '').toUpperCase()
}

function deriveDistrict(pc: string): string {
  const clean = pc.trim().toUpperCase()
  const parts = clean.split(/\s+/)
  if (parts.length > 1 && parts[0]) return parts[0]
  if (clean.length >= 5) return clean.slice(0, -3).trim()
  return clean
}

function RentTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean
  payload?: ReadonlyArray<{ name?: string; value?: number; color?: string }>
  label?: string
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <div className="mb-1 font-medium">{label}</div>
      {payload.map((entry, i) => (
        <div key={i} className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">{entry.name}</span>
          <span className="font-mono-tech tabular-nums font-medium">
            {formatExactCurrency(entry.value)}/mo
          </span>
        </div>
      ))}
    </div>
  )
}

export function DevRentYieldView() {
  const {
    areas,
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
  const didAutoFetch = useRef(false)

  useEffect(() => {
    if (didAutoFetch.current) return
    if (!rentData && !rentLoading && !rentError && rentPostcode.trim()) {
      didAutoFetch.current = true
      void runRent(rentPostcode, selectedType)
    }
  }, [rentData, rentLoading, rentError, rentPostcode, runRent, selectedType])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!rentPostcode.trim()) return
    await runRent(rentPostcode, selectedType)
  }

  const handleTypeChange = (nextType: PropertyTypeCode) => {
    setSelectedType(nextType)
    if (rentPostcode.trim()) {
      void runRent(rentPostcode, nextType)
    }
  }

  const handleSelectSuggestion = (item: LocationSuggestion) => {
    if (item.kind === 'postcode') {
      setRentPostcode(item.value)
      void runRent(item.value, selectedType)
      return
    }
    const matchingSample = areas?.sample_postcodes.find(
      (s) =>
        (item.district && s.district === item.district) ||
        (item.lad && s.lad === item.lad),
    )
    if (matchingSample) {
      setRentPostcode(matchingSample.postcode)
      void runRent(matchingSample.postcode, selectedType)
    } else {
      setRentPostcode(item.value)
    }
  }

  const handlePickSample = (sample: SamplePostcode) => {
    setRentPostcode(sample.postcode)
    setSelectedType(sample.suggested_type)
    void runRent(sample.postcode, sample.suggested_type)
  }

  const matchingRentRow = useMemo(() => {
    if (!rentData) return null
    const expectedName = SERVICE_TYPE_NAME_MAP[selectedType]
    return rentData.by_type.find((r) => r.category === expectedName) ?? null
  }, [rentData, selectedType])

  const usingPrediction = Boolean(
    prediction &&
      normPostcode(prediction.postcode) === normPostcode(rentPostcode) &&
      selectedType === profile.property_type,
  )

  const derivedYield = useMemo(() => {
    if (usingPrediction && prediction && matchingRentRow) {
      const lq = matchingRentRow.lq
      const med = matchingRentRow.median
      const uq = matchingRentRow.uq
      return {
        source: 'prediction' as const,
        yieldLow: lq != null && prediction.hi80 > 0 ? (lq * 12) / prediction.hi80 : null,
        yieldMid: med != null && prediction.point > 0 ? (med * 12) / prediction.point : null,
        yieldHigh: uq != null && prediction.lo80 > 0 ? (uq * 12) / prediction.lo80 : null,
        priceLo80: prediction.lo80,
        pricePoint: prediction.point,
        priceHi80: prediction.hi80,
        rentLq: lq,
        rentMedian: med,
        rentUq: uq,
      }
    }

    if (rentScorecard) {
      const lq =
        matchingRentRow?.lq ??
        (typeof rentScorecard.rent_lq === 'number' ? rentScorecard.rent_lq : null)
      const med =
        matchingRentRow?.median ??
        (typeof rentScorecard.rent_median === 'number' ? rentScorecard.rent_median : null)
      const uq =
        matchingRentRow?.uq ??
        (typeof rentScorecard.rent_uq === 'number' ? rentScorecard.rent_uq : null)
      const lo80 = typeof rentScorecard.lo80 === 'number' ? rentScorecard.lo80 : null
      const mid = typeof rentScorecard.price_mid === 'number' ? rentScorecard.price_mid : null
      const hi80 = typeof rentScorecard.hi80 === 'number' ? rentScorecard.hi80 : null
      const yLow =
        typeof rentScorecard.yield_low === 'number'
          ? rentScorecard.yield_low
          : lq != null && hi80 && hi80 > 0
            ? (lq * 12) / hi80
            : null
      const yMid =
        typeof rentScorecard.yield_mid === 'number'
          ? rentScorecard.yield_mid
          : med != null && mid && mid > 0
            ? (med * 12) / mid
            : null
      const yHigh =
        typeof rentScorecard.yield_high === 'number'
          ? rentScorecard.yield_high
          : uq != null && lo80 && lo80 > 0
            ? (uq * 12) / lo80
            : null

      return {
        source: 'scorecard' as const,
        yieldLow: yLow,
        yieldMid: yMid,
        yieldHigh: yHigh,
        priceLo80: lo80,
        pricePoint: mid,
        priceHi80: hi80,
        rentLq: lq,
        rentMedian: med,
        rentUq: uq,
      }
    }

    return null
  }, [usingPrediction, prediction, matchingRentRow, rentScorecard])

  const rentColumns = useMemo<ColumnDef<RentRow>[]>(
    () => [
      {
        key: 'category',
        header: 'Category',
        type: 'text',
        sortValue: (row) => row.category,
        render: (row) => <span className="font-medium text-xs">{row.category}</span>,
      },
      {
        key: 'lq',
        header: 'Lower Quartile (LQ)',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.lq,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatExactCurrency(row.lq)}
          </span>
        ),
      },
      {
        key: 'median',
        header: 'Median',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.median,
        render: (row) => (
          <span className="font-mono-tech text-xs font-semibold tabular-nums">
            {formatExactCurrency(row.median)}
          </span>
        ),
      },
      {
        key: 'uq',
        header: 'Upper Quartile (UQ)',
        type: 'number',
        align: 'right',
        sortValue: (row) => row.uq,
        render: (row) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatExactCurrency(row.uq)}
          </span>
        ),
      },
      {
        key: 'iqr',
        header: 'IQR Spread',
        type: 'number',
        align: 'right',
        sortValue: (row) => (row.uq != null && row.lq != null ? row.uq - row.lq : null),
        render: (row) => (
          <span className="font-mono-tech text-xs text-muted-foreground tabular-nums">
            {row.uq != null && row.lq != null ? formatExactCurrency(row.uq - row.lq) : '–'}
          </span>
        ),
      },
    ],
    [],
  )

  const bedroomChartData = useMemo(
    () =>
      (rentData?.by_bedroom ?? []).filter(
        (r) => r.lq != null || r.median != null || r.uq != null,
      ),
    [rentData],
  )

  const scorecardDistrict =
    (rentScorecard?.district as string | undefined) || deriveDistrict(rentPostcode)

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-foreground">
            ONS Rent Quartiles &amp; Gross Yield Calibration
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Local-authority ONS PRMS rent quartiles uplifted via PIPR, combined with conformal
            price bounds to compute gross yield intervals.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="font-mono-tech">
            GET /rent
          </Badge>
          <Badge variant="outline" className="font-mono-tech">
            GET /scorecard
          </Badge>
        </div>
      </div>

      <Card className="border border-border">
        <CardPanel>
          <form onSubmit={handleSubmit} className="grid grid-cols-1 items-end gap-4 md:grid-cols-12">
            <div className="md:col-span-5">
              <LocationAutocomplete
                id="ml-rent-postcode"
                label="Postcode Lookup"
                value={rentPostcode}
                onChange={setRentPostcode}
                onSelectSuggestion={handleSelectSuggestion}
                samplePostcodes={areas?.sample_postcodes}
                onPickSample={handlePickSample}
                placeholder="e.g. SW11 6AA"
                hint="Maps postcode to local authority (LAD) and district scorecard"
                required
                mono
              />
            </div>

            <div className="space-y-1.5 md:col-span-5">
              <Label>Property Type for Yield Denominator</Label>
              <div className="grid grid-cols-4 gap-1.5" role="group" aria-label="Property type">
                {PROPERTY_TYPES.map((pt) => {
                  const active = selectedType === pt.code
                  return (
                    <button
                      key={pt.code}
                      type="button"
                      aria-pressed={active}
                      onClick={() => handleTypeChange(pt.code)}
                      className={`flex h-9 items-center justify-center gap-1 rounded-lg border px-2 text-xs font-medium transition-colors ${
                        active
                          ? 'border-primary bg-primary/12 text-foreground'
                          : 'border-input bg-background text-muted-foreground hover:bg-accent/50'
                      }`}
                    >
                      <span className="font-mono-tech font-semibold">{pt.code}</span>
                      <span className="hidden lg:inline truncate">{pt.label.split(' ')[0]}</span>
                    </button>
                  )
                })}
              </div>
              <p className="text-xs text-muted-foreground">
                Denominator target: {TYPE_LABEL_MAP[selectedType] ?? selectedType}
              </p>
            </div>

            <div className="md:col-span-2">
              <Button
                type="submit"
                variant="primary"
                size="md"
                loading={rentLoading}
                className="w-full"
              >
                Query rents
              </Button>
            </div>
          </form>

          {rentError && (
            <Alert variant="warning" className="mt-4">
              <AlertIcon>
                <AlertTriangle />
              </AlertIcon>
              <AlertTitle>Rent lookup error</AlertTitle>
              <AlertDescription>{rentError}</AlertDescription>
            </Alert>
          )}
        </CardPanel>
      </Card>

      {rentData && (
        <>
          <Card className="border border-border">
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-base">
                    Derived Gross Yield Range ({TYPE_LABEL_MAP[selectedType] ?? selectedType})
                  </CardTitle>
                  <CardDescription className="mt-1">
                    Area rent authority: {rentData.lad_name}{' '}
                    <span className="font-mono-tech text-foreground">({rentData.lad})</span>
                  </CardDescription>
                </div>
                <Badge
                  variant={derivedYield?.source === 'prediction' ? 'success' : 'secondary'}
                  className="font-mono-tech"
                >
                  {derivedYield?.source === 'prediction'
                    ? `source=POST /predict (${prediction?.postcode})`
                    : `source=GET /scorecard (${scorecardDistrict}/${selectedType})`}
                </Badge>
              </div>
            </CardHeader>
            <CardPanel className="space-y-4">
              {derivedYield ? (
                <>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                    <div className="rounded-lg border border-border bg-muted/40 p-3.5">
                      <div className="text-xs text-muted-foreground">Conservative Low Yield</div>
                      <div className="mt-1 text-2xl font-semibold tabular-nums text-foreground">
                        {formatPct(derivedYield.yieldLow, 2)}
                      </div>
                      <div className="mt-1 font-mono-tech text-[11px] text-muted-foreground tabular-nums">
                        lq×12/hi80 = {formatExactCurrency(derivedYield.rentLq)}×12 /{' '}
                        {formatMoney(derivedYield.priceHi80)}
                      </div>
                    </div>

                    <div className="rounded-lg border border-border bg-muted/40 p-3.5">
                      <div className="text-xs text-muted-foreground">Central Mid Yield</div>
                      <div
                        className="mt-1 text-2xl font-semibold tabular-nums"
                        style={{ color: 'var(--telemetry-accent)' }}
                      >
                        {formatPct(derivedYield.yieldMid, 2)}
                      </div>
                      <div className="mt-1 font-mono-tech text-[11px] text-muted-foreground tabular-nums">
                        median×12/point = {formatExactCurrency(derivedYield.rentMedian)}×12 /{' '}
                        {formatMoney(derivedYield.pricePoint)}
                      </div>
                    </div>

                    <div className="rounded-lg border border-border bg-muted/40 p-3.5">
                      <div className="text-xs text-muted-foreground">Optimistic High Yield</div>
                      <div className="mt-1 text-2xl font-semibold tabular-nums text-foreground">
                        {formatPct(derivedYield.yieldHigh, 2)}
                      </div>
                      <div className="mt-1 font-mono-tech text-[11px] text-muted-foreground tabular-nums">
                        uq×12/lo80 = {formatExactCurrency(derivedYield.rentUq)}×12 /{' '}
                        {formatMoney(derivedYield.priceLo80)}
                      </div>
                    </div>
                  </div>

                  <Alert variant="info">
                    <AlertIcon>
                      <Info />
                    </AlertIcon>
                    <AlertTitle>Yield Formula &amp; Scope</AlertTitle>
                    <AlertDescription>
                      <span>{rentData.period_note}</span> <span>{rentData.note}</span> Gross yields
                      exclude stamp duty, service charges, voids, maintenance, tax, and financing.
                    </AlertDescription>
                  </Alert>
                </>
              ) : (
                <Alert variant="warning">
                  <AlertIcon>
                    <AlertTriangle />
                  </AlertIcon>
                  <AlertTitle>No denominator scorecard available</AlertTitle>
                  <AlertDescription>
                    Neither a matching prediction for{' '}
                    <span className="font-mono-tech">{rentPostcode}</span> ({selectedType}) nor a
                    district scorecard row was found. Run a prediction on this postcode first or pick
                    a postcode with sufficient sales history.
                  </AlertDescription>
                </Alert>
              )}
            </CardPanel>
          </Card>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
            <Card className="border border-border xl:col-span-6">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">Monthly Rents by Bedroom Count</CardTitle>
                <CardDescription>ONS PRMS/PIPR quartiles in GBP per calendar month.</CardDescription>
              </CardHeader>
              <CardPanel>
                <SortableTable
                  caption={`Monthly rents by bedroom count in ${rentData.lad_name}`}
                  rows={rentData.by_bedroom}
                  columns={rentColumns}
                  rowKey={(row) => row.category}
                />
              </CardPanel>
            </Card>

            <Card className="border border-border xl:col-span-6">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">Monthly Rents by Property Type</CardTitle>
                <CardDescription>
                  Used as the numerator for Contract 5 gross yield bounds.
                </CardDescription>
              </CardHeader>
              <CardPanel>
                <SortableTable
                  caption={`Monthly rents by property type in ${rentData.lad_name}`}
                  rows={rentData.by_type}
                  columns={rentColumns}
                  rowKey={(row) => row.category}
                />
              </CardPanel>
            </Card>
          </div>

          {bedroomChartData.length > 0 && (
            <Card className="border border-border">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">
                  Quartile Distribution by Bedroom ({rentData.lad_name})
                </CardTitle>
                <CardDescription>{rentData.period_note}</CardDescription>
              </CardHeader>
              <CardPanel>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={bedroomChartData}
                      margin={{ top: 8, right: 20, left: 8, bottom: 8 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
                      <XAxis
                        dataKey="category"
                        stroke="var(--border)"
                        tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                      />
                      <YAxis
                        stroke="var(--border)"
                        tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                        tickFormatter={(v: number) => `£${v.toLocaleString('en-GB')}`}
                      />
                      <Tooltip content={<RentTooltip />} />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar
                        dataKey="lq"
                        name="Lower Quartile"
                        fill="var(--muted-foreground)"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="median"
                        name="Median"
                        fill="var(--telemetry-accent)"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="uq"
                        name="Upper Quartile"
                        fill="var(--telemetry-positive)"
                        radius={[3, 3, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardPanel>
            </Card>
          )}
        </>
      )}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <JsonContractInspector
          title="GET /rent"
          endpoint={`GET /rent?postcode=${encodeURIComponent(rentPostcode)}`}
          responsePayload={rentData ?? undefined}
        />
        <JsonContractInspector
          title="GET /scorecard"
          endpoint={`GET /scorecard?district=${encodeURIComponent(scorecardDistrict)}&property_type=${selectedType}`}
          responsePayload={rentScorecard ?? undefined}
        />
      </div>
    </div>
  )
}
