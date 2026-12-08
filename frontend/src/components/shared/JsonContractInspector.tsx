import { Check, ChevronDown, Code2, Copy } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/arc/button/button'
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from '@/components/ui/collapsible'
import { cn } from '@/lib/utils'

export interface JsonContractInspectorProps {
  title: string
  endpoint: string
  requestPayload?: unknown
  responsePayload?: unknown
}

function safeFormatJson(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2) ?? 'null'
  } catch {
    return String(value)
  }
}

export function JsonContractInspector({
  title,
  endpoint,
  requestPayload,
  responsePayload,
}: JsonContractInspectorProps) {
  const [open, setOpen] = useState(false)
  const [copied, setCopied] = useState(false)

  const hasRequest = requestPayload !== undefined
  const hasResponse = responsePayload !== undefined

  async function handleCopy() {
    const bundle: Record<string, unknown> = { endpoint }
    if (hasRequest) bundle.request = requestPayload
    if (hasResponse) bundle.response = responsePayload

    try {
      await navigator.clipboard.writeText(safeFormatJson(bundle))
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  return (
    <Collapsible
      open={open}
      onOpenChange={setOpen}
      className="rounded-lg border border-border bg-card"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div className="flex min-w-0 flex-wrap items-center gap-2.5">
          <Code2 className="size-4 shrink-0 text-primary" aria-hidden="true" />
          <span className="text-sm font-medium text-foreground">{title}</span>
          <code className="rounded border border-border bg-muted/60 px-2 py-0.5 font-mono-tech text-xs text-muted-foreground">
            {endpoint}
          </code>
        </div>

        <CollapsibleTrigger
          render={
            <Button type="button" variant="secondary" size="sm">
              <span>{open ? 'Hide JSON' : 'Inspect JSON'}</span>
              <ChevronDown
                className={cn(
                  'size-3.5 shrink-0 transition-transform duration-200',
                  open && 'rotate-180',
                )}
                aria-hidden="true"
              />
            </Button>
          }
        />
      </div>

      <CollapsiblePanel>
        <div className="space-y-3 border-t border-border px-4 py-3.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs text-muted-foreground">
              Live request and response JSON payload
            </span>
            <Button type="button" variant="secondary" size="sm" onClick={handleCopy}>
              {copied ? (
                <>
                  <Check className="size-3.5 shrink-0" aria-hidden="true" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="size-3.5 shrink-0" aria-hidden="true" />
                  <span>Copy JSON</span>
                </>
              )}
            </Button>
          </div>

          <div
            className={cn(
              'grid gap-3',
              hasRequest && hasResponse ? 'grid-cols-1 lg:grid-cols-2' : 'grid-cols-1',
            )}
          >
            {hasRequest ? (
              <div className="min-w-0 space-y-1.5">
                <p className="text-xs font-medium text-muted-foreground">Request payload</p>
                <pre className="font-mono-tech max-h-80 overflow-auto rounded-md border border-border bg-muted/50 p-3 text-xs leading-relaxed text-foreground">
                  {safeFormatJson(requestPayload)}
                </pre>
              </div>
            ) : null}

            {hasResponse ? (
              <div className="min-w-0 space-y-1.5">
                <p className="text-xs font-medium text-muted-foreground">Response payload</p>
                <pre className="font-mono-tech max-h-80 overflow-auto rounded-md border border-border bg-muted/50 p-3 text-xs leading-relaxed text-foreground">
                  {safeFormatJson(responsePayload)}
                </pre>
              </div>
            ) : null}
          </div>
        </div>
      </CollapsiblePanel>
    </Collapsible>
  )
}
