import { useId } from 'react'
import { formatExactCurrency, formatMoney } from '@/lib/format'

export interface PriceRangeBarProps {
  point: number
  lo80: number
  hi80: number
  lo90?: number
  hi90?: number
  askingPrice?: number | null
  variant: 'user' | 'ml'
}

const SVG_WIDTH = 640
const SVG_HEIGHT = 86
const TRACK_START = 24
const TRACK_END = 616
const TRACK_SPAN = TRACK_END - TRACK_START
const TRACK_Y = 44

export function PriceRangeBar({
  point,
  lo80,
  hi80,
  lo90,
  hi90,
  askingPrice,
  variant,
}: PriceRangeBarProps) {
  const captionId = useId()

  const has90 =
    variant === 'ml' &&
    lo90 != null &&
    hi90 != null &&
    Number.isFinite(lo90) &&
    Number.isFinite(hi90)

  const hasAsking = askingPrice != null && Number.isFinite(askingPrice)

  const domainValues = [point, lo80, hi80]
  if (has90) domainValues.push(lo90!, hi90!)
  if (hasAsking) domainValues.push(askingPrice!)

  const rawMin = Math.min(...domainValues)
  const rawMax = Math.max(...domainValues)
  const rawSpread = Math.max(rawMax - rawMin, Math.max(point * 0.12, 10_000))
  const domainMin = Math.max(0, rawMin - rawSpread * 0.12)
  const domainMax = rawMax + rawSpread * 0.12
  const domainSpan = Math.max(domainMax - domainMin, 1)

  const toX = (value: number) => {
    const ratio = (value - domainMin) / domainSpan
    const clamped = Math.max(0, Math.min(1, ratio))
    return TRACK_START + clamped * TRACK_SPAN
  }

  const xLo80 = toX(lo80)
  const xHi80 = toX(hi80)
  const xPoint = toX(point)
  const xLo90 = has90 ? toX(lo90!) : xLo80
  const xHi90 = has90 ? toX(hi90!) : xHi80
  const xAsking = hasAsking ? toX(askingPrice!) : null

  const askingColor =
    !hasAsking
      ? 'var(--foreground)'
      : askingPrice! > hi80
        ? 'var(--telemetry-negative)'
        : askingPrice! < lo80
          ? 'var(--telemetry-positive)'
          : 'var(--warning-foreground)'

  const ariaSummary =
    variant === 'user'
      ? `Estimated value ${formatExactCurrency(point)}, typical selling range ${formatExactCurrency(lo80)} to ${formatExactCurrency(hi80)}${
          hasAsking ? `, asking price ${formatExactCurrency(askingPrice)}` : ''
        }.`
      : `Point estimate ${formatExactCurrency(point)}, 80% conformal interval ${formatExactCurrency(lo80)} to ${formatExactCurrency(hi80)}${
          has90 ? `, 90% conformal interval ${formatExactCurrency(lo90)} to ${formatExactCurrency(hi90)}` : ''
        }${hasAsking ? `, asking price ${formatExactCurrency(askingPrice)}` : ''}.`

  return (
    <figure className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
      <svg
        viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
        role="img"
        aria-labelledby={captionId}
        className="h-auto w-full overflow-visible"
      >
        <title>{ariaSummary}</title>

        {/* Full-width reference baseline track */}
        <rect
          x={TRACK_START}
          y={TRACK_Y - 3}
          width={TRACK_SPAN}
          height={6}
          rx={3}
          fill="var(--surface-muted)"
          stroke="var(--border)"
          strokeWidth={1}
        />

        {/* ML mode outer 90% conformal band */}
        {has90 ? (
          <g>
            <rect
              x={Math.min(xLo90, xHi90)}
              y={TRACK_Y - 11}
              width={Math.max(4, Math.abs(xHi90 - xLo90))}
              height={22}
              rx={4}
              fill="var(--accent)"
              stroke="var(--border)"
              strokeWidth={1}
            />
            <line
              x1={xLo90}
              y1={TRACK_Y - 14}
              x2={xLo90}
              y2={TRACK_Y + 14}
              stroke="var(--muted-foreground)"
              strokeWidth={1.5}
              strokeDasharray="2 2"
            />
            <line
              x1={xHi90}
              y1={TRACK_Y - 14}
              x2={xHi90}
              y2={TRACK_Y + 14}
              stroke="var(--muted-foreground)"
              strokeWidth={1.5}
              strokeDasharray="2 2"
            />
          </g>
        ) : null}

        {/* 80% / Typical selling range bar */}
        <rect
          x={Math.min(xLo80, xHi80)}
          y={TRACK_Y - 6}
          width={Math.max(4, Math.abs(xHi80 - xLo80))}
          height={12}
          rx={variant === 'user' ? 6 : 3}
          fill="var(--primary)"
          fillOpacity={variant === 'user' ? 0.25 : 0.35}
          stroke="var(--primary)"
          strokeWidth={1.5}
        />

        {/* 80% bound end caps */}
        <line
          x1={xLo80}
          y1={TRACK_Y - 10}
          x2={xLo80}
          y2={TRACK_Y + 10}
          stroke="var(--primary)"
          strokeWidth={2}
          strokeLinecap="round"
        />
        <line
          x1={xHi80}
          y1={TRACK_Y - 10}
          x2={xHi80}
          y2={TRACK_Y + 10}
          stroke="var(--primary)"
          strokeWidth={2}
          strokeLinecap="round"
        />

        {/* Asking price marker / dashed line */}
        {xAsking != null ? (
          <g>
            <line
              x1={xAsking}
              y1={12}
              x2={xAsking}
              y2={72}
              stroke={askingColor}
              strokeWidth={2}
              strokeDasharray={variant === 'ml' ? '4 3' : undefined}
            />
            <polygon
              points={`${xAsking},16 ${xAsking - 5},8 ${xAsking + 5},8`}
              fill={askingColor}
            />
            <text
              x={xAsking}
              y={7}
              textAnchor="middle"
              fill={askingColor}
              fontSize="10"
              fontWeight="600"
            >
              Asking
            </text>
          </g>
        ) : null}

        {/* Point estimate marker */}
        {variant === 'user' ? (
          <g>
            <line
              x1={xPoint}
              y1={TRACK_Y - 14}
              x2={xPoint}
              y2={TRACK_Y + 14}
              stroke="var(--primary)"
              strokeWidth={2.5}
            />
            <circle
              cx={xPoint}
              cy={TRACK_Y}
              r={6.5}
              fill="var(--primary)"
              stroke="var(--card)"
              strokeWidth={2}
            />
            <text
              x={xPoint}
              y={74}
              textAnchor="middle"
              fill="var(--foreground)"
              fontSize="11"
              fontWeight="600"
            >
              Estimated {formatMoney(point, true)}
            </text>
          </g>
        ) : (
          <g>
            <polygon
              points={`${xPoint},${TRACK_Y - 9} ${xPoint + 8},${TRACK_Y} ${xPoint},${TRACK_Y + 9} ${xPoint - 8},${TRACK_Y}`}
              fill="var(--primary)"
              stroke="var(--card)"
              strokeWidth={2}
            />
            <text
              x={xPoint}
              y={74}
              textAnchor="middle"
              fill="var(--foreground)"
              fontSize="11"
              fontWeight="600"
            >
              Point {formatMoney(point, true)}
            </text>
          </g>
        )}
      </svg>

      {variant === 'user' ? (
        <div className="space-y-3 border-t border-border/70 pt-3 text-xs">
          <div className="flex flex-wrap items-center gap-4 text-muted-foreground">
            <span className="inline-flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="inline-block h-2.5 w-4 rounded-full border border-primary bg-primary/25"
              />
              <span>Typical selling range (8 in 10 sales)</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden="true" className="inline-block size-2.5 rounded-full bg-primary" />
              <span>Estimated value</span>
            </span>
            {hasAsking ? (
              <span className="inline-flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className="inline-block h-3 w-0.5"
                  style={{ backgroundColor: askingColor }}
                />
                <span>Asking price</span>
              </span>
            ) : null}
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div className="flex flex-col">
              <span className="text-muted-foreground">Lower typical (8 in 10)</span>
              <span className="tabular-nums font-semibold text-foreground">
                {formatExactCurrency(lo80)}
              </span>
            </div>
            <div className="flex flex-col text-center">
              <span className="text-muted-foreground">Estimated value</span>
              <span className="tabular-nums font-semibold text-primary">
                {formatExactCurrency(point)}
              </span>
            </div>
            <div className="flex flex-col text-right">
              <span className="text-muted-foreground">Upper typical (8 in 10)</span>
              <span className="tabular-nums font-semibold text-foreground">
                {formatExactCurrency(hi80)}
              </span>
            </div>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 border-t border-border/70 pt-3 text-xs">
          <div className="flex flex-wrap items-center gap-4">
            {has90 ? (
              <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                <span
                  aria-hidden="true"
                  className="inline-block h-3 w-4 rounded-xs border border-border bg-accent"
                />
                <span>
                  90% conformal:{' '}
                  <strong className="tabular-nums font-medium text-foreground">
                    {formatExactCurrency(lo90)} to {formatExactCurrency(hi90)}
                  </strong>
                </span>
              </span>
            ) : null}
            <span className="inline-flex items-center gap-1.5 text-muted-foreground">
              <span
                aria-hidden="true"
                className="inline-block h-2.5 w-4 rounded-xs border border-primary bg-primary/35"
              />
              <span>
                80% conformal:{' '}
                <strong className="tabular-nums font-medium text-foreground">
                  {formatExactCurrency(lo80)} to {formatExactCurrency(hi80)}
                </strong>
              </span>
            </span>
            <span className="inline-flex items-center gap-1.5 text-muted-foreground">
              <span
                aria-hidden="true"
                className="inline-block size-2.5 rotate-45 bg-primary"
              />
              <span>
                Point:{' '}
                <strong className="tabular-nums font-medium text-foreground">
                  {formatExactCurrency(point)}
                </strong>
              </span>
            </span>
          </div>

          {hasAsking ? (
            <span className="inline-flex items-center gap-1.5 text-muted-foreground">
              <span
                aria-hidden="true"
                className="inline-block h-3 w-0.5 border-l-2 border-dashed"
                style={{ borderColor: askingColor }}
              />
              <span>
                Asking:{' '}
                <strong className="tabular-nums font-medium text-foreground">
                  {formatExactCurrency(askingPrice)}
                </strong>
              </span>
            </span>
          ) : null}
        </div>
      )}

      <figcaption id={captionId} className="text-xs text-muted-foreground">
        {ariaSummary}
      </figcaption>
    </figure>
  )
}
