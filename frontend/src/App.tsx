import { lazy, Suspense } from 'react'
import { TooltipProvider } from '@/components/ui/tooltip'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { AppFooter } from '@/components/shell/AppFooter'
import { AppHeader } from '@/components/shell/AppHeader'
import { AppStateProvider, useAppState } from '@/context/AppStateContext'
import { UserHomePriceView } from '@/views/user/UserHomePriceView'
import { AlertTriangle } from 'lucide-react'

const UserRentReturnView = lazy(() =>
  import('@/views/user/UserRentReturnView').then((m) => ({ default: m.UserRentReturnView })),
)
const UserAreaFinderView = lazy(() =>
  import('@/views/user/UserAreaFinderView').then((m) => ({ default: m.UserAreaFinderView })),
)
const UserNeighbourhoodsView = lazy(() =>
  import('@/views/user/UserNeighbourhoodsView').then((m) => ({
    default: m.UserNeighbourhoodsView,
  })),
)
const UserHowItWorksView = lazy(() =>
  import('@/views/user/UserHowItWorksView').then((m) => ({ default: m.UserHowItWorksView })),
)

const DevPredictView = lazy(() =>
  import('@/views/ml/DevPredictView').then((m) => ({ default: m.DevPredictView })),
)
const DevRentYieldView = lazy(() =>
  import('@/views/ml/DevRentYieldView').then((m) => ({ default: m.DevRentYieldView })),
)
const DevOptimizerView = lazy(() =>
  import('@/views/ml/DevOptimizerView').then((m) => ({ default: m.DevOptimizerView })),
)
const DevAreaIndexView = lazy(() =>
  import('@/views/ml/DevAreaIndexView').then((m) => ({ default: m.DevAreaIndexView })),
)
const DevMLBenchmarksView = lazy(() =>
  import('@/views/ml/DevMLBenchmarksView').then((m) => ({ default: m.DevMLBenchmarksView })),
)
const DevSystemView = lazy(() =>
  import('@/views/ml/DevSystemView').then((m) => ({ default: m.DevSystemView })),
)

function ViewFallback() {
  return (
    <div className="space-y-4 rounded-xl border border-border bg-card p-6 animate-pulse" aria-busy="true">
      <div className="h-7 w-1/3 rounded bg-muted" />
      <div className="h-4 w-2/3 rounded bg-muted" />
      <div className="h-56 w-full rounded bg-muted" />
    </div>
  )
}

function ActiveView() {
  const { mode, userTab, mlTab, bootError } = useAppState()

  return (
    <div className="flex min-h-dvh flex-col bg-background text-foreground">
      <AppHeader />

      <main
        id="main-content"
        tabIndex={-1}
        className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 outline-none sm:px-6 sm:py-8"
      >
        {bootError ? (
          <Alert variant="error" className="mb-6">
            <AlertTriangle className="size-4" aria-hidden="true" />
            <AlertTitle>Backend connection issue</AlertTitle>
            <AlertDescription>
              {bootError} Ensure the FastAPI service is running with trained artifacts.
            </AlertDescription>
          </Alert>
        ) : null}

        <Suspense fallback={<ViewFallback />}>
          {mode === 'user' ? (
            <>
              {userTab === 'home-price' ? <UserHomePriceView /> : null}
              {userTab === 'rent-return' ? <UserRentReturnView /> : null}
              {userTab === 'area-finder' ? <UserAreaFinderView /> : null}
              {userTab === 'neighbourhoods' ? <UserNeighbourhoodsView /> : null}
              {userTab === 'how-it-works' ? <UserHowItWorksView /> : null}
            </>
          ) : (
            <>
              {mlTab === 'predict' ? <DevPredictView /> : null}
              {mlTab === 'rent' ? <DevRentYieldView /> : null}
              {mlTab === 'optimizer' ? <DevOptimizerView /> : null}
              {mlTab === 'explorer' ? <DevAreaIndexView /> : null}
              {mlTab === 'benchmarks' ? <DevMLBenchmarksView /> : null}
              {mlTab === 'system' ? <DevSystemView /> : null}
            </>
          )}
        </Suspense>
      </main>

      <AppFooter />
    </div>
  )
}

export default function App() {
  return (
    <TooltipProvider>
      <AppStateProvider>
        <ActiveView />
      </AppStateProvider>
    </TooltipProvider>
  )
}
