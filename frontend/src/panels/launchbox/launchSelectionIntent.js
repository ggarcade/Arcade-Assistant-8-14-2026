const normalizePendingLaunchIntentText = (rawText = '') => {
  return (rawText || '')
    .toString()
    .trim()
    .toLowerCase()
    .replace(/[\u2018\u2019]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

const PENDING_LAUNCH_AFFIRMATIONS = new Set([
  'yes',
  'yeah',
  'yep',
  'sure',
  'correct',
  'ok',
  'okay',
  'do it',
  'please do',
  'go ahead',
  'go ahead and launch it',
  'go ahead and launch that',
  'launch it',
  'just launch it',
  'launch that',
  'launch that one',
  'launch this',
  'launch this one',
  'start it',
  'just start it',
  'start that',
  'start that one',
  'play it',
  'just play it',
  'play that',
  'play that one',
  'that one',
  'thats the one',
  'that is the one',
])

export const isPendingLaunchAffirmation = (rawText = '') => {
  const normalized = normalizePendingLaunchIntentText(rawText)
  if (!normalized) return false
  if (PENDING_LAUNCH_AFFIRMATIONS.has(normalized)) return true

  return /^(?:yes|yeah|yep|sure|ok|okay|please)\s+(?:launch|start|play|do)\s+(?:it|that|that one|this|this one)$/.test(normalized)
}

export const resolvePendingLaunchAffirmation = (pending, rawText = '') => {
  if (!isPendingLaunchAffirmation(rawText)) {
    return { action: 'none' }
  }

  const selectedCandidate = pending?.selectedCandidate?.id ? pending.selectedCandidate : null
  if (selectedCandidate) {
    return { action: 'launch', candidate: selectedCandidate }
  }

  const candidates = (Array.isArray(pending?.candidates) ? pending.candidates : [])
    .filter(game => game && game.id)

  if (candidates.length === 1) {
    return { action: 'launch', candidate: candidates[0] }
  }

  if (candidates.length > 1) {
    return { action: 'needs_selection' }
  }

  return { action: 'none' }
}
