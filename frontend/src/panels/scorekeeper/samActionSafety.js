/**
 * Sam action safety policy for chat/voice/AI action intents.
 *
 * This file intentionally only classifies and normalizes intent. Persistent
 * writes still belong to the existing ScoreKeeper preview/apply routes and
 * explicit panel controls.
 */

export const SAM_ACTION_CLASSIFICATIONS = Object.freeze({
  VIEW_ONLY: 'view_only',
  DRAFT_ONLY: 'draft_only',
  REQUIRES_PREVIEW: 'requires_preview',
  REQUIRES_CONFIRM: 'requires_confirm',
  DISALLOWED: 'disallowed',
})

export const SAM_ACTION_POLICIES = Object.freeze({
  switch_view: {
    classification: SAM_ACTION_CLASSIFICATIONS.VIEW_ONLY,
    label: 'Switch Sam view',
    confirmable: false,
  },
  score_submit: {
    classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_PREVIEW,
    label: 'Score change',
    confirmable: false,
  },
  create_tournament: {
    classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
    label: 'Create tournament',
    confirmable: true,
    requiresTarget: true,
  },
  reset_tournament: {
    classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
    label: 'Reset tournament',
    confirmable: true,
    requiresTarget: true,
  },
  undo_scorekeeper: {
    classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
    label: 'Undo ScoreKeeper change',
    confirmable: true,
    requiresTarget: true,
  },
  restore_scorekeeper: {
    classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
    label: 'Restore ScoreKeeper backup',
    confirmable: true,
    requiresTarget: true,
  },
  report_tournament_result: {
    classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
    label: 'Report tournament result',
    confirmable: false,
    requiresTarget: true,
  },
  resume_tournament: {
    classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
    label: 'Resume tournament',
    confirmable: false,
    requiresTarget: true,
  },
})

const SAM_ACTION_ALIASES = Object.freeze({
  create_bracket: 'create_tournament',
  createTournament: 'create_tournament',
  new_tournament: 'create_tournament',
  reset_bracket: 'reset_tournament',
  clear_tournament: 'reset_tournament',
  submit_score: 'score_submit',
  log_score: 'score_submit',
  add_score: 'score_submit',
  record_score: 'score_submit',
  undo: 'undo_scorekeeper',
  restore: 'restore_scorekeeper',
  restore_backup: 'restore_scorekeeper',
  report_result: 'report_tournament_result',
  switchView: 'switch_view',
  show_view: 'switch_view',
})

const VIEW_TARGETS = Object.freeze({
  tournament: 'tournament',
  tournaments: 'tournament',
  bracket: 'tournament',
  brackets: 'tournament',
  highscores: 'highscores',
  highscore: 'highscores',
  high_scores: 'highscores',
  leaderboard: 'highscores',
  scores: 'highscores',
})

function toSnakeCase(value) {
  return String(value || '')
    .trim()
    .replace(/([a-z0-9])([A-Z])/g, '$1_$2')
    .replace(/[^A-Za-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .toLowerCase()
}

function hasUsableTarget(value) {
  if (value === null || value === undefined) return false
  if (typeof value === 'string') return value.trim().length > 0
  if (typeof value === 'number' || typeof value === 'boolean') return true
  if (Array.isArray(value)) return value.length > 0
  if (typeof value === 'object') return Object.keys(value).length > 0
  return false
}

function disallowed(message, raw = null, type = null) {
  return {
    ok: false,
    type,
    classification: SAM_ACTION_CLASSIFICATIONS.DISALLOWED,
    message,
    raw,
  }
}

function isInstructionalOrHypotheticalRequest(normalized) {
  return (
    /\b(how\s+(?:do|would|can|should)\s+i|how\s+(?:does|would|can|should)\s+(?:sam|scorekeeper|this|that|it)|how\s+to)\b/.test(normalized) ||
    /\b(can\s+you\s+(?:explain|walk\s+me\s+through|show\s+me\s+how|tell\s+me\s+how)|explain\s+how|walk\s+me\s+through|show\s+me\s+how|teach\s+me)\b/.test(normalized) ||
    /\b(what\s+happens\s+if|what\s+would\s+happen\s+if|what\s+if)\b/.test(normalized) ||
    /\bif\s+i\s+(?:want|wanted|were|was)\s+to\b.*\b(how|what|would|should|could)\b/.test(normalized)
  )
}

function isIncompleteVoiceFragment(normalized) {
  const fragment = normalized.replace(/[.?!]+$/g, '').trim()
  return (
    /^(?:so\s+)?if\s+i\s+(?:were|was|want|wanted)\s+to(?:\s+\w+){0,6}$/.test(fragment) ||
    /^(?:so\s+)?can\s+i(?:\s+\w+){0,5}$/.test(fragment) ||
    /^(?:so\s+)?what\s+if(?:\s+\w+){0,5}$/.test(fragment)
  )
}

export function normalizeSamActionType(value) {
  if (!value) return null
  const raw = String(value).trim()
  const snake = toSnakeCase(raw)
  return SAM_ACTION_ALIASES[raw] || SAM_ACTION_ALIASES[snake] || snake || null
}

export function normalizeSamViewTarget(value) {
  const target = toSnakeCase(value)
  return VIEW_TARGETS[target] || null
}

export function normalizeSamAIAction(rawAction) {
  if (!rawAction || typeof rawAction !== 'object' || Array.isArray(rawAction)) {
    return disallowed('Sam ignored a malformed action payload. No changes were made.', rawAction)
  }

  const type = normalizeSamActionType(
    rawAction.action || rawAction.type || rawAction.name || rawAction.intent
  )
  if (!type) {
    return disallowed('Sam ignored an action payload with no explicit action type. No changes were made.', rawAction)
  }

  const policy = SAM_ACTION_POLICIES[type]
  if (!policy) {
    return disallowed(`Sam ignored unsupported action "${type}". No changes were made.`, rawAction, type)
  }

  const payload = rawAction.payload && typeof rawAction.payload === 'object'
    ? rawAction.payload
    : {}
  const target = rawAction.target ?? payload.target ?? payload.view ?? payload.tournament_id ?? payload.backupPath

  if (policy.requiresTarget && !hasUsableTarget(target)) {
    return disallowed(`Sam ignored "${policy.label}" because it had no explicit target. No changes were made.`, rawAction, type)
  }

  const normalizedPayload = { ...payload }
  if (type === 'switch_view') {
    const view = normalizeSamViewTarget(rawAction.target?.view || rawAction.target || payload.view || payload.target)
    if (!view) {
      return disallowed('Sam ignored a view action with no valid ScoreKeeper view target.', rawAction, type)
    }
    normalizedPayload.view = view
  }

  return {
    ok: true,
    type,
    classification: policy.classification,
    label: policy.label,
    confirmable: Boolean(policy.confirmable),
    payload: normalizedPayload,
    target,
    raw: rawAction,
  }
}

export function classifySamFreeformIntent(text) {
  const source = String(text || '').trim()
  if (!source) return null
  const normalized = source.toLowerCase().replace(/\s+/g, ' ')

  if (isInstructionalOrHypotheticalRequest(normalized) || isIncompleteVoiceFragment(normalized)) {
    return null
  }

  const viewMatch = normalized.match(/\b(show|open|switch|view|go to)\b.*\b(tournaments?|brackets?|high ?scores?|leaderboard|scores)\b/)
  if (viewMatch) {
    const view = normalizeSamViewTarget(viewMatch[2])
    if (view) {
      return {
        ok: true,
        type: 'switch_view',
        classification: SAM_ACTION_CLASSIFICATIONS.VIEW_ONLY,
        label: SAM_ACTION_POLICIES.switch_view.label,
        confirmable: false,
        payload: { view },
        rawText: source,
      }
    }
  }

  if (/\b(create|start|new|build|make)\b.*\b(tournament|bracket)\b/.test(normalized)) {
    return {
      ok: true,
      type: 'create_tournament',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      label: SAM_ACTION_POLICIES.create_tournament.label,
      confirmable: true,
      target: 'current_tournament_setup',
      payload: { target: 'current_tournament_setup' },
      rawText: source,
    }
  }

  if (/\b(reset|clear|wipe|delete)\b.*\b(tournament|bracket)\b/.test(normalized)) {
    return {
      ok: true,
      type: 'reset_tournament',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      label: SAM_ACTION_POLICIES.reset_tournament.label,
      confirmable: true,
      target: 'current_tournament',
      payload: { target: 'current_tournament' },
      rawText: source,
    }
  }

  if (/\b(undo|revert)\b.*\b(scorekeeper|score|last change|last score)\b/.test(normalized)) {
    return {
      ok: true,
      type: 'undo_scorekeeper',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      label: SAM_ACTION_POLICIES.undo_scorekeeper.label,
      confirmable: true,
      target: 'latest_scorekeeper_backup',
      payload: { target: 'latest_scorekeeper_backup' },
      rawText: source,
    }
  }

  if (/\b(restore|rollback)\b.*\b(scorekeeper|backup|scores?|state)\b/.test(normalized)) {
    return {
      ok: true,
      type: 'restore_scorekeeper',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM,
      label: SAM_ACTION_POLICIES.restore_scorekeeper.label,
      confirmable: true,
      target: 'selected_scorekeeper_backup',
      payload: { target: 'selected_scorekeeper_backup' },
      rawText: source,
    }
  }

  if (/\b(log|submit|add|record|save)\b.*\b(score|points|pts)\b/.test(normalized)) {
    return {
      ok: true,
      type: 'score_submit',
      classification: SAM_ACTION_CLASSIFICATIONS.REQUIRES_PREVIEW,
      label: SAM_ACTION_POLICIES.score_submit.label,
      confirmable: false,
      target: 'manual_score_form',
      payload: { target: 'manual_score_form' },
      rawText: source,
    }
  }

  return null
}

export function isSamConfirmableAction(intent) {
  return Boolean(intent?.ok && intent?.confirmable && intent?.classification === SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM)
}

export function getSamActionConfirmLabel(intent) {
  switch (intent?.type) {
    case 'create_tournament':
      return 'Confirm Create'
    case 'reset_tournament':
      return 'Confirm Reset'
    case 'undo_scorekeeper':
      return 'Confirm Undo'
    case 'restore_scorekeeper':
      return 'Confirm Restore'
    default:
      return 'Confirm'
  }
}

export function samActionSafetyMessage(intent, { source = 'chat' } = {}) {
  if (!intent?.ok) {
    return intent?.message || 'Sam ignored an unsafe or malformed action payload. No changes were made.'
  }

  if (intent.classification === SAM_ACTION_CLASSIFICATIONS.REQUIRES_PREVIEW) {
    return 'Score-changing chat actions are gated. Use the visible score form to Preview first, then Apply or Log Score.'
  }

  if (intent.classification === SAM_ACTION_CLASSIFICATIONS.REQUIRES_CONFIRM) {
    if (!intent.confirmable) {
      return `${intent.label} needs the existing visible ScoreKeeper workflow. Sam did not run it from ${source}.`
    }
    return `${intent.label} is queued. Confirm before Sam makes any tournament or ScoreKeeper state change.`
  }

  if (intent.classification === SAM_ACTION_CLASSIFICATIONS.VIEW_ONLY) {
    return `${intent.label} completed.`
  }

  return 'Sam treated that action as informational only. No changes were made.'
}
