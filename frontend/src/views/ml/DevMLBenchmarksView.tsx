import { useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AlertTriangle, CheckCircle2, Info, RefreshCw, Search } from 'lucide-react'
import { Button } from '@/components/arc/button/button'
import { SortableTable, type ColumnDef } from '@/components/shared/SortableTable'
import { Alert, AlertDescription, AlertIcon, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Card, CardDescription, CardHeader, CardPanel, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Tabs, TabsList, TabsPanel, TabsTab } from '@/components/ui/tabs'
import { useAppState } from '@/context/AppStateContext'
import { api } from '@/lib/api'
import { formatPct, TYPE_LABEL_MAP } from '@/lib/format'
import type { FeatureImportanceItem, MLDiagnosticsResponse } from '@/types/fairvalue'

type SegmentDimension =
  | 'property_type'
  | 'price_band'
  | 'distance_band'
  | 'new_build'
  | 'tenure'
  | 'repeat_sale'

const SEGMENT_DIMENSIONS: { key: SegmentDimension; label: string }[] = [
  { key: 'property_type', label: 'Property Type' },
  { key: 'price_band', label: 'Price Band' },
  { key: 'distance_band', label: 'Distance Band' },
  { key: 'new_build', label: 'New Build' },
  { key: 'tenure', label: 'Tenure' },
  { key: 'repeat_sale', label: 'Repeat Sale' },
]

interface MetricRecord {
  n?: number
  mdape?: number
  within_10?: number
  within_20?: number
  mape?: number
  median_log_error?: number
  coverage_80?: number
  width_80?: number
  coverage_90?: number
  width_90?: number
}

interface ModelRow {
  model: string
  shortLabel: string
  metrics: MetricRecord
  calibMetrics?: MetricRecord
}

interface SegmentRow extends MetricRecord {
  label: string
}

interface BoroughRow extends MetricRecord {
  borough: string
}

interface AblationVariantRow {
  key: string
  title: string
  kind: 'data' | 'model' | 'ladder' | string
  label: string
  isReference: boolean
  mdape: number | null
  deltaMdapePp: number
  ciLowPp: number
  ciHighPp: number
  nTrain: number | null
  within10: number | null
  coverage80: number | null
  width80: number | null
  seconds: number | null
}

interface DropRow {
  stage: string
  reason: string
  rows: number
  share: number
}

interface SourceRow {
  name: string
  path: string
  url: string
  sha256: string
  bytes: number
  recorded_at: string
}

interface ConformalGroupRow {
  groupKey: string
  decoded: string
  q80: number | null
  q90: number | null
}

function asPctNumber(val: number | null | undefined): number {
  return typeof val === 'number' && Number.isFinite(val) ? Number((val * 100).toFixed(2)) : 0
}

function formatPp(val: number | null | undefined, digits = 2): string {
  if (val == null || !Number.isFinite(val)) return '–'
  const sign = val > 0 ? '+' : ''
  return `${sign}${val.toFixed(digits)} pp`
}

function formatBytesMb(bytes: number | null | undefined): string {
  if (bytes == null || !Number.isFinite(bytes)) return '–'
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function ChartTooltip({
  active,
  payload,
  label,
  suffix = '%',
}: {
  active?: boolean
  payload?: ReadonlyArray<{ name?: string; value?: number; color?: string }>
  label?: string
  suffix?: string
}) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <div className="mb-1 font-medium">{label}</div>
      {payload.map((item, i) => (
        <div key={i} className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">{item.name}</span>
          <span className="font-mono-tech tabular-nums font-semibold">
            {typeof item.value === 'number' ? `${item.value.toFixed(2)}${suffix}` : '–'}
          </span>
        </div>
      ))}
    </div>
  )
}

function AblationTooltip({
  active,
  payload,
}: {
  active?: boolean
  payload?: ReadonlyArray<{ payload?: AblationVariantRow }>
}) {
  if (!active || !payload?.length || !payload[0]?.payload) return null
  const r = payload[0].payload
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <div className="font-medium">
        <span className="font-mono-tech">[{r.key}]</span> {r.title}
      </div>
      <div className="mt-0.5 text-muted-foreground">{r.label}</div>
      <div className="mt-1 space-y-0.5 font-mono-tech tabular-nums">
        <div>
          Δ MdAPE: <span className="font-semibold">{formatPp(r.deltaMdapePp)}</span>
        </div>
        <div>
          95% CI: [{r.ciLowPp.toFixed(2)}, {r.ciHighPp.toFixed(2)}] pp
        </div>
        <div>MdAPE: {formatPct(r.mdape)}</div>
      </div>
    </div>
  )
}

function StressLineTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean
  payload?: ReadonlyArray<{
    payload?: {
      step: string
      normalCov90: number | null
      shockCov90: number | null
      normalMonth?: string
      shockMonth?: string
    }
  }>
  label?: string
}) {
  if (!active || !payload?.length || !payload[0]?.payload) return null
  const row = payload[0].payload
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <div className="mb-1 font-mono-tech font-semibold">{label}</div>
      {row.normalCov90 != null && (
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Normal ({row.normalMonth})</span>
          <span className="font-mono-tech tabular-nums font-medium">
            {row.normalCov90.toFixed(1)}%
          </span>
        </div>
      )}
      {row.shockCov90 != null && (
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Rate-shock ({row.shockMonth})</span>
          <span className="font-mono-tech tabular-nums font-medium">
            {row.shockCov90.toFixed(1)}%
          </span>
        </div>
      )}
    </div>
  )
}

function decodeConformalGroup(rawKey: string): string {
  const parts = rawKey.split('|')
  if (parts.length === 2) {
    const ptype = TYPE_LABEL_MAP[parts[0]] ?? parts[0]
    const hist = parts[1] === '1' ? 'Sold before' : parts[1] === '0' ? 'First sale' : parts[1]
    return `${ptype}, ${hist}`
  }
  return TYPE_LABEL_MAP[rawKey] ?? rawKey
}

export function DevMLBenchmarksView() {
  const { info, mlDiagnostics, diagnosticsLoading } = useAppState()
  const [localDiag, setLocalDiag] = useState<MLDiagnosticsResponse | null>(null)
  const [retrying, setRetrying] = useState(false)
  const [retryError, setRetryError] = useState<string | null>(null)

  const [subTab, setSubTab] = useState('headline')
  const [segmentDim, setSegmentDim] = useState<SegmentDimension>('property_type')
  const [boroughSearch, setBoroughSearch] = useState('')

  const diag = mlDiagnostics ?? localDiag
  const meta = useMemo(
    () => (diag?.meta && Object.keys(diag.meta).length > 0 ? diag.meta : info?.meta) ?? {},
    [diag, info],
  )

  const handleRetry = async () => {
    setRetrying(true)
    setRetryError(null)
    try {
      const res = await api.mlDiagnostics()
      setLocalDiag(res)
    } catch (err) {
      setRetryError(err instanceof Error ? err.message : 'Unable to fetch /ml/diagnostics.')
    } finally {
      setRetrying(false)
    }
  }

  const evaluation = diag?.evaluation ?? null
  const mainEvalEntry = useMemo(() => {
    if (!evaluation) return null
    const exactKey = 'Fair-value engine (LightGBM, rungs A+B+C, conformal D)'
    if (evaluation[exactKey]) return { name: exactKey, entry: evaluation[exactKey] }
    const found = Object.entries(evaluation).find(([k]) =>
      k.toLowerCase().includes('fair-value engine'),
    )
    return found ? { name: found[0], entry: found[1] } : null
  }, [evaluation])

  const modelRows = useMemo<ModelRow[]>(() => {
    if (evaluation) {
      const rows: ModelRow[] = []
      const orderKeys = [
        'Baseline: area median by type',
        'Baseline: linear (ridge)',
        'Fair-value engine (LightGBM, rungs A+B+C, conformal D)',
      ]
      const seen = new Set<string>()
      for (const key of orderKeys) {
        if (evaluation[key]) {
          seen.add(key)
          rows.push({
            model: key,
            shortLabel: key.includes('area median')
              ? 'Area Median'
              : key.includes('ridge')
                ? 'Ridge Linear'
                : 'LightGBM (A+B+C+D)',
            metrics: evaluation[key].metrics ?? {},
            calibMetrics: evaluation[key].calib_metrics,
          })
        }
      }
      for (const [k, val] of Object.entries(evaluation)) {
        if (seen.has(k) || !val?.metrics) continue
        rows.push({
          model: k,
          shortLabel: k,
          metrics: val.metrics,
          calibMetrics: val.calib_metrics,
        })
      }
      return rows
    }

    const fallbackRows: ModelRow[] = []
    const baselines = meta?.baselines as Record<string, MetricRecord> | undefined
    if (baselines) {
      for (const [k, m] of Object.entries(baselines)) {
        fallbackRows.push({
          model: k,
          shortLabel: k.includes('area median') ? 'Area Median' : 'Ridge Linear',
          metrics: m,
        })
      }
    }
    if (meta?.metrics) {
      fallbackRows.push({
        model: 'Fair-value engine (LightGBM, rungs A+B+C, conformal D)',
        shortLabel: 'LightGBM (A+B+C+D)',
        metrics: meta.metrics as MetricRecord,
      })
    }
    return fallbackRows
  }, [evaluation, meta])

  const v1Snapshot = diag?.baseline_v1_snapshot ?? null

  const v1ComparisonRows = useMemo(() => {
    const mainMetrics = mainEvalEntry?.entry?.metrics ?? (meta?.metrics as MetricRecord | undefined)
    if (!v1Snapshot?.headline || !mainMetrics) return []
    const v1 = v1Snapshot.headline as MetricRecord
    const items: {
      metric: string
      v1: string
      v2: string
      delta: string
      improved: boolean
    }[] = [
      {
        metric: 'Out-of-time MdAPE',
        v1: formatPct(v1.mdape, 2),
        v2: formatPct(mainMetrics.mdape, 2),
        delta: formatPp(((mainMetrics.mdape ?? 0) - (v1.mdape ?? 0)) * 100),
        improved: (mainMetrics.mdape ?? 0) <= (v1.mdape ?? 0),
      },
      {
        metric: 'Within ±10%',
        v1: formatPct(v1.within_10, 2),
        v2: formatPct(mainMetrics.within_10, 2),
        delta: formatPp(((mainMetrics.within_10 ?? 0) - (v1.within_10 ?? 0)) * 100),
        improved: (mainMetrics.within_10 ?? 0) >= (v1.within_10 ?? 0),
      },
      {
        metric: 'Within ±20%',
        v1: formatPct(v1.within_20, 2),
        v2: formatPct(mainMetrics.within_20, 2),
        delta: formatPp(((mainMetrics.within_20 ?? 0) - (v1.within_20 ?? 0)) * 100),
        improved: (mainMetrics.within_20 ?? 0) >= (v1.within_20 ?? 0),
      },
      {
        metric: '80% Band Coverage',
        v1: formatPct(v1.coverage_80, 2),
        v2: formatPct(mainMetrics.coverage_80, 2),
        delta: formatPp(((mainMetrics.coverage_80 ?? 0) - (v1.coverage_80 ?? 0)) * 100),
        improved: Math.abs((mainMetrics.coverage_80 ?? 0) - 0.8) <= 0.03,
      },
      {
        metric: '80% Band Width',
        v1: formatPct(v1.width_80, 1),
        v2: formatPct(mainMetrics.width_80, 1),
        delta: formatPp(((mainMetrics.width_80 ?? 0) - (v1.width_80 ?? 0)) * 100),
        improved: (mainMetrics.width_80 ?? 0) <= (v1.width_80 ?? 0),
      },
      {
        metric: '90% Band Width',
        v1: formatPct(v1.width_90, 1),
        v2: formatPct(mainMetrics.width_90, 1),
        delta: formatPp(((mainMetrics.width_90 ?? 0) - (v1.width_90 ?? 0)) * 100),
        improved: (mainMetrics.width_90 ?? 0) <= (v1.width_90 ?? 0),
      },
    ]
    return items
  }, [v1Snapshot, mainEvalEntry, meta])

  const segmentRows = useMemo<SegmentRow[]>(() => {
    const segs =
      (mainEvalEntry?.entry?.segments as Record<string, any[]> | undefined) ??
      (meta?.segments as Record<string, any[]> | undefined) ??
      {}
    const raw = segs[segmentDim] ?? []
    return raw.map((r) => ({
      ...r,
      label: String(r[segmentDim] ?? r.label ?? '–'),
    }))
  }, [mainEvalEntry, meta, segmentDim])

  const boroughRows = useMemo<BoroughRow[]>(() => {
    const segs =
      (mainEvalEntry?.entry?.segments as Record<string, any[]> | undefined) ??
      (meta?.segments as Record<string, any[]> | undefined) ??
      {}
    const raw = (segs.borough ?? []) as BoroughRow[]
    const q = boroughSearch.trim().toLowerCase()
    if (!q) return raw
    return raw.filter((b) => String(b.borough).toLowerCase().includes(q))
  }, [mainEvalEntry, meta, boroughSearch])

  const ablationData = useMemo(() => {
    const ab = diag?.ablation_summary
    if (!ab || !Array.isArray(ab.ablations)) return null
    const allRows: AblationVariantRow[] = []
    const skippedList: {
      key: string
      title: string
      question: string
      skipped: string
      matching_experiment?: any[]
    }[] = []

    for (const group of ab.ablations as any[]) {
      if (group.skipped) {
        skippedList.push({
          key: String(group.key),
          title: String(group.title),
          question: String(group.question ?? ''),
          skipped: String(group.skipped),
          matching_experiment: Array.isArray(group.matching_experiment)
            ? group.matching_experiment
            : undefined,
        })
      }
      for (const v of group.variants ?? []) {
        const delta = typeof v.delta_mdape === 'number' ? v.delta_mdape * 100 : 0
        const ci = Array.isArray(v.delta_ci) ? v.delta_ci : [0, 0]
        const isRef = Boolean(
          String(v.label).toLowerCase().includes('(reference)') && delta === 0,
        )
        allRows.push({
          key: String(group.key),
          title: String(group.title),
          kind: String(group.kind ?? 'data'),
          label: String(v.label),
          isReference: isRef,
          mdape: typeof v.metrics?.mdape === 'number' ? v.metrics.mdape : null,
          deltaMdapePp: delta,
          ciLowPp: Number(ci[0] ?? 0) * 100,
          ciHighPp: Number(ci[1] ?? 0) * 100,
          nTrain: typeof v.n_train === 'number' ? v.n_train : null,
          within10: typeof v.metrics?.within_10 === 'number' ? v.metrics.within_10 : null,
          coverage80: typeof v.metrics?.coverage_80 === 'number' ? v.metrics.coverage_80 : null,
          width80: typeof v.metrics?.width_80 === 'number' ? v.metrics.width_80 : null,
          seconds: typeof v.seconds === 'number' ? v.seconds : null,
        })
      }
    }

    const chartRows = allRows
      .filter((r) => !r.isReference)
      .map((r) => ({
        ...r,
        shortName: `${r.key}: ${r.label.replace(' (reference)', '')}`,
      }))

    return {
      reference: ab.reference,
      allRows,
      chartRows,
      skippedList,
    }
  }, [diag])

  const stressData = useMemo(() => {
    const st = diag?.stress_test
    if (!st) return null
    const entries = Object.entries(st)
    const normalEntry =
      entries.find(([k]) => k.toLowerCase().includes('normal')) ?? entries[0]
    const shockEntry =
      entries.find(([k]) => k.toLowerCase().includes('rate-shock') || k.toLowerCase().includes('shock')) ??
      entries[1]
    if (!normalEntry && !shockEntry) return null

    const normalCovMap = (normalEntry?.[1]?.coverage_90_by_month ?? {}) as Record<string, number>
    const shockCovMap = (shockEntry?.[1]?.coverage_90_by_month ?? {}) as Record<string, number>
    const normalMonths = Object.entries(normalCovMap)
    const shockMonths = Object.entries(shockCovMap)
    const maxLen = Math.max(normalMonths.length, shockMonths.length)
    const monthlySeries = Array.from({ length: maxLen }, (_, idx) => {
      const nItem = normalMonths[idx]
      const sItem = shockMonths[idx]
      return {
        step: `M${idx + 1}`,
        normalMonth: nItem?.[0],
        normalCov90: nItem ? Number((nItem[1] * 100).toFixed(1)) : null,
        shockMonth: sItem?.[0],
        shockCov90: sItem ? Number((sItem[1] * 100).toFixed(1)) : null,
      }
    })

    return {
      normalName: normalEntry?.[0] ?? 'Normal split',
      normal: normalEntry?.[1] ?? null,
      shockName: shockEntry?.[0] ?? 'Rate-shock split',
      shock: shockEntry?.[1] ?? null,
      monthlySeries,
    }
  }, [diag])

  const top20Features = useMemo<FeatureImportanceItem[]>(
    () => (diag?.feature_importance ?? []).slice(0, 20),
    [diag],
  )

  const conformalGroupRows = useMemo<ConformalGroupRow[]>(() => {
    const conf = diag?.conformal
    if (!conf?.group_q) return []
    const q80Map = (conf.group_q['0.8'] ?? {}) as Record<string, number>
    const q90Map = (conf.group_q['0.9'] ?? {}) as Record<string, number>
    const keys = Array.from(new Set([...Object.keys(q80Map), ...Object.keys(q90Map)])).sort()
    return keys.map((k) => ({
      groupKey: k,
      decoded: decodeConformalGroup(k),
      q80: typeof q80Map[k] === 'number' ? q80Map[k] : null,
      q90: typeof q90Map[k] === 'number' ? q90Map[k] : null,
    }))
  }, [diag])

  const provenanceData = useMemo(() => {
    const prov = diag?.provenance
    if (!prov) return null
    const rowsIn = Number(prov.rows_in ?? 0)
    const rowsOut = Number(prov.rows_out ?? 0)
    const droppedTotal = Number(prov.dropped_total ?? 0)
    const drops: DropRow[] = ((prov.drops ?? []) as any[]).map((d) => ({
      stage: String(d.stage ?? ''),
      reason: String(d.reason ?? ''),
      rows: Number(d.rows ?? 0),
      share: rowsIn > 0 ? Number(d.rows ?? 0) / rowsIn : 0,
    }))
    const sources: SourceRow[] = ((prov.sources ?? []) as any[]).map((s) => ({
      name: String(s.name ?? ''),
      path: String(s.path ?? ''),
      url: String(s.url ?? ''),
      sha256: String(s.sha256 ?? ''),
      bytes: Number(s.bytes ?? 0),
      recorded_at: String(s.recorded_at ?? ''),
    }))
    const notes = ((prov.notes ?? []) as string[]).map(String)
    return {
      rowsIn,
      rowsOut,
      droppedTotal,
      balanced: rowsIn === rowsOut + droppedTotal,
      drops,
      sources,
      notes,
    }
  }, [diag])

  const headlineColumns = useMemo<ColumnDef<ModelRow>[]>(
    () => [
      {
        key: 'model',
        header: 'Model',
        type: 'text',
        sortValue: (r) => r.model,
        render: (r) => (
          <span
            className={`text-xs ${
              r.model.includes('LightGBM') ? 'font-semibold text-foreground' : ''
            }`}
          >
            {r.model}
          </span>
        ),
      },
      {
        key: 'n',
        header: 'n',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.metrics.n,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {r.metrics.n != null ? r.metrics.n.toLocaleString('en-GB') : '–'}
          </span>
        ),
      },
      {
        key: 'mdape',
        header: 'MdAPE',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.metrics.mdape,
        render: (r) => (
          <span className="font-mono-tech text-xs font-semibold tabular-nums">
            {formatPct(r.metrics.mdape, 2)}
          </span>
        ),
      },
      {
        key: 'within_10',
        header: 'Within ±10%',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.metrics.within_10,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.metrics.within_10, 2)}
          </span>
        ),
      },
      {
        key: 'within_20',
        header: 'Within ±20%',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.metrics.within_20,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.metrics.within_20, 2)}
          </span>
        ),
      },
      {
        key: 'coverage_80',
        header: '80% Cov',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.metrics.coverage_80,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.metrics.coverage_80, 2)}
          </span>
        ),
      },
      {
        key: 'width_80',
        header: '80% Width',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.metrics.width_80,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.metrics.width_80, 1)}
          </span>
        ),
      },
      {
        key: 'coverage_90',
        header: '90% Cov',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.metrics.coverage_90,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.metrics.coverage_90, 2)}
          </span>
        ),
      },
      {
        key: 'width_90',
        header: '90% Width',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.metrics.width_90,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.metrics.width_90, 1)}
          </span>
        ),
      },
    ],
    [],
  )

  const segmentColumns = useMemo<ColumnDef<SegmentRow>[]>(
    () => [
      {
        key: 'label',
        header: 'Segment',
        type: 'text',
        sortValue: (r) => r.label,
        render: (r) => <span className="text-xs font-medium">{r.label}</span>,
      },
      {
        key: 'n',
        header: 'n',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.n,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {r.n != null ? r.n.toLocaleString('en-GB') : '–'}
          </span>
        ),
      },
      {
        key: 'mdape',
        header: 'MdAPE',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.mdape,
        render: (r) => (
          <span className="font-mono-tech text-xs font-semibold tabular-nums">
            {formatPct(r.mdape, 2)}
          </span>
        ),
      },
      {
        key: 'within_10',
        header: 'Within ±10%',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.within_10,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.within_10, 1)}
          </span>
        ),
      },
      {
        key: 'within_20',
        header: 'Within ±20%',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.within_20,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.within_20, 1)}
          </span>
        ),
      },
      {
        key: 'coverage_80',
        header: '80% Cov',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.coverage_80,
        render: (r) => (
          <span
            className="font-mono-tech text-xs font-medium tabular-nums"
            style={{
              color:
                r.coverage_80 != null && r.coverage_80 < 0.72
                  ? 'var(--telemetry-negative)'
                  : undefined,
            }}
          >
            {formatPct(r.coverage_80, 1)}
          </span>
        ),
      },
      {
        key: 'width_80',
        header: '80% Width',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.width_80,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.width_80, 1)}
          </span>
        ),
      },
      {
        key: 'coverage_90',
        header: '90% Cov',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.coverage_90,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.coverage_90, 1)}
          </span>
        ),
      },
      {
        key: 'width_90',
        header: '90% Width',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.width_90,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.width_90, 1)}
          </span>
        ),
      },
    ],
    [],
  )

  const boroughColumns = useMemo<ColumnDef<BoroughRow>[]>(
    () => [
      {
        key: 'borough',
        header: 'Borough / LAD',
        type: 'text',
        sortValue: (r) => r.borough,
        render: (r) => <span className="text-xs font-medium">{r.borough}</span>,
      },
      {
        key: 'n',
        header: 'Test Sales',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.n,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {r.n != null ? r.n.toLocaleString('en-GB') : '–'}
          </span>
        ),
      },
      {
        key: 'mdape',
        header: 'MdAPE',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.mdape,
        render: (r) => (
          <span className="font-mono-tech text-xs font-semibold tabular-nums">
            {formatPct(r.mdape, 2)}
          </span>
        ),
      },
      {
        key: 'within_10',
        header: 'Within ±10%',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.within_10,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.within_10, 1)}
          </span>
        ),
      },
      {
        key: 'within_20',
        header: 'Within ±20%',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.within_20,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.within_20, 1)}
          </span>
        ),
      },
      {
        key: 'coverage_80',
        header: '80% Cov',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.coverage_80,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.coverage_80, 1)}
          </span>
        ),
      },
      {
        key: 'width_80',
        header: '80% Width',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.width_80,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.width_80, 1)}
          </span>
        ),
      },
      {
        key: 'coverage_90',
        header: '90% Cov',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.coverage_90,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.coverage_90, 1)}
          </span>
        ),
      },
    ],
    [],
  )

  const ablationColumns = useMemo<ColumnDef<AblationVariantRow>[]>(
    () => [
      {
        key: 'key',
        header: 'ID',
        type: 'text',
        sortValue: (r) => r.key,
        render: (r) => <span className="font-mono-tech text-xs font-semibold">{r.key}</span>,
      },
      {
        key: 'title',
        header: 'Study',
        type: 'text',
        sortValue: (r) => r.title,
        render: (r) => <span className="text-xs font-medium">{r.title}</span>,
      },
      {
        key: 'kind',
        header: 'Kind',
        type: 'text',
        sortValue: (r) => r.kind,
        render: (r) => (
          <Badge
            variant={r.kind === 'model' ? 'warning' : r.kind === 'ladder' ? 'success' : 'info'}
            size="sm"
            className="font-mono-tech"
          >
            {r.kind}
          </Badge>
        ),
      },
      {
        key: 'label',
        header: 'Variant',
        type: 'text',
        sortValue: (r) => r.label,
        render: (r) => <span className="text-xs">{r.label}</span>,
      },
      {
        key: 'mdape',
        header: 'MdAPE',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.mdape,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">{formatPct(r.mdape, 2)}</span>
        ),
      },
      {
        key: 'deltaMdapePp',
        header: 'Δ MdAPE',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.deltaMdapePp,
        render: (r) => (
          <span
            className="font-mono-tech text-xs font-semibold tabular-nums"
            style={{
              color:
                r.deltaMdapePp > 0.05
                  ? 'var(--telemetry-negative)'
                  : r.deltaMdapePp < -0.05
                    ? 'var(--telemetry-positive)'
                    : undefined,
            }}
          >
            {r.isReference ? '0.00 pp' : formatPp(r.deltaMdapePp)}
          </span>
        ),
      },
      {
        key: 'ci',
        header: '95% Paired Bootstrap CI',
        type: 'text',
        align: 'right',
        sortValue: (r) => r.ciLowPp,
        render: (r) => (
          <span className="font-mono-tech text-xs text-muted-foreground tabular-nums">
            {r.isReference
              ? '–'
              : `[${r.ciLowPp.toFixed(2)}, ${r.ciHighPp.toFixed(2)}] pp`}
          </span>
        ),
      },
      {
        key: 'nTrain',
        header: 'n_train',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.nTrain,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {r.nTrain != null ? r.nTrain.toLocaleString('en-GB') : '–'}
          </span>
        ),
      },
      {
        key: 'within10',
        header: 'Within ±10%',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.within10,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">{formatPct(r.within10, 1)}</span>
        ),
      },
      {
        key: 'coverage80',
        header: '80% Cov',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.coverage80,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">
            {formatPct(r.coverage80, 1)}
          </span>
        ),
      },
      {
        key: 'width80',
        header: '80% Width',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.width80,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">{formatPct(r.width80, 1)}</span>
        ),
      },
    ],
    [],
  )

  const featureColumns = useMemo<ColumnDef<FeatureImportanceItem>[]>(
    () => [
      {
        key: 'feature',
        header: 'Feature Code',
        type: 'text',
        sortValue: (r) => r.feature,
        render: (r) => <span className="font-mono-tech text-xs font-medium">{r.feature}</span>,
      },
      {
        key: 'label',
        header: 'Description',
        type: 'text',
        sortValue: (r) => r.label,
        render: (r) => <span className="text-xs text-muted-foreground">{r.label}</span>,
      },
      {
        key: 'gain_share',
        header: 'Gain Share',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.gain_share,
        render: (r) => (
          <span className="font-mono-tech text-xs font-semibold tabular-nums">
            {(r.gain_share * 100).toFixed(2)}%
          </span>
        ),
      },
    ],
    [],
  )

  const dropColumns = useMemo<ColumnDef<DropRow>[]>(
    () => [
      {
        key: 'stage',
        header: 'Stage',
        type: 'text',
        sortValue: (r) => r.stage,
        render: (r) => (
          <Badge variant="outline" size="sm" className="font-mono-tech">
            {r.stage}
          </Badge>
        ),
      },
      {
        key: 'reason',
        header: 'Reason Code',
        type: 'text',
        sortValue: (r) => r.reason,
        render: (r) => <span className="font-mono-tech text-xs">{r.reason}</span>,
      },
      {
        key: 'rows',
        header: 'Rows Dropped',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.rows,
        render: (r) => (
          <span className="font-mono-tech text-xs font-semibold tabular-nums">
            {r.rows.toLocaleString('en-GB')}
          </span>
        ),
      },
      {
        key: 'share',
        header: 'Share of rows_in',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.share,
        render: (r) => (
          <span className="font-mono-tech text-xs text-muted-foreground tabular-nums">
            {formatPct(r.share, 2)}
          </span>
        ),
      },
    ],
    [],
  )

  const sourceColumns = useMemo<ColumnDef<SourceRow>[]>(
    () => [
      {
        key: 'name',
        header: 'Source',
        type: 'text',
        sortValue: (r) => r.name,
        render: (r) => <span className="text-xs font-medium">{r.name}</span>,
      },
      {
        key: 'path',
        header: 'Filename',
        type: 'text',
        sortValue: (r) => r.path,
        render: (r) => <span className="font-mono-tech text-xs">{r.path}</span>,
      },
      {
        key: 'bytes',
        header: 'Size',
        type: 'number',
        align: 'right',
        sortValue: (r) => r.bytes,
        render: (r) => (
          <span className="font-mono-tech text-xs tabular-nums">{formatBytesMb(r.bytes)}</span>
        ),
      },
      {
        key: 'sha256',
        header: 'SHA-256 Digest',
        type: 'text',
        sortValue: (r) => r.sha256,
        render: (r) => (
          <span title={r.sha256} className="font-mono-tech text-[11px] text-muted-foreground">
            {r.sha256.slice(0, 16)}...{r.sha256.slice(-8)}
          </span>
        ),
      },
      {
        key: 'recorded_at',
        header: 'Recorded At',
        type: 'text',
        sortValue: (r) => r.recorded_at,
        render: (r) => (
          <span className="font-mono-tech text-xs text-muted-foreground tabular-nums">
            {r.recorded_at}
          </span>
        ),
      },
    ],
    [],
  )

  if (diagnosticsLoading && !diag) {
    return (
      <Card className="border border-border">
        <CardPanel className="py-12 text-center">
          <p className="text-sm font-medium text-foreground">
            Loading ML diagnostics from <span className="font-mono-tech">/ml/diagnostics</span>...
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Fetching evaluation benchmarks, 9-part ablation study, rate-shock stress test,
            conformal parameters, and provenance ledger.
          </p>
        </CardPanel>
      </Card>
    )
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-foreground">
            ML Evaluation Benchmarks, Ablations &amp; Provenance
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Out-of-time benchmark suite, segment and borough calibration fairness, 9-part data vs
            model ablations, rate-shock stress test, and SHA-256 ingestion ledger.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="font-mono-tech">
            GET /ml/diagnostics
          </Badge>
          {meta?.mode && (
            <Badge variant={meta.mode === 'real' ? 'success' : 'warning'} className="font-mono-tech">
              mode={String(meta.mode)}
            </Badge>
          )}
          <Button
            variant="secondary"
            size="sm"
            loading={retrying}
            onClick={() => void handleRetry()}
          >
            <RefreshCw className="mr-1.5 size-3.5" />
            Refresh
          </Button>
        </div>
      </div>

      {!diag && (
        <Alert variant="warning">
          <AlertIcon>
            <AlertTriangle />
          </AlertIcon>
          <AlertTitle>Diagnostics endpoint unavailable — using /info fallback</AlertTitle>
          <AlertDescription className="flex flex-wrap items-center justify-between gap-3">
            <span>
              {retryError ??
                'Full report JSON blobs were not returned by /ml/diagnostics. Headline metrics and segments below reflect info.meta.'}
            </span>
            <Button variant="secondary" size="sm" loading={retrying} onClick={() => void handleRetry()}>
              Retry /ml/diagnostics
            </Button>
          </AlertDescription>
        </Alert>
      )}

      <Tabs value={subTab} onValueChange={(v) => setSubTab(String(v))}>
        <TabsList
          variant="underline"
          className="w-full justify-start overflow-x-auto border-b border-border no-scrollbar"
        >
          <TabsTab value="headline">Headline &amp; Baselines</TabsTab>
          <TabsTab value="segments">Segments &amp; Boroughs</TabsTab>
          <TabsTab value="ablations">9-Part Ablations &amp; Ladder</TabsTab>
          <TabsTab value="stress">Rate-Shock Stress Test</TabsTab>
          <TabsTab value="features">Features &amp; Conformal</TabsTab>
          <TabsTab value="provenance">Data Provenance</TabsTab>
        </TabsList>

        <TabsPanel value="headline" className="mt-4 space-y-5">
          {modelRows.length === 0 ? (
            <Alert variant="info">
              <AlertIcon>
                <Info />
              </AlertIcon>
              <AlertTitle>No headline evaluation metrics found</AlertTitle>
              <AlertDescription>
                Run the training and evaluation pipeline to generate evaluation metrics.
              </AlertDescription>
            </Alert>
          ) : (
            <>
              <Card className="border border-border">
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">
                    Out-of-Time Benchmark Comparison ({String(meta?.split?.test_start ?? '2025-08-01')} to{' '}
                    {String(meta?.split?.test_end ?? '2026-07-31')})
                  </CardTitle>
                  <CardDescription>
                    Evaluated strictly out-of-time on fixed{' '}
                    <span className="font-mono-tech">in_eval</span> records unseen in training or
                    conformal calibration.
                  </CardDescription>
                </CardHeader>
                <CardPanel className="space-y-5">
                  <SortableTable
                    caption="Baseline vs Fair-value engine out-of-time benchmark table"
                    rows={modelRows}
                    columns={headlineColumns}
                    rowKey={(r) => r.model}
                  />

                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={modelRows.map((r) => ({
                          name: r.shortLabel,
                          mdape: asPctNumber(r.metrics.mdape),
                          within10: asPctNumber(r.metrics.within_10),
                          cov80: asPctNumber(r.metrics.coverage_80),
                        }))}
                        margin={{ top: 10, right: 20, left: 4, bottom: 8 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
                        <XAxis
                          dataKey="name"
                          stroke="var(--border)"
                          tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                        />
                        <YAxis
                          stroke="var(--border)"
                          tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                          tickFormatter={(v: number) => `${v}%`}
                        />
                        <Tooltip content={<ChartTooltip suffix="%" />} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar
                          dataKey="mdape"
                          name="MdAPE (lower better)"
                          fill="var(--telemetry-negative)"
                          radius={[3, 3, 0, 0]}
                        />
                        <Bar
                          dataKey="within10"
                          name="Within ±10% (higher better)"
                          fill="var(--telemetry-positive)"
                          radius={[3, 3, 0, 0]}
                        />
                        <Bar
                          dataKey="cov80"
                          name="80% Coverage"
                          fill="var(--telemetry-accent)"
                          radius={[3, 3, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </CardPanel>
              </Card>

              {v1Snapshot && v1ComparisonRows.length > 0 && (
                <Card className="border border-border">
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <CardTitle className="text-base">
                          Engineering Gains: v1 Baseline vs v2 Final
                        </CardTitle>
                        <CardDescription>
                          v1 (L2 + 34 features + Mondrian) vs v2 (L1 + 42 features + normalized
                          cross-fitted conformal).
                        </CardDescription>
                      </div>
                      <Badge variant="outline" className="font-mono-tech">
                        snapshot={String(v1Snapshot.version ?? 'v1_baseline')}
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardPanel>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      {v1ComparisonRows.map((item) => (
                        <div
                          key={item.metric}
                          className="rounded-lg border border-border bg-muted/35 p-3.5"
                        >
                          <div className="text-xs text-muted-foreground">{item.metric}</div>
                          <div className="mt-1 flex items-baseline justify-between gap-2">
                            <span className="font-mono-tech text-lg font-semibold tabular-nums text-foreground">
                              {item.v2}
                            </span>
                            <span
                              className="font-mono-tech text-xs font-semibold tabular-nums"
                              style={{
                                color: item.improved
                                  ? 'var(--telemetry-positive)'
                                  : 'var(--muted-foreground)',
                              }}
                            >
                              {item.delta}
                            </span>
                          </div>
                          <div className="mt-1 font-mono-tech text-[11px] text-muted-foreground tabular-nums">
                            v1 baseline: {item.v1}
                          </div>
                        </div>
                      ))}
                    </div>
                  </CardPanel>
                </Card>
              )}
            </>
          )}
        </TabsPanel>

        <TabsPanel value="segments" className="mt-4 space-y-5">
          <Card className="border border-border">
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle className="text-base">Segment Accuracy &amp; Coverage Fairness</CardTitle>
                  <CardDescription>
                    Inspect calibration fairness across price bands, distance rings, tenure, and
                    repeat-sale availability.
                  </CardDescription>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {SEGMENT_DIMENSIONS.map((dim) => (
                    <button
                      key={dim.key}
                      type="button"
                      aria-pressed={segmentDim === dim.key}
                      onClick={() => setSegmentDim(dim.key)}
                      className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
                        segmentDim === dim.key
                          ? 'border-primary bg-primary/12 text-foreground'
                          : 'border-input bg-background text-muted-foreground hover:bg-accent/50'
                      }`}
                    >
                      {dim.label}
                    </button>
                  ))}
                </div>
              </div>
            </CardHeader>
            <CardPanel className="space-y-5">
              {segmentRows.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No segment breakdown available for this dimension.
                </p>
              ) : (
                <>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={segmentRows.map((r) => ({
                          label: r.label,
                          cov80: asPctNumber(r.coverage_80),
                          cov90: asPctNumber(r.coverage_90),
                          mdape: asPctNumber(r.mdape),
                        }))}
                        margin={{ top: 10, right: 20, left: 4, bottom: 8 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
                        <XAxis
                          dataKey="label"
                          stroke="var(--border)"
                          tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                        />
                        <YAxis
                          domain={[0, 100]}
                          stroke="var(--border)"
                          tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                          tickFormatter={(v: number) => `${v}%`}
                        />
                        <ReferenceLine
                          y={80}
                          stroke="var(--telemetry-accent)"
                          strokeDasharray="4 4"
                          strokeOpacity={0.7}
                        />
                        <ReferenceLine
                          y={90}
                          stroke="var(--telemetry-positive)"
                          strokeDasharray="4 4"
                          strokeOpacity={0.7}
                        />
                        <Tooltip content={<ChartTooltip suffix="%" />} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar
                          dataKey="cov80"
                          name="80% Coverage"
                          fill="var(--telemetry-accent)"
                          radius={[3, 3, 0, 0]}
                        />
                        <Bar
                          dataKey="cov90"
                          name="90% Coverage"
                          fill="var(--telemetry-positive)"
                          radius={[3, 3, 0, 0]}
                        />
                        <Bar
                          dataKey="mdape"
                          name="MdAPE"
                          fill="var(--telemetry-negative)"
                          radius={[3, 3, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  <SortableTable
                    caption={`Evaluation breakdown by ${segmentDim}`}
                    rows={segmentRows}
                    columns={segmentColumns}
                    rowKey={(r) => r.label}
                  />
                </>
              )}
            </CardPanel>
          </Card>

          <Card className="border border-border">
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle className="text-base">
                    Borough Evaluation Table ({boroughRows.length} matched)
                  </CardTitle>
                  <CardDescription>
                    Per-LAD out-of-time error and conformal coverage across the 50 km London
                    commuter catchment.
                  </CardDescription>
                </div>
                <div className="relative w-full sm:w-72">
                  <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
                  <Input
                    type="search"
                    placeholder="Filter boroughs (e.g. Wandsworth)..."
                    value={boroughSearch}
                    onChange={(e) => setBoroughSearch(e.target.value)}
                    className="pl-8"
                  />
                </div>
              </div>
            </CardHeader>
            <CardPanel>
              <SortableTable
                caption="Out-of-time evaluation metrics by local authority"
                rows={boroughRows}
                columns={boroughColumns}
                rowKey={(r) => r.borough}
                initialSortKey="mdape"
                initialSortDir="asc"
                emptyMessage="No borough segment metrics available in this build."
              />
            </CardPanel>
          </Card>
        </TabsPanel>

        <TabsPanel value="ablations" className="mt-4 space-y-5">
          {!ablationData ? (
            <Alert variant="info">
              <AlertIcon>
                <Info />
              </AlertIcon>
              <AlertTitle>Ablation summary not present in this build</AlertTitle>
              <AlertDescription>
                Run <span className="font-mono-tech">fairvalue ablate</span> to generate{' '}
                <span className="font-mono-tech">reports/ablation_summary.json</span>.
              </AlertDescription>
            </Alert>
          ) : (
            <>
              <Card className="border border-border">
                <CardHeader className="pb-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="text-base">
                        9-Part Data vs Model Ablations &amp; Modelling Ladder
                      </CardTitle>
                      <CardDescription>
                        Each variant changes one data or modeling decision against the fixed
                        reference ({formatPct(ablationData.reference?.metrics?.mdape, 2)} MdAPE on{' '}
                        {Number(ablationData.reference?.n_train ?? 0).toLocaleString('en-GB')}{' '}
                        training rows).
                      </CardDescription>
                    </div>
                    <div className="flex items-center gap-2 text-xs">
                      <span className="flex items-center gap-1.5">
                        <span
                          className="inline-block size-2.5 rounded-xs"
                          style={{ backgroundColor: 'var(--telemetry-accent)' }}
                        />
                        data
                      </span>
                      <span className="flex items-center gap-1.5">
                        <span
                          className="inline-block size-2.5 rounded-xs"
                          style={{ backgroundColor: '#d97706' }}
                        />
                        model
                      </span>
                      <span className="flex items-center gap-1.5">
                        <span
                          className="inline-block size-2.5 rounded-xs"
                          style={{ backgroundColor: 'var(--telemetry-positive)' }}
                        />
                        ladder
                      </span>
                    </div>
                  </div>
                </CardHeader>
                <CardPanel className="space-y-5">
                  <div className="h-[460px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={ablationData.chartRows}
                        layout="vertical"
                        margin={{ top: 8, right: 28, left: 10, bottom: 8 }}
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
                          tickFormatter={(v: number) => `${v > 0 ? '+' : ''}${v.toFixed(1)} pp`}
                        />
                        <YAxis
                          type="category"
                          dataKey="shortName"
                          width={230}
                          stroke="var(--border)"
                          tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                        />
                        <ReferenceLine x={0} stroke="var(--muted-foreground)" strokeOpacity={0.7} />
                        <Tooltip content={<AblationTooltip />} />
                        <Bar dataKey="deltaMdapePp" radius={[0, 3, 3, 0]}>
                          {ablationData.chartRows.map((entry, idx) => (
                            <Cell
                              key={`${entry.key}-${idx}`}
                              fill={
                                entry.kind === 'model'
                                  ? '#d97706'
                                  : entry.kind === 'ladder'
                                    ? 'var(--telemetry-positive)'
                                    : 'var(--telemetry-accent)'
                              }
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  <SortableTable
                    caption="Complete 9-part ablation study and modelling ladder with 95% paired bootstrap CIs"
                    rows={ablationData.allRows}
                    columns={ablationColumns}
                    rowKey={(r, idx) => `${r.key}-${r.label}-${idx}`}
                  />
                </CardPanel>
              </Card>

              {ablationData.skippedList.length > 0 && (
                <Card className="border border-border">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base">
                      EPC-Dependent Ablations &amp; Golden Matching Benchmark
                    </CardTitle>
                  </CardHeader>
                  <CardPanel className="space-y-4">
                    {ablationData.skippedList.map((sk) => (
                      <div
                        key={sk.key}
                        className="space-y-3 rounded-lg border border-border bg-muted/30 p-3.5"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="outline" className="font-mono-tech">
                            Study {sk.key}
                          </Badge>
                          <span className="text-sm font-medium">{sk.title}</span>
                          <span className="text-xs text-muted-foreground">{sk.question}</span>
                        </div>
                        <p className="text-xs text-muted-foreground">{sk.skipped}</p>
                        {sk.matching_experiment && sk.matching_experiment.length > 0 && (
                          <div className="overflow-x-auto rounded-lg border border-border bg-card">
                            <table className="w-full text-xs">
                              <thead>
                                <tr className="border-b border-border text-muted-foreground">
                                  <th className="px-3 py-2 text-left font-medium">Method</th>
                                  <th className="px-3 py-2 text-right font-medium">Golden Pairs</th>
                                  <th className="px-3 py-2 text-right font-medium">Precision</th>
                                  <th className="px-3 py-2 text-right font-medium">Recall</th>
                                  <th className="px-3 py-2 text-right font-medium">Flat Precision</th>
                                  <th className="px-3 py-2 text-right font-medium">Flat Recall</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-border font-mono-tech tabular-nums">
                                {sk.matching_experiment.map((m) => (
                                  <tr key={m.method}>
                                    <td className="px-3 py-2 font-medium">{m.method}</td>
                                    <td className="px-3 py-2 text-right">
                                      {Number(m.golden_pairs).toLocaleString('en-GB')}
                                    </td>
                                    <td className="px-3 py-2 text-right">{formatPct(m.precision, 2)}</td>
                                    <td className="px-3 py-2 text-right">{formatPct(m.recall, 2)}</td>
                                    <td className="px-3 py-2 text-right">
                                      {formatPct(m.flat_precision, 2)}
                                    </td>
                                    <td className="px-3 py-2 text-right">
                                      {formatPct(m.flat_recall, 2)}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        )}
                      </div>
                    ))}
                  </CardPanel>
                </Card>
              )}
            </>
          )}
        </TabsPanel>

        <TabsPanel value="stress" className="mt-4 space-y-5">
          {!stressData ? (
            <Alert variant="info">
              <AlertIcon>
                <Info />
              </AlertIcon>
              <AlertTitle>Stress test report not present in this build</AlertTitle>
              <AlertDescription>
                Run <span className="font-mono-tech">fairvalue stress</span> to generate{' '}
                <span className="font-mono-tech">reports/stress_test.json</span>.
              </AlertDescription>
            </Alert>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {[
                  { title: stressData.normalName, data: stressData.normal, accent: 'var(--telemetry-accent)' },
                  { title: stressData.shockName, data: stressData.shock, accent: 'var(--telemetry-negative)' },
                ].map(({ title, data, accent }) => {
                  const m = (data?.metrics ?? {}) as MetricRecord
                  return (
                    <Card key={title} className="border border-border">
                      <CardHeader className="pb-2">
                        <CardTitle className="text-base">{title}</CardTitle>
                        <CardDescription className="font-mono-tech tabular-nums">
                          n={m.n != null ? m.n.toLocaleString('en-GB') : '–'} test sales
                        </CardDescription>
                      </CardHeader>
                      <CardPanel>
                        <div className="grid grid-cols-3 gap-3">
                          <div className="rounded-lg border border-border bg-muted/35 p-3">
                            <div className="text-xs text-muted-foreground">MdAPE</div>
                            <div
                              className="mt-1 font-mono-tech text-lg font-semibold tabular-nums"
                              style={{ color: accent }}
                            >
                              {formatPct(m.mdape, 2)}
                            </div>
                          </div>
                          <div className="rounded-lg border border-border bg-muted/35 p-3">
                            <div className="text-xs text-muted-foreground">80% Cov / Width</div>
                            <div className="mt-1 font-mono-tech text-sm font-semibold tabular-nums">
                              {formatPct(m.coverage_80, 1)} / {formatPct(m.width_80, 1)}
                            </div>
                          </div>
                          <div className="rounded-lg border border-border bg-muted/35 p-3">
                            <div className="text-xs text-muted-foreground">90% Cov / Width</div>
                            <div className="mt-1 font-mono-tech text-sm font-semibold tabular-nums">
                              {formatPct(m.coverage_90, 1)} / {formatPct(m.width_90, 1)}
                            </div>
                          </div>
                        </div>
                      </CardPanel>
                    </Card>
                  )
                })}
              </div>

              <Card className="border border-border">
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">
                    Monthly 90% Conformal Coverage Stability (M1–M12)
                  </CardTitle>
                  <CardDescription>
                    Comparing monthly test coverage across normal conditions (Aug 2025 – Jul 2026)
                    vs UK mortgage rate-shock period (Oct 2022 – Sep 2023).
                  </CardDescription>
                </CardHeader>
                <CardPanel>
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={stressData.monthlySeries}
                        margin={{ top: 10, right: 20, left: 4, bottom: 8 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
                        <XAxis
                          dataKey="step"
                          stroke="var(--border)"
                          tick={{
                            fill: 'var(--muted-foreground)',
                            fontSize: 11,
                            fontFamily: 'var(--font-mono)',
                          }}
                        />
                        <YAxis
                          domain={[82, 94]}
                          stroke="var(--border)"
                          tick={{ fill: 'var(--muted-foreground)', fontSize: 11 }}
                          tickFormatter={(v: number) => `${v}%`}
                        />
                        <ReferenceLine
                          y={90}
                          stroke="var(--muted-foreground)"
                          strokeDasharray="4 4"
                          strokeOpacity={0.75}
                        />
                        <Tooltip content={<StressLineTooltip />} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Line
                          type="monotone"
                          dataKey="normalCov90"
                          name={stressData.normalName}
                          stroke="var(--telemetry-accent)"
                          strokeWidth={2}
                          dot={{ r: 3 }}
                        />
                        <Line
                          type="monotone"
                          dataKey="shockCov90"
                          name={stressData.shockName}
                          stroke="var(--telemetry-negative)"
                          strokeWidth={2}
                          dot={{ r: 3 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </CardPanel>
              </Card>

              <Card className="border border-border">
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">Property Type Breakdown Under Stress</CardTitle>
                </CardHeader>
                <CardPanel>
                  <div className="overflow-x-auto rounded-lg border border-border">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b border-border bg-muted/40 text-muted-foreground">
                          <th className="px-3 py-2 text-left font-medium">Property Type</th>
                          <th className="px-3 py-2 text-right font-medium">Normal MdAPE</th>
                          <th className="px-3 py-2 text-right font-medium">Shock MdAPE</th>
                          <th className="px-3 py-2 text-right font-medium">Normal 80% Cov</th>
                          <th className="px-3 py-2 text-right font-medium">Shock 80% Cov</th>
                          <th className="px-3 py-2 text-right font-medium">Normal 90% Cov</th>
                          <th className="px-3 py-2 text-right font-medium">Shock 90% Cov</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border font-mono-tech tabular-nums">
                        {((stressData.normal?.by_type ?? []) as any[]).map((nRow) => {
                          const sRow = ((stressData.shock?.by_type ?? []) as any[]).find(
                            (r) => r.property_type === nRow.property_type,
                          )
                          return (
                            <tr key={nRow.property_type}>
                              <td className="px-3 py-2 font-sans font-medium">
                                {nRow.property_type}
                              </td>
                              <td className="px-3 py-2 text-right">{formatPct(nRow.mdape, 2)}</td>
                              <td className="px-3 py-2 text-right">{formatPct(sRow?.mdape, 2)}</td>
                              <td className="px-3 py-2 text-right">
                                {formatPct(nRow.coverage_80, 1)}
                              </td>
                              <td className="px-3 py-2 text-right">
                                {formatPct(sRow?.coverage_80, 1)}
                              </td>
                              <td className="px-3 py-2 text-right">
                                {formatPct(nRow.coverage_90, 1)}
                              </td>
                              <td className="px-3 py-2 text-right">
                                {formatPct(sRow?.coverage_90, 1)}
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                </CardPanel>
              </Card>
            </>
          )}
        </TabsPanel>

        <TabsPanel value="features" className="mt-4 space-y-5">
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
            <Card className="border border-border xl:col-span-7">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">Top 20 LightGBM Gain Share</CardTitle>
                <CardDescription>
                  Relative split gain share across the production model&apos;s feature vector.
                </CardDescription>
              </CardHeader>
              <CardPanel className="space-y-4">
                {top20Features.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    Feature importances are unavailable for this estimator.
                  </p>
                ) : (
                  <>
                    <div className="h-[460px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={top20Features.map((f) => ({
                            feature: f.feature,
                            label: f.label,
                            gainPct: Number((f.gain_share * 100).toFixed(2)),
                          }))}
                          layout="vertical"
                          margin={{ top: 6, right: 24, left: 10, bottom: 6 }}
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
                            tickFormatter={(v: number) => `${v}%`}
                          />
                          <YAxis
                            type="category"
                            dataKey="feature"
                            width={165}
                            stroke="var(--border)"
                            tick={{
                              fill: 'var(--muted-foreground)',
                              fontSize: 11,
                              fontFamily: 'var(--font-mono)',
                            }}
                          />
                          <Tooltip content={<ChartTooltip suffix="%" />} />
                          <Bar
                            dataKey="gainPct"
                            name="Gain share"
                            fill="var(--telemetry-accent)"
                            radius={[0, 3, 3, 0]}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>

                    <SortableTable
                      caption="All model features by gain share"
                      rows={diag?.feature_importance ?? []}
                      columns={featureColumns}
                      rowKey={(r) => r.feature}
                      initialSortKey="gain_share"
                      initialSortDir="desc"
                    />
                  </>
                )}
              </CardPanel>
            </Card>

            <Card className="border border-border xl:col-span-5">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">Conformal Calibrator (Rung D)</CardTitle>
                <CardDescription>
                  Split-conformal quantile calibration parameters and group-level residual
                  multipliers.
                </CardDescription>
              </CardHeader>
              <CardPanel className="space-y-4">
                {!diag?.conformal ? (
                  <p className="text-sm text-muted-foreground">
                    Conformal calibrator configuration unavailable.
                  </p>
                ) : (
                  <>
                    <div className="grid grid-cols-2 gap-3">
                      <div className="rounded-lg border border-border bg-muted/35 p-3">
                        <div className="text-xs text-muted-foreground">Calibration Method</div>
                        <div className="mt-1 font-mono-tech text-sm font-semibold">
                          {String(diag.conformal.method ?? '–')}
                        </div>
                      </div>
                      <div className="rounded-lg border border-border bg-muted/35 p-3">
                        <div className="text-xs text-muted-foreground">Group Stratification</div>
                        <div className="mt-1 font-mono-tech text-xs font-semibold">
                          {(diag.conformal.group_by ?? []).join(' × ') || 'global'}
                        </div>
                      </div>
                      <div className="rounded-lg border border-border bg-muted/35 p-3">
                        <div className="text-xs text-muted-foreground">Global q (80%)</div>
                        <div className="mt-1 font-mono-tech text-sm font-semibold tabular-nums">
                          {typeof diag.conformal.global_q?.['0.8'] === 'number'
                            ? diag.conformal.global_q['0.8'].toFixed(4)
                            : '–'}
                        </div>
                      </div>
                      <div className="rounded-lg border border-border bg-muted/35 p-3">
                        <div className="text-xs text-muted-foreground">Global q (90%)</div>
                        <div className="mt-1 font-mono-tech text-sm font-semibold tabular-nums">
                          {typeof diag.conformal.global_q?.['0.9'] === 'number'
                            ? diag.conformal.global_q['0.9'].toFixed(4)
                            : '–'}
                        </div>
                      </div>
                    </div>

                    {Array.isArray(diag.conformal.scale_features) &&
                      diag.conformal.scale_features.length > 0 && (
                        <div>
                          <div className="mb-1.5 text-xs font-medium text-muted-foreground">
                            Cross-Fitted Residual Scale Features σ(x)
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {(diag.conformal.scale_features as string[]).map((feat) => (
                              <Badge
                                key={feat}
                                variant="secondary"
                                size="sm"
                                className="font-mono-tech"
                              >
                                {feat}
                              </Badge>
                            ))}
                          </div>
                        </div>
                      )}

                    <div className="overflow-x-auto rounded-lg border border-border">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b border-border bg-muted/40 text-muted-foreground">
                            <th className="px-3 py-2 text-left font-medium">Group Key</th>
                            <th className="px-3 py-2 text-left font-medium">Profile</th>
                            <th className="px-3 py-2 text-right font-medium">q80</th>
                            <th className="px-3 py-2 text-right font-medium">q90</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          {conformalGroupRows.map((row) => (
                            <tr key={row.groupKey}>
                              <td className="px-3 py-2 font-mono-tech font-medium">
                                {row.groupKey}
                              </td>
                              <td className="px-3 py-2 text-muted-foreground">{row.decoded}</td>
                              <td className="px-3 py-2 text-right font-mono-tech tabular-nums">
                                {row.q80 != null ? row.q80.toFixed(4) : '–'}
                              </td>
                              <td className="px-3 py-2 text-right font-mono-tech tabular-nums">
                                {row.q90 != null ? row.q90.toFixed(4) : '–'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
              </CardPanel>
            </Card>
          </div>
        </TabsPanel>

        <TabsPanel value="provenance" className="mt-4 space-y-5">
          {!provenanceData ? (
            <Alert variant="info">
              <AlertIcon>
                <Info />
              </AlertIcon>
              <AlertTitle>Provenance report not present in this build</AlertTitle>
              <AlertDescription>
                Run <span className="font-mono-tech">fairvalue run</span> to emit{' '}
                <span className="font-mono-tech">reports/provenance.json</span>.
              </AlertDescription>
            </Alert>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                <Card className="border border-border p-3.5">
                  <div className="text-xs text-muted-foreground">rows_in</div>
                  <div className="mt-1 font-mono-tech text-xl font-semibold tabular-nums">
                    {provenanceData.rowsIn.toLocaleString('en-GB')}
                  </div>
                </Card>
                <Card className="border border-border p-3.5">
                  <div className="text-xs text-muted-foreground">rows_out</div>
                  <div
                    className="mt-1 font-mono-tech text-xl font-semibold tabular-nums"
                    style={{ color: 'var(--telemetry-positive)' }}
                  >
                    {provenanceData.rowsOut.toLocaleString('en-GB')}
                  </div>
                </Card>
                <Card className="border border-border p-3.5">
                  <div className="text-xs text-muted-foreground">dropped_total</div>
                  <div className="mt-1 font-mono-tech text-xl font-semibold tabular-nums">
                    {provenanceData.droppedTotal.toLocaleString('en-GB')}
                  </div>
                </Card>
                <Card className="border border-border p-3.5">
                  <div className="text-xs text-muted-foreground">Row Balance Assertion</div>
                  <div className="mt-1.5 flex items-center gap-2">
                    <Badge
                      variant={provenanceData.balanced ? 'success' : 'destructive'}
                      className="font-mono-tech"
                    >
                      <CheckCircle2 className="mr-1 size-3" />
                      {provenanceData.balanced ? 'rows_in == rows_out + dropped' : 'mismatch'}
                    </Badge>
                  </div>
                </Card>
              </div>

              <Card className="border border-border">
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">Stage &amp; Reason Drop Ledger</CardTitle>
                  <CardDescription>
                    Every filtered row in the pipeline is accounted for with an explicit stage and
                    reason code.
                  </CardDescription>
                </CardHeader>
                <CardPanel className="space-y-4">
                  <SortableTable
                    caption="Row drop breakdown by pipeline stage and reason code"
                    rows={provenanceData.drops}
                    columns={dropColumns}
                    rowKey={(r) => `${r.stage}-${r.reason}`}
                    initialSortKey="rows"
                    initialSortDir="desc"
                  />

                  {provenanceData.notes.length > 0 && (
                    <div className="rounded-lg border border-border bg-muted/30 p-3.5">
                      <div className="mb-1.5 text-xs font-medium text-foreground">Run Notes</div>
                      <ul className="space-y-1 text-xs text-muted-foreground">
                        {provenanceData.notes.map((n, i) => (
                          <li key={i} className="font-mono-tech text-[11px]">
                            {n}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </CardPanel>
              </Card>

              <Card className="border border-border">
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">
                    SHA-256 Official Source Manifest ({provenanceData.sources.length} files)
                  </CardTitle>
                  <CardDescription>
                    Cryptographic checksums and byte counts recorded at ingestion time.
                  </CardDescription>
                </CardHeader>
                <CardPanel>
                  <SortableTable
                    caption="SHA-256 source file manifest"
                    rows={provenanceData.sources}
                    columns={sourceColumns}
                    rowKey={(r) => `${r.name}-${r.path}`}
                  />
                </CardPanel>
              </Card>
            </>
          )}
        </TabsPanel>
      </Tabs>
    </div>
  )
}
