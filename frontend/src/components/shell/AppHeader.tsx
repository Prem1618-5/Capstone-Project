import { useEffect, useRef } from 'react'
import { Compass, MapPin, Monitor, Moon, SlidersHorizontal, Sun } from 'lucide-react'
import { AppleMailTabs, type AppleMailTab } from '@/components/ui/apple-mail-tabs'
import { useAppState } from '@/context/AppStateContext'
import { cn } from '@/lib/utils'
import type { AppMode, MLTabId, ThemeOverride, UserTabId } from '@/types/fairvalue'

const MODE_TABS: readonly AppleMailTab<AppMode>[] = [
  {
    value: 'user',
    label: 'Everyday Guide',
    icon: Compass,
    activeClassName: 'bg-primary text-primary-foreground',
  },
  {
    value: 'ml',
    label: 'ML Workbench',
    icon: SlidersHorizontal,
    activeClassName: 'bg-primary text-primary-foreground',
  },
]

const USER_NAV_ITEMS: readonly { id: UserTabId; label: string }[] = [
  { id: 'home-price', label: 'Home Price' },
  { id: 'rent-return', label: 'Rent & Return' },
  { id: 'area-finder', label: 'Area Finder' },
  { id: 'neighbourhoods', label: 'Neighbourhoods' },
  { id: 'how-it-works', label: 'How It Works' },
]

const ML_NAV_ITEMS: readonly { id: MLTabId; label: string }[] = [
  { id: 'predict', label: 'Fair Price & SHAP' },
  { id: 'rent', label: 'Rent & Yield' },
  { id: 'optimizer', label: 'Optimizer & MILP' },
  { id: 'explorer', label: 'Area Index' },
  { id: 'benchmarks', label: 'ML Benchmarks & Ablations' },
  { id: 'system', label: 'System & Contracts' },
]

const NEXT_THEME: Record<ThemeOverride, ThemeOverride> = {
  auto: 'light',
  light: 'dark',
  dark: 'auto',
}

export function AppHeader() {
  const {
    mode,
    setMode,
    themeOverride,
    setThemeOverride,
    resolvedTheme,
    userTab,
    setUserTab,
    mlTab,
    setMlTab,
    prediction,
    rentData,
    rentPostcode,
  } = useAppState()

  const activePostcode = prediction?.postcode || (rentData ? rentPostcode : null)
  const activeAreaName = prediction?.lad_name ?? rentData?.lad_name ?? null
  const activeNavRef = useRef<HTMLButtonElement | null>(null)

  useEffect(() => {
    activeNavRef.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [mode, userTab, mlTab])

  const themeLabel =
    themeOverride === 'auto' ? 'Auto' : themeOverride === 'light' ? 'Light' : 'Dark'
  const nextThemeLabel =
    NEXT_THEME[themeOverride] === 'auto'
      ? 'Auto'
      : NEXT_THEME[themeOverride] === 'light'
        ? 'Light'
        : 'Dark'

  const themeAriaLabel =
    themeOverride === 'auto'
      ? `${themeLabel} theme (currently ${resolvedTheme}). Switch to ${nextThemeLabel} theme.`
      : `${themeLabel} theme. Switch to ${nextThemeLabel} theme.`

  const ThemeIcon =
    themeOverride === 'auto' ? Monitor : themeOverride === 'light' ? Sun : Moon

  return (
    <header className="sticky top-0 z-30 border-b border-border bg-card/95 backdrop-blur-sm">
      <a
        href="#main-content"
        className="visually-hidden fixed left-3 top-3 z-50 rounded-md border border-border bg-card px-3.5 py-2 text-sm font-medium text-foreground shadow-md"
      >
        Skip to main content
      </a>

      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3 py-3">
          <div className="flex items-center gap-3">
            <span
              className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-border bg-secondary/70 text-primary"
              aria-hidden="true"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="size-5"
              >
                <path d="M3 10.5 12 3l9 7.5" />
                <path d="M5.5 9.5V20h13V9.5" />
                <path d="M9.5 20v-5.5a2.5 2.5 0 0 1 5 0V20" />
              </svg>
            </span>

            <div className="flex flex-col">
              <span className="font-display text-xl font-semibold leading-tight tracking-tight text-foreground">
                fairvalue
              </span>
              <span className="text-xs leading-snug text-muted-foreground">
                London 50 km Catchment
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2 sm:gap-2.5 max-w-full">
            {activePostcode ? (
              <div className="inline-flex items-center gap-1.5 rounded-md border border-border bg-muted/70 px-2 py-1 text-xs text-foreground sm:px-2.5 sm:py-1.5">
                <MapPin className="size-3.5 shrink-0 text-primary" aria-hidden="true" />
                <span
                  className={cn(
                    'font-medium',
                    mode === 'ml' ? 'font-mono-tech' : 'tabular-nums',
                  )}
                >
                  {activePostcode}
                </span>
                {activeAreaName ? (
                  <span className="hidden text-muted-foreground md:inline">
                    {activeAreaName}
                  </span>
                ) : null}
              </div>
            ) : null}

            <AppleMailTabs
              compact
              aria-label="Experience mode"
              tabs={MODE_TABS}
              value={mode}
              onValueChange={setMode}
              className="max-w-full w-auto"
              tabClassName="bg-secondary text-secondary-foreground hover:bg-accent hover:text-accent-foreground"
              activeTabClassName="bg-primary text-primary-foreground hover:bg-primary hover:text-primary-foreground"
            />

            <button
              type="button"
              onClick={() => setThemeOverride(NEXT_THEME[themeOverride])}
              aria-label={themeAriaLabel}
              className="inline-flex h-9 min-w-9 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-border bg-card px-2.5 text-xs font-medium text-foreground transition-colors hover:bg-muted"
            >
              <ThemeIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              <span className="hidden sm:inline">{themeLabel}</span>
            </button>
          </div>
        </div>

        <nav
          aria-label="Primary"
          className="no-scrollbar -mb-px flex scroll-px-3 items-center gap-1 overflow-x-auto border-t border-border/60 px-0.5 py-1"
        >
          {mode === 'user'
            ? USER_NAV_ITEMS.map((item) => {
                const active = userTab === item.id
                return (
                  <button
                    key={item.id}
                    ref={active ? activeNavRef : undefined}
                    type="button"
                    aria-current={active ? 'page' : undefined}
                    onClick={() => setUserTab(item.id)}
                    className={cn(
                      'min-h-10 shrink-0 whitespace-nowrap rounded-t-md border-b-2 px-3 py-2 text-sm transition-colors focus-visible:outline-offset-[-2px]',
                      active
                        ? 'border-primary font-semibold text-foreground forced-colors:underline forced-colors:decoration-2'
                        : 'border-transparent font-medium text-muted-foreground hover:border-border hover:text-foreground',
                    )}
                  >
                    {item.label}
                  </button>
                )
              })
            : ML_NAV_ITEMS.map((item) => {
                const active = mlTab === item.id
                return (
                  <button
                    key={item.id}
                    ref={active ? activeNavRef : undefined}
                    type="button"
                    aria-current={active ? 'page' : undefined}
                    onClick={() => setMlTab(item.id)}
                    className={cn(
                      'min-h-10 shrink-0 whitespace-nowrap rounded-t-md border-b-2 px-3 py-2 text-sm transition-colors focus-visible:outline-offset-[-2px]',
                      active
                        ? 'border-primary font-semibold text-foreground forced-colors:underline forced-colors:decoration-2'
                        : 'border-transparent font-medium text-muted-foreground hover:border-border hover:text-foreground',
                    )}
                  >
                    {item.label}
                  </button>
                )
              })}
        </nav>
      </div>
    </header>
  )
}
