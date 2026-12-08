import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { api } from '@/lib/api'
import type {
  AppMode,
  AreasResponse,
  InfoResponse,
  MLDiagnosticsResponse,
  MLTabId,
  OptimizeRequest,
  OptimizeResponse,
  PredictResponse,
  PropertyProfile,
  PropertyTypeCode,
  RentResponse,
  ThemeOverride,
  UserTabId,
} from '@/types/fairvalue'

const DEFAULT_PROFILE: PropertyProfile = {
  postcode: 'SW11 6AA',
  property_type: 'F',
  tenure: 'L',
  new_build: false,
  previous_price: null,
  previous_date: null,
  floor_area: null,
  asking_price: null,
}

const DEFAULT_OPTIMIZE_REQUEST: OptimizeRequest = {
  budget: 450_000,
  property_types: ['F', 'T'],
  weights: {
    appreciation: 1.0,
    yield: 1.0,
    neighbourhood: 1.0,
    stability: 1.0,
  },
  max_distance_km: 50,
  min_imd_decile: null,
  conservative: true,
  n_results: 10,
  min_sales: 10,
  portfolio_budget: null,
  portfolio_size: 3,
  max_per_lad: 1,
}

const USER_TO_ML_TAB: Record<UserTabId, MLTabId> = {
  'home-price': 'predict',
  'rent-return': 'rent',
  'area-finder': 'optimizer',
  neighbourhoods: 'explorer',
  'how-it-works': 'system',
}

const ML_TO_USER_TAB: Record<MLTabId, UserTabId> = {
  predict: 'home-price',
  rent: 'rent-return',
  optimizer: 'area-finder',
  explorer: 'neighbourhoods',
  benchmarks: 'how-it-works',
  system: 'how-it-works',
}

interface AppStateValue {
  mode: AppMode
  setMode: (next: AppMode) => void
  themeOverride: ThemeOverride
  setThemeOverride: (next: ThemeOverride) => void
  resolvedTheme: 'light' | 'dark'
  userTab: UserTabId
  setUserTab: (tab: UserTabId) => void
  mlTab: MLTabId
  setMlTab: (tab: MLTabId) => void

  info: InfoResponse | null
  areas: AreasResponse | null
  mlDiagnostics: MLDiagnosticsResponse | null
  diagnosticsLoading: boolean
  bootError: string | null

  profile: PropertyProfile
  setProfile: (next: PropertyProfile) => void
  prediction: PredictResponse | null
  predictLoading: boolean
  predictError: string | null
  runPredict: (overrideProfile?: PropertyProfile) => Promise<void>

  rentPostcode: string
  setRentPostcode: (pc: string) => void
  rentData: RentResponse | null
  rentScorecard: Record<string, any> | null
  rentLoading: boolean
  rentError: string | null
  runRent: (postcode: string, propertyType?: PropertyTypeCode) => Promise<void>

  optimizeRequest: OptimizeRequest
  setOptimizeRequest: (req: OptimizeRequest) => void
  optimizeResult: OptimizeResponse | null
  optimizeLoading: boolean
  optimizeError: string | null
  runOptimize: (overrideReq?: OptimizeRequest) => Promise<void>

  explorerBorough: string
  setExplorerBorough: (ladName: string) => void
  explorerType: PropertyTypeCode
  setExplorerType: (ptype: PropertyTypeCode) => void
}

const AppStateContext = createContext<AppStateValue | null>(null)

function readInitialMode(): AppMode {
  if (typeof window === 'undefined') return 'user'
  const urlMode = new URLSearchParams(window.location.search).get('mode')
  if (urlMode === 'ml' || urlMode === 'user') return urlMode
  try {
    const stored = localStorage.getItem('fairvalue.mode')
    if (stored === 'ml' || stored === 'user') return stored
  } catch {
    // ignore
  }
  return 'user'
}

function readInitialTheme(): ThemeOverride {
  if (typeof window === 'undefined') return 'auto'
  try {
    const stored = localStorage.getItem('fairvalue.theme')
    if (stored === 'light' || stored === 'dark' || stored === 'auto') return stored
  } catch {
    // ignore
  }
  return 'auto'
}

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<AppMode>(readInitialMode)
  const [themeOverride, setThemeOverrideState] = useState<ThemeOverride>(readInitialTheme)
  const [userTab, setUserTab] = useState<UserTabId>('home-price')
  const [mlTab, setMlTab] = useState<MLTabId>('predict')

  const [info, setInfo] = useState<InfoResponse | null>(null)
  const [areas, setAreas] = useState<AreasResponse | null>(null)
  const [mlDiagnostics, setMlDiagnostics] = useState<MLDiagnosticsResponse | null>(null)
  const [diagnosticsLoading, setDiagnosticsLoading] = useState(false)
  const [bootError, setBootError] = useState<string | null>(null)

  const [profile, setProfile] = useState<PropertyProfile>(DEFAULT_PROFILE)
  const [prediction, setPrediction] = useState<PredictResponse | null>(null)
  const [predictLoading, setPredictLoading] = useState(false)
  const [predictError, setPredictError] = useState<string | null>(null)

  const [rentPostcode, setRentPostcode] = useState<string>('SW11 6AA')
  const [rentData, setRentData] = useState<RentResponse | null>(null)
  const [rentScorecard, setRentScorecard] = useState<Record<string, any> | null>(null)
  const [rentLoading, setRentLoading] = useState(false)
  const [rentError, setRentError] = useState<string | null>(null)

  const [optimizeRequest, setOptimizeRequest] = useState<OptimizeRequest>(DEFAULT_OPTIMIZE_REQUEST)
  const [optimizeResult, setOptimizeResult] = useState<OptimizeResponse | null>(null)
  const [optimizeLoading, setOptimizeLoading] = useState(false)
  const [optimizeError, setOptimizeError] = useState<string | null>(null)

  const [explorerBorough, setExplorerBorough] = useState<string>('')
  const [explorerType, setExplorerType] = useState<PropertyTypeCode>('F')

  const resolvedTheme: 'light' | 'dark' =
    themeOverride === 'auto' ? (mode === 'ml' ? 'dark' : 'light') : themeOverride

  useEffect(() => {
    document.documentElement.dataset.mode = mode
    document.documentElement.classList.toggle('dark', resolvedTheme === 'dark')
    const meta = document.querySelector('meta[name="color-scheme"]')
    if (meta) meta.setAttribute('content', resolvedTheme)
    try {
      localStorage.setItem('fairvalue.mode', mode)
      localStorage.setItem('fairvalue.theme', themeOverride)
    } catch {
      // ignore
    }
  }, [mode, resolvedTheme, themeOverride])

  const setMode = useCallback(
    (next: AppMode) => {
      if (next === mode) return
      if (next === 'ml') {
        setMlTab(USER_TO_ML_TAB[userTab])
      } else {
        setUserTab(ML_TO_USER_TAB[mlTab])
      }
      setModeState(next)
    },
    [mode, userTab, mlTab],
  )

  const setThemeOverride = useCallback((next: ThemeOverride) => {
    setThemeOverrideState(next)
  }, [])

  // Dynamic page title per Modern Web Guidance
  useEffect(() => {
    const userTitles: Record<UserTabId, string> = {
      'home-price': 'Home Price',
      'rent-return': 'Rent & Return',
      'area-finder': 'Area Finder',
      neighbourhoods: 'Neighbourhoods',
      'how-it-works': 'How It Works',
    }
    const mlTitles: Record<MLTabId, string> = {
      predict: 'Fair Price & SHAP',
      rent: 'Rent & Yield (ONS)',
      optimizer: 'Optimizer & MILP',
      explorer: 'Area Index (Contract 3)',
      benchmarks: 'ML Benchmarks & Ablations',
      system: 'System & Contracts',
    }
    const label = mode === 'user' ? userTitles[userTab] : mlTitles[mlTab]
    document.title = `${label} | fairvalue London`
  }, [mode, userTab, mlTab])

  // Initial bootstrap: /info and /areas
  useEffect(() => {
    let active = true
    Promise.all([api.info(), api.areas()])
      .then(([infoRes, areasRes]) => {
        if (!active) return
        setInfo(infoRes)
        setAreas(areasRes)
        if (areasRes.sample_postcodes.length > 0) {
          const firstSample = areasRes.sample_postcodes[0]
          setProfile((prev) => ({
            ...prev,
            postcode: firstSample.postcode,
            property_type: firstSample.suggested_type,
            tenure: firstSample.suggested_type === 'F' ? 'L' : 'F',
          }))
          setRentPostcode(firstSample.postcode)
        }
        if (areasRes.boroughs.length > 0) {
          const preferred =
            areasRes.boroughs.find((b) => b.lad_name === 'Wandsworth') ||
            areasRes.boroughs[0]
          setExplorerBorough(preferred.lad_name)
        }
      })
      .catch((err) => {
        if (!active) return
        setBootError(err instanceof Error ? err.message : 'Unable to connect to fairvalue API.')
      })
    return () => {
      active = false
    }
  }, [])

  // Lazy-load ML diagnostics when entering ML mode (or in background after mount)
  useEffect(() => {
    if (mlDiagnostics || diagnosticsLoading) return
    if (mode !== 'ml') return
    setDiagnosticsLoading(true)
    api
      .mlDiagnostics()
      .then((res) => setMlDiagnostics(res))
      .catch(() => {
        // handled gracefully in Benchmarks view
      })
      .finally(() => setDiagnosticsLoading(false))
  }, [mode, mlDiagnostics, diagnosticsLoading])

  const runPredict = useCallback(
    async (overrideProfile?: PropertyProfile) => {
      const target = overrideProfile ?? profile
      setProfile(target)
      setPredictLoading(true)
      setPredictError(null)
      try {
        const res = await api.predict(target)
        setPrediction(res)
        setRentPostcode(res.postcode)
        if (res.lad_name) setExplorerBorough(res.lad_name)
        setExplorerType(target.property_type)
        // Carry over inline rent & district scorecard for unified Consumer Experience
        api
          .rent({ postcode: res.postcode })
          .then((r) => setRentData(r))
          .catch(() => {})
        api
          .scorecard(res.district, target.property_type)
          .then((s) => setRentScorecard(s))
          .catch(() => {})
      } catch (err) {
        setPredictError(err instanceof Error ? err.message : 'Prediction request failed.')
      } finally {
        setPredictLoading(false)
      }
    },
    [profile],
  )

  const runRent = useCallback(
    async (postcode: string, propertyType: PropertyTypeCode = profile.property_type) => {
      const clean = postcode.trim()
      if (!clean) return
      setRentPostcode(clean)
      setRentLoading(true)
      setRentError(null)
      try {
        const rentRes = await api.rent({ postcode: clean })
        setRentData(rentRes)
        const districtGuess = clean.toUpperCase().split(/\s+/)[0]
        const district =
          districtGuess.length >= 2 && districtGuess.length <= 4
            ? districtGuess
            : clean.toUpperCase().slice(0, -3).trim()
        if (district) {
          api
            .scorecard(district, propertyType)
            .then((sc) => setRentScorecard(sc))
            .catch(() => setRentScorecard(null))
        }
      } catch (err) {
        setRentError(err instanceof Error ? err.message : 'Unable to fetch area rents.')
      } finally {
        setRentLoading(false)
      }
    },
    [profile.property_type],
  )

  const runOptimize = useCallback(
    async (overrideReq?: OptimizeRequest) => {
      const target = overrideReq ?? optimizeRequest
      setOptimizeRequest(target)
      setOptimizeLoading(true)
      setOptimizeError(null)
      try {
        const res = await api.optimize(target)
        setOptimizeResult(res)
      } catch (err) {
        setOptimizeError(err instanceof Error ? err.message : 'Optimization request failed.')
      } finally {
        setOptimizeLoading(false)
      }
    },
    [optimizeRequest],
  )

  const value = useMemo<AppStateValue>(
    () => ({
      mode,
      setMode,
      themeOverride,
      setThemeOverride,
      resolvedTheme,
      userTab,
      setUserTab,
      mlTab,
      setMlTab,
      info,
      areas,
      mlDiagnostics,
      diagnosticsLoading,
      bootError,
      profile,
      setProfile,
      prediction,
      predictLoading,
      predictError,
      runPredict,
      rentPostcode,
      setRentPostcode,
      rentData,
      rentScorecard,
      rentLoading,
      rentError,
      runRent,
      optimizeRequest,
      setOptimizeRequest,
      optimizeResult,
      optimizeLoading,
      optimizeError,
      runOptimize,
      explorerBorough,
      setExplorerBorough,
      explorerType,
      setExplorerType,
    }),
    [
      mode,
      setMode,
      themeOverride,
      setThemeOverride,
      resolvedTheme,
      userTab,
      mlTab,
      info,
      areas,
      mlDiagnostics,
      diagnosticsLoading,
      bootError,
      profile,
      prediction,
      predictLoading,
      predictError,
      runPredict,
      rentPostcode,
      rentData,
      rentScorecard,
      rentLoading,
      rentError,
      runRent,
      optimizeRequest,
      optimizeResult,
      optimizeLoading,
      optimizeError,
      runOptimize,
      explorerBorough,
      explorerType,
    ],
  )

  return <AppStateContext.Provider value={value}>{children}</AppStateContext.Provider>
}

export function useAppState(): AppStateValue {
  const ctx = useContext(AppStateContext)
  if (!ctx) throw new Error('useAppState must be used inside AppStateProvider')
  return ctx
}
