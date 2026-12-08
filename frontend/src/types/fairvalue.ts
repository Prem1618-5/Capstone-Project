export type AppMode = 'user' | 'ml'
export type ThemeOverride = 'auto' | 'light' | 'dark'
export type PropertyTypeCode = 'D' | 'S' | 'T' | 'F'
export type TenureCode = 'F' | 'L'

export type UserTabId =
  | 'home-price'
  | 'rent-return'
  | 'area-finder'
  | 'neighbourhoods'
  | 'how-it-works'

export type MLTabId =
  | 'predict'
  | 'rent'
  | 'optimizer'
  | 'explorer'
  | 'benchmarks'
  | 'system'

export interface PropertyProfile {
  postcode: string
  property_type: PropertyTypeCode
  tenure: TenureCode
  new_build: boolean
  previous_price?: number | null
  previous_date?: string | null
  floor_area?: number | null
  asking_price?: number | null
}

export interface DriverItem {
  feature: string
  label: string
  effect_pct: number
}

export interface ComparableSale {
  date: string
  price: number
  street: string | null
  sector: string
  property_type: string
  tenure: string
  new_build: boolean
}

export interface QuoteCheck {
  asking_price: number
  vs_point_pct: number
  position: string
  message: string
}

export interface PredictResponse {
  postcode: string
  sector: string
  district: string
  lad: string
  lad_name: string
  valuation_month: string
  point: number
  lo80: number
  hi80: number
  lo90: number
  hi90: number
  drivers: DriverItem[]
  comparables: ComparableSale[]
  quote_check: QuoteCheck | null
  warnings: string[]
  location_precision: string
}

export interface RentRow {
  category: string
  lq: number | null
  median: number | null
  uq: number | null
}

export interface RentResponse {
  lad: string
  lad_name: string
  by_bedroom: RentRow[]
  by_type: RentRow[]
  period_note: string
  note: string
}

export interface CriterionWeights {
  appreciation: number
  yield: number
  neighbourhood: number
  stability: number
}

export interface OptimizeRequest {
  budget: number
  property_types: PropertyTypeCode[]
  weights: CriterionWeights
  max_distance_km: number
  min_imd_decile: number | null
  conservative: boolean
  n_results: number
  min_sales: number
  portfolio_budget: number | null
  portfolio_size: number
  max_per_lad: number
}

export interface OptimizeOption {
  rank: number
  district: string
  lad: string
  lad_name: string
  property_type: PropertyTypeCode
  property_type_name?: string
  price_mid: number
  lo80: number
  hi80: number
  rent_lq: number | null
  rent_median: number | null
  rent_uq: number | null
  yield_low: number | null
  yield_mid: number | null
  yield_high: number | null
  appreciation: number | null
  volatility: number | null
  growth_1y: number | null
  imd_decile: number | null
  neighbourhood_score: number | null
  n_sales_12m: number
  lat: number | null
  lon: number | null
  dist_km: number | null
  scores: Record<string, number>
  contributions: Record<string, number>
  total_score: number
  robustness: number
  pareto: boolean
  flags: string[]
}

export interface PortfolioResult {
  status: string
  budget: number
  total_price: number
  total_score: number
  options: OptimizeOption[]
}

export interface OptimizeResponse {
  options: OptimizeOption[]
  portfolio: PortfolioResult | null
  n_feasible: number
  n_universe?: number
  weights: Record<string, number>
  check_before_you_decide: string[]
  caveats: string[]
}

export interface BoroughItem {
  lad: string
  lad_name: string
}

export interface DistrictSummary {
  district: string
  lad: string
  lad_name: string
  property_type: PropertyTypeCode
  property_type_name: string
  price_mid: number | null
  lo80: number | null
  hi80: number | null
  lo90: number | null
  hi90: number | null
  rent_lq: number | null
  rent_median: number | null
  rent_uq: number | null
  yield_low: number | null
  yield_mid: number | null
  yield_high: number | null
  appreciation: number | null
  volatility: number | null
  growth_1y: number | null
  imd_decile: number | null
  neighbourhood_score: number | null
  n_sales_12m: number | null
  lat: number | null
  lon: number | null
  dist_km: number | null
  land_value_note: string | null
}

export interface SamplePostcode {
  postcode: string
  district: string
  lad: string
  lad_name: string
  suggested_type: PropertyTypeCode
  label: string
}

export interface AreasResponse {
  boroughs: BoroughItem[]
  districts: DistrictSummary[]
  sample_postcodes: SamplePostcode[]
}

export interface LocationSuggestion {
  kind: 'postcode' | 'district' | 'borough'
  value: string
  label: string
  district: string | null
  lad: string | null
  lad_name: string | null
}

export interface IndexPoint {
  month: string
  index: number
  log_index: number
  n_window: number
}

export interface InfoResponse {
  meta: Record<string, any>
  attribution: string
  disclaimer: string
}

export interface FeatureImportanceItem {
  feature: string
  label: string
  gain_share: number
}

export interface MLDiagnosticsResponse {
  meta: Record<string, any>
  conformal: Record<string, any> | null
  feature_importance: FeatureImportanceItem[]
  evaluation: Record<string, any> | null
  ablation_summary: Record<string, any> | null
  stress_test: Record<string, any> | null
  provenance: Record<string, any> | null
  baseline_v1_snapshot: Record<string, any> | null
  before_after_md: string | null
}
