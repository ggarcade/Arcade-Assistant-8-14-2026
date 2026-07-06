export const GUEST_SCORE_WARNING = 'This score will be saved as Guest and may not be tied to a real profile.'

function scoreSubmissionSource(candidate) {
  return candidate?.submission || candidate?.entry || candidate || null
}

function cleanIdentityValue(value) {
  if (value === null || value === undefined) return ''
  return String(value).trim()
}

export function isGuestScoreSubmission(candidate) {
  const source = scoreSubmissionSource(candidate)
  if (!source || typeof source !== 'object') return false

  const playerSource = cleanIdentityValue(source.player_source).toLowerCase()
  if (playerSource === 'guest') return true

  const player = cleanIdentityValue(source.player).toLowerCase()
  const userId = cleanIdentityValue(source.player_userId)
  return player === 'guest' && !userId
}

export function scoreGuestConfirmationKey(candidate) {
  const source = scoreSubmissionSource(candidate)
  if (!source || typeof source !== 'object') return null

  return [
    cleanIdentityValue(source.game_id),
    cleanIdentityValue(source.game),
    cleanIdentityValue(source.player),
    cleanIdentityValue(source.score),
    cleanIdentityValue(source.player_source),
  ].join('|')
}
