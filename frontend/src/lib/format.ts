export function formatDateTime(value: string | Date | null | undefined): string {
  if (!value) {
    return '—'
  }
  const date = typeof value === 'string' ? new Date(value) : value
  if (Number.isNaN(date.getTime())) {
    return '—'
  }
  return date.toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

export function formatDuration(durationMs: number | null | undefined): string {
  if (durationMs === null || durationMs === undefined) {
    return '—'
  }
  if (durationMs < 1000) {
    return `${durationMs} ms`
  }
  return `${(durationMs / 1000).toFixed(1)} s`
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return 'Unknown'
  }
  return value.toLocaleString()
}

export function safeExternalUrl(url: string | null | undefined): string | null {
  if (!url) {
    return null
  }
  try {
    const parsed = new URL(url.trim())
    if (parsed.protocol === 'https:' || parsed.protocol === 'http:') {
      return parsed.toString()
    }
    return null
  } catch {
    return null
  }
}

export function shortRepoName(url: string | null | undefined): string {
  if (!url) {
    return 'Unavailable'
  }
  try {
    const parsed = new URL(url)
    const clean = parsed.pathname.replace(/^\/+|\/+$/g, '')
    return clean || url
  } catch {
    return url
  }
}
