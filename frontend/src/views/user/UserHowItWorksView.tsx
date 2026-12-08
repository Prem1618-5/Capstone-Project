import { AlertTriangle, Cpu } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { useAppState } from '@/context/AppStateContext'

function formatDataMonth(raw: unknown): string | null {
  if (typeof raw !== 'string') return null
  const ymMatch = /^(\d{4})-(\d{2})/.exec(raw.trim())
  if (!ymMatch) return raw
  const dt = new Date(Date.UTC(Number(ymMatch[1]), Number(ymMatch[2]) - 1, 1))
  return new Intl.DateTimeFormat('en-GB', {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(dt)
}

export function UserHowItWorksView() {
  const { info, setMode } = useAppState()

  const meta = info?.meta ?? {}
  const metrics = (meta.metrics ?? {}) as Record<string, unknown>

  const mdapePct =
    typeof metrics.mdape === 'number' ? Math.round(metrics.mdape * 100) : 9
  const within20Pct =
    typeof metrics.within_20 === 'number' ? Math.round(metrics.within_20 * 100) : 79
  const coveragePct =
    typeof metrics.coverage_80 === 'number' ? Math.round(metrics.coverage_80 * 100) : 78
  const nTrainRaw =
    typeof meta.n_train_production === 'number'
      ? meta.n_train_production
      : typeof meta.n_train === 'number'
        ? meta.n_train
        : null

  const dataEndLabel = formatDataMonth(meta.data_end)
  const servingMonthLabel = formatDataMonth(meta.serving_month)

  return (
    <div className="max-w-4xl space-y-8">
      <header className="max-w-2xl space-y-2">
        <h1 className="font-display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
          How fairvalue builds your guide
        </h1>
        <p className="text-base text-muted-foreground leading-relaxed">
          An honest, transparent look at where our numbers come from, how accurate they tend to
          be, and what you should always check in person before buying or letting.
        </p>
      </header>

      <section className="rounded-xl border border-border bg-card p-6 sm:p-7 space-y-5">
        <div className="space-y-1">
          <h2 className="text-xl font-semibold text-foreground">Where the numbers come from</h2>
          <p className="text-sm text-muted-foreground max-w-prose">
            Every estimate in this guide is grounded in official UK public datasets covering
            addresses within 50 km of central London.
          </p>
        </div>

        <div className="divide-y divide-border border-t border-border">
          <div className="py-4 grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-6">
            <h3 className="md:col-span-4 text-sm font-semibold text-foreground">
              HM Land Registry registered sales
            </h3>
            <p className="md:col-span-8 text-sm text-muted-foreground leading-relaxed">
              Every completed residential sale recorded across England since 1995, including sale
              price, date, home type, freehold or leasehold status, and whether the property was
              newly built.
            </p>
          </div>

          <div className="py-4 grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-6">
            <h3 className="md:col-span-4 text-sm font-semibold text-foreground">
              Ordnance Survey locations
            </h3>
            <p className="md:col-span-8 text-sm text-muted-foreground leading-relaxed">
              Official postcode coordinates let us compare properties along your street and
              neighbouring postcodes rather than lumping large towns together.
            </p>
          </div>

          <div className="py-4 grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-6">
            <h3 className="md:col-span-4 text-sm font-semibold text-foreground">
              Office for National Statistics rents
            </h3>
            <p className="md:col-span-8 text-sm text-muted-foreground leading-relaxed">
              Official local council rent surveys by bedroom count and property type, kept up to
              date using monthly regional private rent price tracking.
            </p>
          </div>

          <div className="py-4 grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-6">
            <h3 className="md:col-span-4 text-sm font-semibold text-foreground">
              English Indices of Deprivation (2025)
            </h3>
            <p className="md:col-span-8 text-sm text-muted-foreground leading-relaxed">
              Government neighbourhood indicators reflecting local services, living environment,
              crime, and community resources around each postcode district.
            </p>
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-border bg-card p-6 sm:p-7 space-y-5">
        <div className="space-y-1.5">
          <h2 className="text-xl font-semibold text-foreground">
            How accurate the estimates are
          </h2>
          <p className="text-sm text-muted-foreground max-w-prose leading-relaxed">
            Before publishing estimates, we test the system against tens of thousands of real
            registered sales it has never seen before.
            {nTrainRaw != null &&
              ` This edition learns from ${nTrainRaw.toLocaleString('en-GB')} registered London and commuter-belt property sales`}
            {dataEndLabel ? ` up to ${dataEndLabel}` : ''}
            {servingMonthLabel ? `, aligned to ${servingMonthLabel} market prices` : ''}.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="rounded-lg border border-border bg-muted/35 p-4 space-y-1">
            <p className="font-display text-3xl font-semibold tabular-nums text-foreground">
              ~{mdapePct}%
            </p>
            <p className="text-sm font-medium text-foreground">Typical difference</p>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Half of real registered sales finish within about {mdapePct}% of our estimated home
              value.
            </p>
          </div>

          <div className="rounded-lg border border-border bg-muted/35 p-4 space-y-1">
            <p className="font-display text-3xl font-semibold tabular-nums text-foreground">
              {within20Pct}%
            </p>
            <p className="text-sm font-medium text-foreground">Within 20% of sale price</p>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Around {within20Pct}% of completed sales fall within 20% of the single estimated
              figure.
            </p>
          </div>

          <div className="rounded-lg border border-primary/35 bg-accent/40 p-4 space-y-1">
            <p className="font-display text-3xl font-semibold tabular-nums text-foreground">
              ~{Math.round(coveragePct / 10)} in 10
            </p>
            <p className="text-sm font-medium text-foreground">Inside the typical range</p>
            <p className="text-xs text-muted-foreground leading-relaxed">
              About {coveragePct}% of actual sales finish inside the Typical Selling Range shown
              for that home.
            </p>
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-border bg-card p-6 sm:p-7 space-y-4">
        <h2 className="text-xl font-semibold text-foreground">What this tool cannot see</h2>
        <p className="text-sm text-muted-foreground max-w-prose">
          Public sale records describe location and property type very well, but they never tell
          the whole story of an individual house or flat. Always verify these details directly:
        </p>

        <ul className="space-y-3 text-sm text-foreground">
          <li className="rounded-lg border border-border/80 bg-background px-4 py-3">
            <span className="font-semibold">Interior condition and renovations: </span>
            <span className="text-muted-foreground">
              Recent extensions, loft conversions, kitchen upgrades, damp, or structural repairs do
              not appear in Land Registry sale records.
            </span>
          </li>
          <li className="rounded-lg border border-border/80 bg-background px-4 py-3">
            <span className="font-semibold">Remaining lease length and charges: </span>
            <span className="text-muted-foreground">
              For flats and leasehold homes, leases under 80–85 years, high service charges, or
              escalating ground rent can reduce value sharply.
            </span>
          </li>
          <li className="rounded-lg border border-border/80 bg-background px-4 py-3">
            <span className="font-semibold">Floor area and energy efficiency: </span>
            <span className="text-muted-foreground">
              Exact internal square footage, layout quirks, garden size, and heating or insulation
              ratings are not included here unless separately matched.
            </span>
          </li>
          <li className="rounded-lg border border-border/80 bg-background px-4 py-3">
            <span className="font-semibold">Flood risk and local planning: </span>
            <span className="text-muted-foreground">
              Check official government flood risk maps, conservation area rules, and nearby
              planning notices for any specific address.
            </span>
          </li>
          <li className="rounded-lg border border-border/80 bg-background px-4 py-3">
            <span className="font-semibold">Buying and letting expenses: </span>
            <span className="text-muted-foreground">
              Rental returns shown are gross estimates before stamp duty, surveys, legal fees,
              maintenance, empty periods, letting fees, tax, and mortgage costs.
            </span>
          </li>
        </ul>

        <Alert variant="warning">
          <AlertIcon>
            <AlertTriangle />
          </AlertIcon>
          <AlertTitle>Information only, not financial or legal advice</AlertTitle>
          <AlertDescription>
            Use this guide alongside an independent RICS valuation, building survey, and qualified
            legal or mortgage advice before making an offer.
          </AlertDescription>
        </Alert>
      </section>

      <section className="rounded-xl border border-border bg-accent/35 p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="space-y-1 max-w-xl">
          <div className="flex items-center gap-2 text-foreground">
            <Cpu className="size-4 text-primary shrink-0" />
            <h2 className="text-base font-semibold">Curious about the technical model?</h2>
          </div>
          <p className="text-sm text-muted-foreground leading-relaxed">
            Switch to the technical workbench to inspect model accuracy comparisons, feature
            weights, data provenance, and system calibration details.
          </p>
        </div>
        <Button
          type="button"
          variant="secondary"
          className="shrink-0"
          onClick={() => setMode('ml')}
        >
          Open ML Workbench
        </Button>
      </section>

      {info?.attribution && (
        <footer className="border-t border-border pt-4 text-xs text-muted-foreground leading-relaxed">
          <p>{info.attribution}</p>
        </footer>
      )}
    </div>
  )
}
