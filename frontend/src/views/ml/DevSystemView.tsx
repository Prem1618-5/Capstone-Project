import { useState } from 'react'
import { Activity, AlertTriangle, CheckCircle2, ChevronDown, Database, ShieldAlert } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { JsonContractInspector } from '@/components/shared/JsonContractInspector'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Card, CardDescription, CardHeader, CardPanel, CardTitle } from '@/components/ui/card'
import {
  Collapsible,
  CollapsiblePanel,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { useAppState } from '@/context/AppStateContext'
import { api } from '@/lib/api'

interface HealthProbeState {
  status: string
  version: string
  latencyMs: number
  checkedAt: string
}

const SDG_ITEMS = [
  {
    code: 'SDG 8',
    title: 'Decent Work and Economic Growth',
    body: 'Free, open price bands and gross yield intervals let first-time buyers, renters, and small landlords negotiate on equal terms with proprietary valuation tools.',
  },
  {
    code: 'SDG 9',
    title: 'Industry, Innovation and Infrastructure',
    body: 'An open, reproducible, provenance-logged pipeline over official UK registries with written data contracts that anyone can audit and rerun.',
  },
  {
    code: 'SDG 11',
    title: 'Sustainable Cities and Communities',
    body: 'Catchment-wide comparison of fair price, rent, growth, volatility, and IoD 2025 neighbourhood deprivation across the 50 km London commuter belt.',
  },
]

export function DevSystemView() {
  const { info } = useAppState()
  const [healthLoading, setHealthLoading] = useState(false)
  const [healthResult, setHealthResult] = useState<HealthProbeState | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)
  const [infoOpen, setInfoOpen] = useState(false)

  const meta = info?.meta ?? {}
  const features = Array.isArray(meta.features) ? (meta.features as string[]) : []
  const catchment = (meta.catchment ?? {}) as Record<string, unknown>
  const split = (meta.split ?? {}) as Record<string, unknown>
  const rentMeta = (meta.rent_meta ?? {}) as Record<string, unknown>
  const epcUsed = Boolean(meta.epc_used)

  const handlePingHealth = async () => {
    setHealthLoading(true)
    setHealthError(null)
    const t0 = performance.now()
    try {
      const res = await api.health()
      const elapsed = Math.round(performance.now() - t0)
      setHealthResult({
        status: res.status,
        version: res.version,
        latencyMs: elapsed,
        checkedAt: new Date().toLocaleTimeString('en-GB', { hour12: false }),
      })
    } catch (err) {
      setHealthError(err instanceof Error ? err.message : 'Health probe failed.')
      setHealthResult(null)
    } finally {
      setHealthLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-foreground">
            System Runtime, Contracts &amp; Governance
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Live FastAPI health probe, exported artifact metadata, feature schema, SDG alignment,
            and model limitations.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="font-mono-tech">
            GET /health
          </Badge>
          <Badge variant="outline" className="font-mono-tech">
            GET /info
          </Badge>
        </div>
      </div>

      <Card className="border border-border">
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Activity className="size-4" style={{ color: 'var(--telemetry-accent)' }} />
                <span>Live API Health Probe</span>
              </CardTitle>
              <CardDescription>
                Checks <span className="font-mono-tech">GET /health</span> responsiveness and
                reported service version.
              </CardDescription>
            </div>
            <Button variant="secondary" loading={healthLoading} onClick={() => void handlePingHealth()}>
              Ping /health
            </Button>
          </div>
        </CardHeader>
        <CardPanel>
          {healthError && (
            <Alert variant="warning">
              <AlertIcon>
                <AlertTriangle />
              </AlertIcon>
              <AlertTitle>Health check failed</AlertTitle>
              <AlertDescription>{healthError}</AlertDescription>
            </Alert>
          )}
          {healthResult && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">status</div>
                <div className="mt-1 flex items-center gap-1.5">
                  <CheckCircle2
                    className="size-4"
                    style={{ color: 'var(--telemetry-positive)' }}
                  />
                  <span className="font-mono-tech text-sm font-semibold">
                    {healthResult.status}
                  </span>
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">version</div>
                <div className="mt-1 font-mono-tech text-sm font-semibold">
                  {healthResult.version}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">Round-trip Latency</div>
                <div className="mt-1 font-mono-tech text-sm font-semibold tabular-nums">
                  {healthResult.latencyMs} ms
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">Checked At</div>
                <div className="mt-1 font-mono-tech text-sm font-semibold tabular-nums">
                  {healthResult.checkedAt}
                </div>
              </div>
            </div>
          )}
          {!healthResult && !healthError && (
            <p className="text-xs text-muted-foreground">
              Click <span className="font-medium text-foreground">Ping /health</span> to verify the
              live backend endpoint.
            </p>
          )}
        </CardPanel>
      </Card>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Card className="border border-border xl:col-span-6">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <Database className="size-4 text-muted-foreground" />
              <span>Artifact Metadata (info.meta)</span>
            </CardTitle>
            <CardDescription>
              Production training cut, serving month, and temporal evaluation boundaries.
            </CardDescription>
          </CardHeader>
          <CardPanel className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">config</div>
                <div className="mt-1 font-mono-tech text-sm font-semibold">
                  {String(meta.config ?? '–')}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">mode</div>
                <div className="mt-1 font-mono-tech text-sm font-semibold">
                  {String(meta.mode ?? '–')}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">serving_month</div>
                <div className="mt-1 font-mono-tech text-sm font-semibold tabular-nums">
                  {String(meta.serving_month ?? '–')}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">data_start</div>
                <div className="mt-1 font-mono-tech text-sm font-semibold tabular-nums">
                  {String(meta.data_start ?? '–')}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">data_end</div>
                <div className="mt-1 font-mono-tech text-sm font-semibold tabular-nums">
                  {String(meta.data_end ?? '–')}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">epc_used</div>
                <div className="mt-1 font-mono-tech text-sm font-semibold">
                  {String(epcUsed)}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3 sm:col-span-2">
                <div className="text-xs text-muted-foreground">n_train_production</div>
                <div className="mt-1 font-mono-tech text-base font-semibold tabular-nums">
                  {typeof meta.n_train_production === 'number'
                    ? meta.n_train_production.toLocaleString('en-GB')
                    : '–'}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">n_calib_production</div>
                <div className="mt-1 font-mono-tech text-base font-semibold tabular-nums">
                  {typeof meta.n_calib_production === 'number'
                    ? meta.n_calib_production.toLocaleString('en-GB')
                    : '–'}
                </div>
              </div>
            </div>

            {Object.keys(split).length > 0 && (
              <div className="rounded-lg border border-border bg-muted/20 p-3">
                <div className="mb-2 text-xs font-medium text-foreground">
                  Out-of-Time Evaluation Split
                </div>
                <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs sm:grid-cols-3">
                  {Object.entries(split).map(([k, v]) => (
                    <div key={k} className="flex items-center justify-between gap-2">
                      <span className="font-mono-tech text-muted-foreground">{k}</span>
                      <span className="font-mono-tech font-medium tabular-nums">
                        {v == null ? 'null' : String(v)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {Object.keys(rentMeta).length > 0 && (
              <div className="rounded-lg border border-border bg-muted/20 p-3 text-xs">
                <div className="mb-1 font-medium text-foreground">ONS Rent Alignment</div>
                <div className="flex flex-wrap gap-3 font-mono-tech text-muted-foreground">
                  <span>prms_period={String(rentMeta.prms_period ?? '–')}</span>
                  <span>pipr_latest_month={String(rentMeta.pipr_latest_month ?? '–')}</span>
                </div>
              </div>
            )}
          </CardPanel>
        </Card>

        <Card className="border border-border xl:col-span-6">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Catchment Geometry &amp; Feature Schema</CardTitle>
            <CardDescription>
              Spatial ring boundaries around Charing Cross and Contract 2 model feature list.
            </CardDescription>
          </CardHeader>
          <CardPanel className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">Centre</div>
                <div className="mt-1 text-sm font-semibold">
                  {String(catchment.name ?? 'Charing Cross')}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">BNG (E, N)</div>
                <div className="mt-1 font-mono-tech text-xs font-semibold tabular-nums">
                  {String(catchment.easting ?? '–')}, {String(catchment.northing ?? '–')}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-muted/35 p-3">
                <div className="text-xs text-muted-foreground">Serving / Train / Load</div>
                <div className="mt-1 font-mono-tech text-xs font-semibold tabular-nums">
                  {String(catchment.radius_km ?? '–')} / {String(catchment.train_ring_km ?? '–')} /{' '}
                  {String(catchment.load_ring_km ?? '–')} km
                </div>
              </div>
            </div>

            <div>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-medium text-foreground">
                  Model Features (Contract 2)
                </span>
                <Badge variant="secondary" size="sm" className="font-mono-tech tabular-nums">
                  {features.length} features
                </Badge>
              </div>
              {features.length === 0 ? (
                <p className="text-xs text-muted-foreground">Feature schema not loaded yet.</p>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {features.map((feat) => (
                    <Badge key={feat} variant="outline" size="sm" className="font-mono-tech">
                      {feat}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          </CardPanel>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Card className="border border-border xl:col-span-6">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Sustainable Development Goals Alignment</CardTitle>
          </CardHeader>
          <CardPanel className="space-y-3">
            {SDG_ITEMS.map((sdg) => (
              <div key={sdg.code} className="rounded-lg border border-border bg-muted/25 p-3">
                <div className="flex items-center gap-2">
                  <Badge variant="info" size="sm" className="font-mono-tech">
                    {sdg.code}
                  </Badge>
                  <span className="text-sm font-medium text-foreground">{sdg.title}</span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{sdg.body}</p>
              </div>
            ))}
          </CardPanel>
        </Card>

        <Card className="border border-border xl:col-span-6">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldAlert className="size-4 text-muted-foreground" />
              <span>Known Limitations &amp; Attribution</span>
            </CardTitle>
          </CardHeader>
          <CardPanel className="space-y-4">
            <ul className="space-y-2 text-xs leading-relaxed text-muted-foreground">
              <li>
                {epcUsed
                  ? 'EPC floor area and energy ratings are enabled via address matching; unmatched homes rely on area and repeat-sale signals.'
                  : 'No EPC floor area in this build (epc_used=false). Internal size, room count, and condition are unobserved, widening bands where dispersion is high.'}
              </li>
              <li>
                No remaining lease length in open Land Registry data; short leases can reduce flat
                values sharply below statistical intervals.
              </li>
              <li>
                Rents are ONS local-authority quartiles uplifted by PIPR (not quality-adjusted);
                yields are gross before stamp duty, service charges, maintenance, voids, tax, and
                finance.
              </li>
              <li>
                Conformal coverage is calibrated on recent sales; rapid macro shocks can shift
                exchangeability. Past index growth describes history and is not a forecast.
              </li>
              <li>
                The optimizer evaluates district-by-type profiles rather than live individual
                listings. Hardest segments remain prime central London, flats, first sales, and
                properties over £2m.
              </li>
            </ul>

            {info?.disclaimer && (
              <Alert variant="warning">
                <AlertIcon>
                  <AlertTriangle />
                </AlertIcon>
                <AlertTitle>Decision-Support Disclaimer</AlertTitle>
                <AlertDescription>{info.disclaimer}</AlertDescription>
              </Alert>
            )}

            {info?.attribution && (
              <div className="rounded-lg border border-border bg-muted/25 p-3 text-xs leading-relaxed text-muted-foreground">
                <div className="mb-1 font-medium text-foreground">Open Data Attribution</div>
                {info.attribution}
              </div>
            )}
          </CardPanel>
        </Card>
      </div>

      <Collapsible
        open={infoOpen}
        onOpenChange={setInfoOpen}
        className="rounded-xl border border-border bg-card"
      >
        <CollapsibleTrigger className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-medium text-foreground hover:bg-accent/40">
          <span className="flex items-center gap-2">
            <span>Inspect Raw GET /info Payload</span>
            <Badge variant="outline" size="sm" className="font-mono-tech">
              JSON
            </Badge>
          </span>
          <ChevronDown
            className={`size-4 text-muted-foreground transition-transform ${
              infoOpen ? 'rotate-180' : ''
            }`}
          />
        </CollapsibleTrigger>
        <CollapsiblePanel>
          <div className="border-t border-border p-4">
            <JsonContractInspector
              title="GET /info"
              endpoint="GET /info"
              responsePayload={info ?? undefined}
            />
          </div>
        </CollapsiblePanel>
      </Collapsible>
    </div>
  )
}
