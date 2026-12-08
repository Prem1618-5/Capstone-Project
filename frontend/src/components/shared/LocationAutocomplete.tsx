import { Loader2, MapPin } from 'lucide-react'
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { api } from '@/lib/api'
import { cn } from '@/lib/utils'
import type { LocationSuggestion, SamplePostcode } from '@/types/fairvalue'

export interface LocationAutocompleteProps {
  id: string
  label: string
  value: string
  onChange: (next: string) => void
  onSelectSuggestion?: (suggestion: LocationSuggestion) => void
  samplePostcodes?: SamplePostcode[]
  onPickSample?: (sample: SamplePostcode) => void
  hint?: string
  error?: string | null
  placeholder?: string
  required?: boolean
  mono?: boolean
}

const KIND_LABELS: Record<LocationSuggestion['kind'], string> = {
  postcode: 'Postcode',
  district: 'District',
  borough: 'Borough',
}

export function LocationAutocomplete({
  id,
  label,
  value,
  onChange,
  onSelectSuggestion,
  samplePostcodes,
  onPickSample,
  hint,
  error,
  placeholder,
  required,
  mono = false,
}: LocationAutocompleteProps) {
  const generatedId = useId()
  const hintId = `${id}-${generatedId}-hint`
  const errorId = `${id}-${generatedId}-error`
  const listboxId = `${id}-${generatedId}-listbox`

  const containerRef = useRef<HTMLDivElement>(null)
  const skipNextSearchRef = useRef(false)
  const [isFocused, setIsFocused] = useState(false)
  const [isOpen, setIsOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [suggestions, setSuggestions] = useState<LocationSuggestion[]>([])
  const [activeIndex, setActiveIndex] = useState(-1)
  const [statusMessage, setStatusMessage] = useState('')

  const query = value.trim()
  const canSearch = isFocused && query.length >= 2

  useEffect(() => {
    if (skipNextSearchRef.current) {
      skipNextSearchRef.current = false
      return
    }

    if (!canSearch) {
      return
    }

    let cancelled = false
    const timer = window.setTimeout(() => {
      setLoading(true)
      api
        .searchLocations(query, 8)
        .then((results) => {
          if (cancelled) return
          setSuggestions(results)
          setIsOpen(results.length > 0)
          setActiveIndex(-1)
          setStatusMessage(
            results.length > 0
              ? `${results.length} location suggestions available.`
              : 'No matching locations found.',
          )
        })
        .catch(() => {
          if (cancelled) return
          setSuggestions([])
          setIsOpen(false)
          setActiveIndex(-1)
        })
        .finally(() => {
          if (!cancelled) setLoading(false)
        })
    }, 180)

    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [query, canSearch])

  const dropdownVisible = isOpen && canSearch && suggestions.length > 0

  useEffect(() => {
    if (!dropdownVisible) return
    function handleOutsidePointerDown(event: PointerEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsOpen(false)
        setActiveIndex(-1)
      }
    }
    document.addEventListener('pointerdown', handleOutsidePointerDown)
    return () => document.removeEventListener('pointerdown', handleOutsidePointerDown)
  }, [dropdownVisible])

  function commitSuggestion(suggestion: LocationSuggestion) {
    skipNextSearchRef.current = true
    setIsOpen(false)
    setActiveIndex(-1)
    onChange(suggestion.value)
    onSelectSuggestion?.(suggestion)
  }

  function handleSampleClick(sample: SamplePostcode) {
    skipNextSearchRef.current = true
    setIsOpen(false)
    setActiveIndex(-1)
    if (onPickSample) {
      onPickSample(sample)
    } else {
      onChange(sample.postcode)
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return

    if (event.key === 'ArrowDown') {
      if (!canSearch || suggestions.length === 0) return
      event.preventDefault()
      if (!dropdownVisible) {
        setIsOpen(true)
        setActiveIndex(0)
      } else {
        setActiveIndex((prev) => (prev + 1) % suggestions.length)
      }
      return
    }

    if (event.key === 'ArrowUp') {
      if (!dropdownVisible) return
      event.preventDefault()
      setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1))
      return
    }

    if (event.key === 'Enter' && dropdownVisible && activeIndex >= 0 && suggestions[activeIndex]) {
      event.preventDefault()
      commitSuggestion(suggestions[activeIndex])
      return
    }

    if (event.key === 'Escape' && dropdownVisible) {
      event.preventDefault()
      setIsOpen(false)
      setActiveIndex(-1)
    }
  }

  const describedBy =
    [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(' ') || undefined

  return (
    <div ref={containerRef} className="flex flex-col gap-1.5">
      <label htmlFor={id} className="inline-flex items-center gap-1 text-sm font-medium text-foreground">
        <span>{label}</span>
        {required ? (
          <span className="text-destructive" aria-hidden="true">
            *
          </span>
        ) : null}
      </label>

      {hint ? (
        <p id={hintId} className="text-xs leading-normal text-muted-foreground">
          {hint}
        </p>
      ) : null}

      <div className="relative">
        <div
          className={cn(
            'relative flex min-h-10 w-full items-center rounded-lg border bg-background transition-colors',
            error
              ? 'border-destructive focus-within:ring-2 focus-within:ring-destructive/20'
              : 'border-input focus-within:border-primary focus-within:ring-2 focus-within:ring-ring/20',
          )}
        >
          <MapPin className="pointer-events-none ml-3 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
          <input
            id={id}
            type="text"
            value={value}
            onChange={(event) => {
              const next = event.target.value
              skipNextSearchRef.current = false
              if (next.trim().length < 2) {
                setSuggestions([])
                setIsOpen(false)
                setActiveIndex(-1)
                setLoading(false)
              }
              onChange(next)
            }}
            onFocus={() => setIsFocused(true)}
            onBlur={(event) => {
              if (!containerRef.current?.contains(event.relatedTarget as Node | null)) {
                setIsFocused(false)
                setIsOpen(false)
                setActiveIndex(-1)
              }
            }}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            required={required}
            autoComplete="postal-code"
            spellCheck={false}
            autoCapitalize="characters"
            autoCorrect="off"
            role="combobox"
            aria-autocomplete="list"
            aria-expanded={dropdownVisible}
            aria-controls={listboxId}
            aria-activedescendant={
              dropdownVisible && activeIndex >= 0 ? `${listboxId}-option-${activeIndex}` : undefined
            }
            aria-invalid={Boolean(error) || undefined}
            aria-describedby={describedBy}
            className={cn(
              'w-full min-w-0 bg-transparent px-2.5 py-2 text-base text-foreground placeholder:font-sans placeholder:text-muted-foreground focus-visible:outline-none sm:text-sm',
              mono ? 'font-mono-tech' : 'tabular-nums',
            )}
          />
          {loading ? (
            <Loader2
              className="mr-3 size-4 shrink-0 animate-spin text-muted-foreground"
              aria-hidden="true"
            />
          ) : null}
        </div>

        {dropdownVisible ? (
          <div
            id={listboxId}
            role="listbox"
            aria-label={`${label} suggestions`}
            className="absolute left-0 right-0 top-full z-40 mt-1.5 max-h-72 overflow-y-auto rounded-lg border border-border bg-popover p-1 text-popover-foreground shadow-lg"
          >
            {suggestions.map((suggestion, index) => {
              const selected = index === activeIndex
              const primaryText =
                suggestion.kind === 'borough' && !mono ? suggestion.label : suggestion.value
              const secondaryText =
                suggestion.kind === 'borough'
                  ? mono
                    ? suggestion.label
                    : null
                  : suggestion.lad_name || suggestion.label.replace(/\s*·\s*/g, ', ')
              return (
                <button
                  key={`${suggestion.kind}-${suggestion.value}-${index}`}
                  id={`${listboxId}-option-${index}`}
                  type="button"
                  role="option"
                  tabIndex={-1}
                  aria-selected={selected}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => commitSuggestion(suggestion)}
                  className={cn(
                    'flex w-full items-center justify-between gap-3 rounded-md px-2.5 py-2 text-left text-sm transition-colors',
                    selected ? 'bg-accent text-accent-foreground' : 'hover:bg-muted',
                  )}
                >
                  <span className="flex min-w-0 flex-col">
                    <span
                      className={cn(
                        'truncate font-medium text-foreground',
                        mono ? 'font-mono-tech' : 'tabular-nums',
                      )}
                    >
                      {primaryText}
                    </span>
                    {secondaryText ? (
                      <span className="truncate text-xs text-muted-foreground">
                        {secondaryText}
                      </span>
                    ) : null}
                  </span>
                  <span className="shrink-0 rounded border border-border bg-muted/70 px-1.5 py-0.5 text-xs text-muted-foreground">
                    {KIND_LABELS[suggestion.kind]}
                  </span>
                </button>
              )
            })}
          </div>
        ) : null}
      </div>

      {error ? (
        <p id={errorId} role="alert" className="text-xs font-medium text-destructive">
          {error}
        </p>
      ) : null}

      {samplePostcodes && samplePostcodes.length > 0 ? (
        <div className="mt-1 flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs text-muted-foreground">Sample areas:</span>
          {samplePostcodes.map((sample) => (
            <button
              key={sample.postcode}
              type="button"
              onClick={() => handleSampleClick(sample)}
              className="inline-flex min-h-7 items-center gap-1.5 rounded-md border border-border bg-secondary/65 px-2 py-1 text-xs text-secondary-foreground transition-colors hover:border-primary/45 hover:bg-accent"
            >
              <span className={cn('font-medium', mono ? 'font-mono-tech' : 'tabular-nums')}>
                {sample.postcode}
              </span>
              <span className="text-muted-foreground">{sample.lad_name}</span>
            </button>
          ))}
        </div>
      ) : null}

      <div role="status" className="visually-hidden">
        {statusMessage}
      </div>
    </div>
  )
}
