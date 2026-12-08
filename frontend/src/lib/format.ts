import type { PropertyTypeCode } from '@/types/fairvalue'

export const PROPERTY_TYPES: { code: PropertyTypeCode; label: string; userLabel: string }[] = [
  { code: 'F', label: 'Flat / maisonette', userLabel: 'Flat or apartment' },
  { code: 'T', label: 'Terraced', userLabel: 'Terraced house' },
  { code: 'S', label: 'Semi-detached', userLabel: 'Semi-detached house' },
  { code: 'D', label: 'Detached', userLabel: 'Detached house' },
]

export const TYPE_LABEL_MAP: Record<string, string> = {
  D: 'Detached',
  S: 'Semi-detached',
  T: 'Terraced',
  F: 'Flat / maisonette',
}

export const SERVICE_TYPE_NAME_MAP: Record<PropertyTypeCode, string> = {
  D: 'Detached',
  S: 'Semi-detached',
  T: 'Terraced',
  F: 'Flat/maisonette',
}

export function formatMoney(value: number | null | undefined, compact = true): string {
  if (value == null || !Number.isFinite(value)) return '–'
  if (!compact) return `£${Math.round(value).toLocaleString('en-GB')}`
  const abs = Math.abs(value)
  if (abs >= 1_000_000) return `£${(value / 1_000_000).toFixed(2)}m`
  if (abs >= 10_000) return `£${Math.round(value / 1_000).toLocaleString('en-GB')}k`
  return `£${Math.round(value).toLocaleString('en-GB')}`
}

export function formatExactCurrency(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return '–'
  return `£${Math.round(value).toLocaleString('en-GB')}`
}

export function formatPct(value: number | null | undefined, digits = 1): string {
  if (value == null || !Number.isFinite(value)) return '–'
  return `${(value * 100).toFixed(digits)}%`
}

export function formatSignedPct(value: number | null | undefined, digits = 1): string {
  if (value == null || !Number.isFinite(value)) return '–'
  const num = value * 100
  const prefix = num > 0 ? '+' : ''
  return `${prefix}${num.toFixed(digits)}%`
}

export function plainSteadinessLabel(volatility: number | null | undefined): {
  label: string
  tone: 'good' | 'neutral' | 'caution'
} {
  if (volatility == null || !Number.isFinite(volatility)) {
    return { label: 'Insufficient history', tone: 'neutral' }
  }
  if (volatility <= 0.055) return { label: 'Very steady', tone: 'good' }
  if (volatility <= 0.085) return { label: 'Moderate swings', tone: 'neutral' }
  return { label: 'More variable', tone: 'caution' }
}

export function plainNeighbourhoodLabel(
  imdDecile: number | null | undefined,
  score: number | null | undefined,
): string {
  if (score != null && Number.isFinite(score)) {
    if (score >= 0.7) return 'Highly rated local services & environment'
    if (score >= 0.4) return 'Balanced local amenities'
    return 'Developing area'
  }
  if (imdDecile != null && Number.isFinite(imdDecile)) {
    if (imdDecile >= 7) return 'Highly rated area'
    if (imdDecile >= 4) return 'Mixed neighbourhood profile'
    return 'Lower-scoring amenity index'
  }
  return 'Standard local context'
}

export function plainDriverCopy(feature: string, fallbackLabel: string): string {
  const friendly: Record<string, string> = {
    postcode_level: 'Recent home prices on this exact postcode',
    postcode_type_level: 'Recent sales of this home type in this postcode',
    sector_level: 'Typical sale prices in the immediate neighbourhood',
    sector_type_level: 'Typical prices for this home type nearby',
    district_level: 'Broader postcode district price level',
    street_level: 'Recent sales along this street',
    prev_value: 'What this home last sold for (adjusted for market changes)',
    index_change_since_prev: 'Area price growth since the previous sale',
    years_since_prev: 'Time elapsed since the previous sale',
    has_prev: 'Available sale history for this property',
    log_index: 'Current price level in this London borough',
    month_index: 'Current market timing',
    dist_km: 'Distance from central London',
    sector_momentum: 'Local price direction over the past year',
  }
  if (fallbackLabel.startsWith('Tenure:')) {
    return fallbackLabel.replace(/^Tenure:\s*/i, 'Ownership: ')
  }
  if (fallbackLabel.startsWith('Property type:')) {
    const rawType = fallbackLabel.replace(/^Property type:\s*/i, '').trim()
    if (rawType.toLowerCase() === 'flat/maisonette') return 'Home type: flat or apartment'
    return `Home type: ${rawType}`
  }
  if (fallbackLabel === 'No previous sale on record') {
    return 'No prior registered sale on record'
  }
  return friendly[feature] || fallbackLabel
}

export function plainPredictionWarning(warning: string): string {
  if (warning.includes('postcode sector')) {
    return 'Exact postcode not found; estimate is anchored to the centre of the immediate neighbourhood.'
  }
  return warning
}

export function plainQuoteMessage(message: string): string {
  return message
    .replace(/\bcomparable outcomes\b/i, 'similar local sales')
    .replace(/\bfair value\b/i, 'our estimated value')
    .replace(/\bfair band\b/i, 'typical selling range')
}

export function plainQuoteVerdict(position: string): {
  headline: string
  tone: 'success' | 'warning' | 'caution'
} {
  if (position === 'within the 80% band') {
    return { headline: 'In line with typical nearby sales', tone: 'success' }
  }
  if (position === 'above the 80% band') {
    return { headline: 'On the high side for similar homes', tone: 'warning' }
  }
  if (position === 'above the 90% band') {
    return { headline: 'Significantly above typical sales', tone: 'caution' }
  }
  if (position === 'below the 80% band') {
    return { headline: 'Below the typical local price range', tone: 'success' }
  }
  return { headline: 'Unusually low asking price — inspect carefully', tone: 'warning' }
}
