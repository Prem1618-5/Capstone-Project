import { useAppState } from '@/context/AppStateContext'

export function AppFooter() {
  const { info } = useAppState()

  return (
    <footer className="mt-auto border-t border-border bg-card/60">
      <div className="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-6 text-xs leading-relaxed text-muted-foreground sm:px-6">
        <p>
          {info?.disclaimer ??
            'Estimates provide statistical market guidance from historical HM Land Registry transactions and do not constitute a formal RICS valuation or financial advice.'}
        </p>
        <p>
          {info?.attribution ??
            'Contains HM Land Registry data, Office for National Statistics rental statistics, and English Indices of Deprivation (OGL v3.0).'}
        </p>
      </div>
    </footer>
  )
}
