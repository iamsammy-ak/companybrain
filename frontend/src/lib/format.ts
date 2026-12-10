// Formatting helpers: en-GB dates, EUR, compact counts. All pure.

export function cn(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(' ')
}

function parse(value: string | null | undefined): Date | null {
  if (!value) return null
  // A bare date is a calendar day, not midnight UTC shifted into the local zone.
  const d = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T12:00:00`) : new Date(value)
  return Number.isNaN(d.getTime()) ? null : d
}

const DATE = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
const DATE_SHORT = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' })
const DATE_TIME = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
const MONTH = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' })
const TIME = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' })

/** 14 Aug 2026 */
export function formatDate(value: string | null | undefined, fallback = 'No date'): string {
  const d = parse(value)
  return d ? DATE.format(d) : fallback
}

/** 14 Aug */
export function formatDay(value: string | null | undefined): string {
  const d = parse(value)
  return d ? DATE_SHORT.format(d) : ''
}

/** 14 Aug 2026, 09:30 */
export function formatDateTime(value: string | null | undefined, fallback = ''): string {
  const d = parse(value)
  return d ? DATE_TIME.format(d) : fallback
}

export function formatTime(value: string | null | undefined): string {
  const d = parse(value)
  return d ? TIME.format(d) : ''
}

/** "2026-11" → November 2026 */
export function formatMonth(value: string): string {
  const d = parse(`${value}-15`)
  return d ? MONTH.format(d) : value
}

/** "3 days ago", "in 5 weeks", "today". `now` is injectable for tests. */
export function relativeTime(value: string | null | undefined, now: Date = new Date()): string {
  const d = parse(value)
  if (!d) return ''
  const seconds = Math.round((d.getTime() - now.getTime()) / 1000)
  const abs = Math.abs(seconds)
  const rtf = new Intl.RelativeTimeFormat('en-GB', { numeric: 'auto' })
  if (abs < 45) return 'just now'
  if (abs < 3600) return rtf.format(Math.round(seconds / 60), 'minute')
  if (abs < 86400) return rtf.format(Math.round(seconds / 3600), 'hour')
  if (abs < 86400 * 14) return rtf.format(Math.round(seconds / 86400), 'day')
  if (abs < 86400 * 60) return rtf.format(Math.round(seconds / (86400 * 7)), 'week')
  if (abs < 86400 * 365) return rtf.format(Math.round(seconds / (86400 * 30)), 'month')
  return rtf.format(Math.round(seconds / (86400 * 365)), 'year')
}

const NUMBER = new Intl.NumberFormat('en-GB')
const EUR = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 })

export function formatNumber(value: number | null | undefined): string {
  return typeof value === 'number' && Number.isFinite(value) ? NUMBER.format(value) : '–'
}

export function formatEur(value: number | null | undefined): string {
  return typeof value === 'number' && Number.isFinite(value) ? EUR.format(value) : '–'
}

export function formatPercent(value: number | null | undefined, digits = 0): string {
  return typeof value === 'number' && Number.isFinite(value) ? `${(value * 100).toFixed(digits)}%` : '–'
}

export function formatBytes(bytes: number | null | undefined): string {
  if (typeof bytes !== 'number' || !Number.isFinite(bytes)) return '–'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(bytes < 10240 ? 1 : 0)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function formatDuration(ms: number | null | undefined): string {
  if (typeof ms !== 'number' || !Number.isFinite(ms)) return ''
  if (ms < 1000) return `${Math.round(ms)} ms`
  return `${(ms / 1000).toFixed(1)} s`
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${formatNumber(count)} ${count === 1 ? one : many}`
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '?'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
}

/** "in_progress" → "In progress" (only for values the API sends without a label). */
export function humanize(value: string | null | undefined): string {
  if (!value) return ''
  const text = value.replace(/[_.]+/g, ' ').trim()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text
}

/** Turn rows into CSV text (RFC 4180 quoting). */
export function toCsv(headers: string[], rows: (string | number | null | undefined)[][]): string {
  const cell = (v: string | number | null | undefined) => {
    const s = v === null || v === undefined ? '' : String(v)
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  return [headers, ...rows].map((row) => row.map(cell).join(',')).join('\r\n')
}

export function downloadText(filename: string, text: string, mime = 'text/csv;charset=utf-8'): void {
  const url = URL.createObjectURL(new Blob([text], { type: mime }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

/** Labels from the API can carry ISO dates ("Decision · 2026-07-15"): show those dates the way the rest of the app does. */
export function readableDates(text: string): string {
  return text.replace(/\b\d{4}-\d{2}-\d{2}\b/g, (iso) => formatDate(iso))
}
