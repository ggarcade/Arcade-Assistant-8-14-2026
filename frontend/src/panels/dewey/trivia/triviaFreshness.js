const MINUTE_MS = 60 * 1000
const HOUR_MS = 60 * MINUTE_MS
const DAY_MS = 24 * HOUR_MS

function plural(value, unit) {
  return `${value} ${unit}${value === 1 ? '' : 's'} ago`
}

export function formatTriviaRelativeTime(timestamp, now = new Date()) {
  const then = new Date(timestamp)
  if (Number.isNaN(then.getTime())) {
    return null
  }

  const deltaMs = Math.max(0, now.getTime() - then.getTime())
  if (deltaMs < MINUTE_MS) {
    return 'just now'
  }
  if (deltaMs < HOUR_MS) {
    return plural(Math.floor(deltaMs / MINUTE_MS), 'minute')
  }
  if (deltaMs < DAY_MS) {
    return plural(Math.floor(deltaMs / HOUR_MS), 'hour')
  }
  return plural(Math.floor(deltaMs / DAY_MS), 'day')
}

export function buildTriviaFreshnessState(status, now = new Date()) {
  if (!status || typeof status !== 'object') {
    return {
      tone: 'unavailable',
      label: 'Trivia freshness unavailable.'
    }
  }

  if (status.enabled === false) {
    return {
      tone: 'disabled',
      label: 'Trivia refresh is disabled.'
    }
  }

  if (!status.last_run) {
    return {
      tone: 'never',
      label: 'Trivia has not refreshed yet.'
    }
  }

  const relative = formatTriviaRelativeTime(status.last_run, now)
  if (!relative) {
    return {
      tone: 'unavailable',
      label: 'Trivia freshness unavailable.'
    }
  }

  return {
    tone: status.running ? 'running' : 'fresh',
    label: `Trivia refreshed ${relative}.`
  }
}
