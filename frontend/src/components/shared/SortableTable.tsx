import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import { useId, useMemo, useState, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

export interface ColumnDef<T> {
  key: string
  header: string
  type?: 'text' | 'number'
  align?: 'left' | 'right'
  sortValue?: (row: T) => string | number | null | undefined
  render: (row: T) => ReactNode
  sortable?: boolean
}

export interface SortableTableProps<T> {
  caption: string
  rows: T[]
  columns: ColumnDef<T>[]
  rowKey: (row: T, index: number) => string
  initialSortKey?: string
  initialSortDir?: 'asc' | 'desc'
  emptyMessage?: string
}

const textCollator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' })

function readFallbackSortValue<T>(row: T, key: string): string | number | null | undefined {
  if (row && typeof row === 'object' && key in row) {
    const val = (row as Record<string, unknown>)[key]
    if (typeof val === 'string' || typeof val === 'number') return val
  }
  return null
}

function isMissingSortValue(value: string | number | null | undefined): boolean {
  if (value == null) return true
  if (typeof value === 'number') return !Number.isFinite(value)
  return value.trim() === ''
}

export function SortableTable<T>({
  caption,
  rows,
  columns,
  rowKey,
  initialSortKey,
  initialSortDir = 'asc',
  emptyMessage = 'No matching records available.',
}: SortableTableProps<T>) {
  const captionId = useId()
  const [sortKey, setSortKey] = useState<string | undefined>(initialSortKey)
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>(initialSortDir)
  const [statusMessage, setStatusMessage] = useState('')

  const activeColumn = useMemo(
    () => columns.find((col) => col.key === sortKey),
    [columns, sortKey],
  )

  const indexedRows = useMemo(
    () => rows.map((row, index) => ({ row, key: rowKey(row, index) })),
    [rows, rowKey],
  )

  const sortedRows = useMemo(() => {
    if (!activeColumn) return indexedRows

    const getVal =
      activeColumn.sortValue ??
      ((row: T) => readFallbackSortValue(row, activeColumn.key))

    const factor = sortDir === 'asc' ? 1 : -1

    return [...indexedRows].sort((a, b) => {
      const va = getVal(a.row)
      const vb = getVal(b.row)
      const missingA = isMissingSortValue(va)
      const missingB = isMissingSortValue(vb)

      if (missingA && missingB) return 0
      if (missingA) return 1
      if (missingB) return -1

      if (activeColumn.type === 'number') {
        const numA = typeof va === 'number' ? va : Number(va)
        const numB = typeof vb === 'number' ? vb : Number(vb)
        if (!Number.isFinite(numA) && !Number.isFinite(numB)) return 0
        if (!Number.isFinite(numA)) return 1
        if (!Number.isFinite(numB)) return -1
        return factor * (numA - numB)
      }

      return factor * textCollator.compare(String(va), String(vb))
    })
  }, [indexedRows, activeColumn, sortDir])

  function handleSort(column: ColumnDef<T>) {
    const nextDir: 'asc' | 'desc' =
      sortKey === column.key ? (sortDir === 'asc' ? 'desc' : 'asc') : 'asc'
    setSortKey(column.key)
    setSortDir(nextDir)
    setStatusMessage(
      `Sorted by ${column.header}, ${nextDir === 'asc' ? 'ascending' : 'descending'}, ${rows.length} rows`,
    )
  }

  return (
    <div className="relative">
      <div
        role="region"
        aria-labelledby={captionId}
        tabIndex={0}
        className="overflow-x-auto rounded-lg border border-border bg-card focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        <table className="w-full border-collapse text-sm">
          <caption
            id={captionId}
            className="caption-top border-b border-border bg-muted/40 px-4 py-2.5 text-left text-sm font-semibold text-foreground"
          >
            {caption}
          </caption>

          <thead>
            <tr className="border-b border-border bg-muted/20">
              {columns.map((column) => {
                const isSortable =
                  column.sortable !== false &&
                  (Boolean(column.sortValue) || column.sortable === true)
                const isSorted = isSortable && sortKey === column.key
                const alignRight = column.align === 'right' || (column.align !== 'left' && column.type === 'number')

                return (
                  <th
                    key={column.key}
                    scope="col"
                    data-type={column.type ?? 'text'}
                    aria-sort={
                      isSorted
                        ? sortDir === 'asc'
                          ? 'ascending'
                          : 'descending'
                        : undefined
                    }
                    className={cn(
                      'whitespace-nowrap align-middle text-xs font-medium text-muted-foreground',
                      !isSortable && 'px-3 py-2.5',
                      !isSortable && (alignRight ? 'text-right' : 'text-left'),
                    )}
                  >
                    {isSortable ? (
                      <button
                        type="button"
                        aria-description="Sortable"
                        onClick={() => handleSort(column)}
                        className={cn(
                          'inline-flex min-h-10 w-full items-center gap-1.5 px-3 py-2 text-xs font-medium transition-colors hover:bg-muted/60 hover:text-foreground',
                          alignRight ? 'justify-end text-right' : 'justify-start text-left',
                          isSorted ? 'text-foreground font-semibold' : 'text-muted-foreground',
                        )}
                      >
                        <span>{column.header}</span>
                        {isSorted ? (
                          sortDir === 'asc' ? (
                            <ArrowUp className="size-3.5 shrink-0 text-primary" aria-hidden="true" />
                          ) : (
                            <ArrowDown className="size-3.5 shrink-0 text-primary" aria-hidden="true" />
                          )
                        ) : (
                          <ArrowUpDown className="size-3.5 shrink-0 opacity-45" aria-hidden="true" />
                        )}
                      </button>
                    ) : (
                      column.header
                    )}
                  </th>
                )
              })}
            </tr>
          </thead>

          <tbody>
            {sortedRows.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="px-4 py-8 text-center text-sm text-muted-foreground"
                >
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              sortedRows.map(({ row, key }) => (
                <tr
                  key={key}
                  className="border-t border-border/70 transition-colors hover:bg-muted/35"
                >
                  {columns.map((column) => {
                    const alignRight =
                      column.align === 'right' ||
                      (column.align !== 'left' && column.type === 'number')
                    return (
                      <td
                        key={column.key}
                        className={cn(
                          'whitespace-nowrap px-3 py-2.5 align-middle text-foreground',
                          alignRight && 'text-right',
                          (alignRight || column.type === 'number') && 'tabular-nums',
                        )}
                      >
                        {column.render(row)}
                      </td>
                    )
                  })}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div role="status" className="visually-hidden">
        {statusMessage}
      </div>
    </div>
  )
}
