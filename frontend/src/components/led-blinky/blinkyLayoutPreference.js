import {
    BLINKY_UTILITY_CONTROLS,
    BLINKY_TRACKBALL_CONTROL,
    BLINKY_EFFECT_TARGETS,
    getBlinkyEffectTargetControlIds,
    getBlinkyDesignControlIds,
    getBlinkyPlayerButtonCount,
    getBlinkyPlayerControlIds,
    isBlinkyPlayerCount,
} from './blinkyControlGeometry.js'

export const BLINKY_DESIGN_PREFERENCES_KEY = 'aa:led-blinky:design-preferences:v1'

const SCOPE_KEYS = ['id', 'kind', 'label']
const ENVELOPE_KEYS = ['activePreferenceId', 'preferences', 'schemaVersion', 'updatedAt']
const SAVED_PREFERENCE_KEYS = ['confirmedAt', 'proposal']
const DESIGN_PROPOSAL_V1_KEYS = ['draft', 'preference_id', 'schema_version', 'scope']
const DESIGN_PROPOSAL_V2_KEYS = [
    'draft',
    'draft_digest',
    'preference_id',
    'schema_version',
    'scope',
]
const LEGACY_DESIGN_DRAFT_KEYS = ['controls', 'draft_id', 'layout_id', 'player_count', 'players']
const DESIGN_DRAFT_KEYS = [
    'controls',
    'draft_id',
    'effect_assignments',
    'layout_id',
    'player_count',
    'players',
]
const DESIGN_CONTROL_KEYS = [
    'color',
    'control_id',
    'kind',
    'legend_label',
    'physical_button',
    'player',
]
const DESIGN_EFFECT_ASSIGNMENT_KEYS = [
    'assignment_id',
    'control_ids',
    'effect_id',
    'target_id',
]
const FORBIDDEN_IDS = new Set(['__proto__', 'constructor', 'prototype'])
const PREFERENCE_ID_PATTERN = /^[a-z0-9]+(?:[_-][a-z0-9]+)*$/
const DRAFT_ID_PATTERN = /^[a-z0-9]+(?:[._:-][a-z0-9]+)*$/i
const HEX_COLOR_PATTERN = /^#[0-9a-f]{6}$/i
const SHA256_PATTERN = /^[0-9a-f]{64}$/
const DESIGN_LAYOUT_ID = 'cabinet_controls_v3'
const COLOR_ONLY_DESIGN_LAYOUT_ID = 'cabinet_controls_v2'
const LEGACY_DESIGN_LAYOUT_ID = 'cabinet_controls_v1'
export const BLINKY_DESIGN_EFFECTS = Object.freeze([
    Object.freeze({ effect_id: 'knight_rider', label: 'Knight Rider', preview_kind: 'scanner' }),
    Object.freeze({ effect_id: 'forward_sweep', label: 'Forward Sweep', preview_kind: 'sweep' }),
    Object.freeze({ effect_id: 'slow_fade', label: 'Slow Fade', preview_kind: 'fade' }),
    Object.freeze({ effect_id: 'dissolve', label: 'Dissolve', preview_kind: 'dissolve' }),
    Object.freeze({ effect_id: 'curtain', label: 'Curtain', preview_kind: 'curtain' }),
    Object.freeze({ effect_id: 'zippy', label: 'Zippy', preview_kind: 'zippy' }),
])
const BLINKY_DESIGN_EFFECT_IDS = new Set(
    BLINKY_DESIGN_EFFECTS.map(effect => effect.effect_id)
)
const BLINKY_EFFECT_TARGET_IDS = new Set(
    BLINKY_EFFECT_TARGETS.map(target => target.id)
)
const DESIGN_EFFECT_CATALOG_KEYS = [
    'allowed_targets',
    'effect_id',
    'label',
    'preview_kind',
]
const UTILITY_CONTROLS_BY_ID = new Map(
    [...BLINKY_UTILITY_CONTROLS, BLINKY_TRACKBALL_CONTROL]
        .map(control => [control.id, control])
)

const getLegacyDesignControlIds = (playerCount) => Array.from(
    { length: playerCount },
    (_, index) => getBlinkyPlayerControlIds(index + 1)
).flat()

const isPlainObject = (value) => (
    value !== null
    && typeof value === 'object'
    && !Array.isArray(value)
    && (Object.getPrototypeOf(value) === Object.prototype || Object.getPrototypeOf(value) === null)
)

const hasExactKeys = (value, expected) => {
    if (!isPlainObject(value)) return false
    const actual = Object.keys(value).sort()
    return actual.length === expected.length && actual.every((key, index) => key === expected[index])
}

const normalizeText = (value, maxLength) => {
    if (typeof value !== 'string') return null
    const normalized = value.trim()
    return normalized && normalized.length <= maxLength ? normalized : null
}

const normalizeIsoTimestamp = (value) => {
    if (typeof value !== 'string' || !value) return null
    const parsed = new Date(value)
    if (Number.isNaN(parsed.getTime())) return null
    return parsed.toISOString() === value ? value : null
}

const normalizeDesignColor = (value) => {
    const candidate = typeof value === 'string' ? value : value?.color
    return typeof candidate === 'string' && HEX_COLOR_PATTERN.test(candidate.trim())
        ? candidate.trim()
        : null
}

const normalizeDesignScopeId = (value) => {
    const normalized = normalizeText(value, 200)
    return (
        normalized
        && !FORBIDDEN_IDS.has(normalized)
        && !/[\u0000-\u001f\u007f]/.test(normalized)
    ) ? normalized : null
}

export const normalizeBlinkyDesignEffectCatalog = (value) => {
    if (
        !hasExactKeys(value, ['effects', 'schema_version'])
        || value.schema_version !== 1
        || !Array.isArray(value.effects)
    ) return null
    const seenEffectIds = new Set()
    const effects = []
    for (const effect of value.effects) {
        if (!hasExactKeys(effect, DESIGN_EFFECT_CATALOG_KEYS)) return null
        const effectId = normalizeText(effect.effect_id, 64)?.toLowerCase()
        const label = normalizeText(effect.label, 80)
        const previewKind = normalizeText(effect.preview_kind, 64)?.toLowerCase()
        if (
            !effectId
            || !BLINKY_DESIGN_EFFECT_IDS.has(effectId)
            || seenEffectIds.has(effectId)
            || !label
            || !previewKind
            || !Array.isArray(effect.allowed_targets)
            || effect.allowed_targets.length === 0
        ) return null
        const allowedTargets = effect.allowed_targets.map(target => (
            normalizeText(target, 64)?.toLowerCase()
        ))
        if (
            allowedTargets.some(target => !target || !BLINKY_EFFECT_TARGET_IDS.has(target))
            || new Set(allowedTargets).size !== allowedTargets.length
        ) return null
        seenEffectIds.add(effectId)
        effects.push({
            effect_id: effectId,
            label,
            preview_kind: previewKind,
            allowed_targets: allowedTargets,
        })
    }
    return effects
}

export const normalizeDesignEffectAssignments = (
    value,
    playerCount,
    { includeTrackball = false } = {}
) => {
    if (!Array.isArray(value) || !isBlinkyPlayerCount(playerCount)) return null

    const canonicalOrder = getBlinkyDesignControlIds(playerCount, { includeTrackball })
    const canonicalIndex = new Map(canonicalOrder.map((controlId, index) => [controlId, index]))
    const seenAssignmentIds = new Set()
    const seenControlIds = new Set()
    const normalized = []

    for (const assignment of value) {
        if (!hasExactKeys(assignment, DESIGN_EFFECT_ASSIGNMENT_KEYS)) return null
        const assignmentId = normalizeText(assignment.assignment_id, 128)
        const effectId = normalizeText(assignment.effect_id, 64)?.toLowerCase()
        const targetId = normalizeText(assignment.target_id, 64)?.toLowerCase()
        const targetControlIds = new Set(
            getBlinkyEffectTargetControlIds(targetId, playerCount, { includeTrackball })
        )
        if (
            !assignmentId
            || !DRAFT_ID_PATTERN.test(assignmentId)
            || FORBIDDEN_IDS.has(assignmentId)
            || seenAssignmentIds.has(assignmentId)
            || !effectId
            || !BLINKY_DESIGN_EFFECT_IDS.has(effectId)
            || !targetId
            || targetControlIds.size === 0
            || !Array.isArray(assignment.control_ids)
            || assignment.control_ids.length === 0
        ) return null

        const controlIds = assignment.control_ids.map(controlId => (
            normalizeText(controlId, 32)?.toLowerCase()
        ))
        if (controlIds.some(controlId => !controlId)) return null
        if (
            new Set(controlIds).size !== controlIds.length
            || controlIds.some(controlId => (
                !targetControlIds.has(controlId)
                || seenControlIds.has(controlId)
            ))
        ) return null
        const expectedOrder = [...controlIds].sort(
            (left, right) => canonicalIndex.get(left) - canonicalIndex.get(right)
        )
        if (!controlIds.every((controlId, index) => controlId === expectedOrder[index])) {
            return null
        }

        seenAssignmentIds.add(assignmentId)
        controlIds.forEach(controlId => seenControlIds.add(controlId))
        normalized.push({
            assignment_id: assignmentId,
            effect_id: effectId,
            target_id: targetId,
            control_ids: controlIds,
        })
    }
    return normalized
}

const nextEffectAssignmentId = (targetId) => (
    `effect_${targetId}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
)

/**
 * Apply one curated effect to a canonical group.
 * New assignments win: overlapping controls are removed from older assignments.
 * Passing "static" clears effects only for that target.
 */
export const applyBlinkyDesignEffect = (
    assignments,
    {
        effectId,
        targetId,
        playerCount,
        assignmentId,
        includeTrackball = false,
    } = {}
) => {
    const current = normalizeDesignEffectAssignments(assignments, playerCount, { includeTrackball })
    if (!current) throw new TypeError('Current Blinky effect assignments are invalid.')
    const targetControlIds = getBlinkyEffectTargetControlIds(
        targetId,
        playerCount,
        { includeTrackball }
    )
    if (targetControlIds.length === 0) {
        throw new TypeError('Choose an effect target available in this player layout.')
    }
    const targetSet = new Set(targetControlIds)
    const remaining = current
        .map(assignment => ({
            ...assignment,
            control_ids: assignment.control_ids.filter(controlId => !targetSet.has(controlId)),
        }))
        .filter(assignment => assignment.control_ids.length > 0)

    if (effectId === 'static' || effectId === null) {
        return normalizeDesignEffectAssignments(remaining, playerCount, { includeTrackball })
    }
    if (!BLINKY_DESIGN_EFFECT_IDS.has(effectId)) {
        throw new TypeError('Choose a supported Blinky design effect.')
    }
    const next = [
        ...remaining,
        {
            assignment_id: assignmentId || nextEffectAssignmentId(targetId),
            effect_id: effectId,
            target_id: targetId,
            control_ids: targetControlIds,
        },
    ]
    const normalized = normalizeDesignEffectAssignments(next, playerCount, { includeTrackball })
    if (!normalized) throw new TypeError('The Blinky effect assignment could not be applied.')
    return normalized
}

/**
 * Reproject trusted editor assignments when the visible cabinet layout changes.
 * Semantic targets that still exist keep their effect; unavailable player-only
 * targets are dropped. Strict draft/proposal validation remains unchanged.
 */
export const reconcileDesignEffectAssignments = (
    assignments,
    playerCount,
    { includeTrackball = false } = {}
) => {
    if (!Array.isArray(assignments) || !isBlinkyPlayerCount(playerCount)) return []

    return assignments.reduce((current, assignment) => {
        try {
            return applyBlinkyDesignEffect(current, {
                effectId: assignment?.effect_id,
                targetId: assignment?.target_id,
                playerCount,
                assignmentId: assignment?.assignment_id,
                includeTrackball,
            })
        } catch {
            return current
        }
    }, [])
}

export const normalizeDesignDraft = (value) => {
    if (!isPlainObject(value)) return null
    const isCurrentDraft = value.layout_id === DESIGN_LAYOUT_ID
    const isColorOnlyDraft = value.layout_id === COLOR_ONLY_DESIGN_LAYOUT_ID
    const isLegacyDraft = value.layout_id === LEGACY_DESIGN_LAYOUT_ID
    if (
        !(isCurrentDraft
            ? hasExactKeys(value, DESIGN_DRAFT_KEYS)
            : hasExactKeys(value, LEGACY_DESIGN_DRAFT_KEYS))
    ) return null
    const draftId = normalizeText(value.draft_id, 128)
    if (!draftId || !DRAFT_ID_PATTERN.test(draftId) || FORBIDDEN_IDS.has(draftId)) return null
    if (
        (!isCurrentDraft && !isColorOnlyDraft && !isLegacyDraft)
        || !isBlinkyPlayerCount(value.player_count)
    ) return null

    const expectedPlayers = Array.from({ length: value.player_count }, (_, index) => index + 1)
    if (
        !Array.isArray(value.players)
        || value.players.length !== expectedPlayers.length
        || !value.players.every((player, index) => player === expectedPlayers[index])
    ) return null

    if (!Array.isArray(value.controls)) return null
    const includeTrackball = !isLegacyDraft && value.controls.some(control => (
        String(control?.control_id || '').trim().toLowerCase() === BLINKY_TRACKBALL_CONTROL.id
    ))
    const expectedControlIds = isLegacyDraft
        ? getLegacyDesignControlIds(value.player_count)
        : getBlinkyDesignControlIds(value.player_count, { includeTrackball })
    if (value.controls.length !== expectedControlIds.length) return null

    const controlsById = new Map()
    for (const control of value.controls) {
        if (!hasExactKeys(control, DESIGN_CONTROL_KEYS)) return null
        const controlId = normalizeText(control.control_id, 32)?.toLowerCase()
        const legendLabel = normalizeText(control.legend_label, 80)
        const color = normalizeDesignColor(control.color)
        if (!controlId || !legendLabel || !color || controlsById.has(controlId)) return null

        const utilityControl = UTILITY_CONTROLS_BY_ID.get(controlId)
        if (utilityControl) {
            if (
                isLegacyDraft
                || control.kind !== 'utility'
                || control.player !== null
                || control.physical_button !== null
            ) return null
            controlsById.set(controlId, {
                control_id: controlId,
                player: null,
                kind: 'utility',
                physical_button: null,
                legend_label: legendLabel,
                color,
            })
            continue
        }

        const match = /^p([1-4])\.(button([1-8])|start|coin)$/.exec(controlId)
        if (!match || control.kind !== 'button') return null
        const player = Number(match[1])
        const physicalButton = match[3] ? Number(match[3]) : null
        if (
            control.player !== player
            || player > value.player_count
            || (physicalButton !== null && physicalButton > getBlinkyPlayerButtonCount(player))
            || control.physical_button !== physicalButton
        ) return null

        controlsById.set(controlId, {
            control_id: controlId,
            player,
            kind: 'button',
            physical_button: physicalButton,
            legend_label: legendLabel,
            color,
        })
    }

    if (!expectedControlIds.every(controlId => controlsById.has(controlId))) return null
    const migratedUtilities = isLegacyDraft
        ? BLINKY_UTILITY_CONTROLS.map(control => ({
            control_id: control.id,
            player: null,
            kind: 'utility',
            physical_button: null,
            legend_label: control.title,
            color: control.defaultColor,
        }))
        : []
    const effectAssignments = isCurrentDraft
        ? normalizeDesignEffectAssignments(
            value.effect_assignments,
            value.player_count,
            { includeTrackball }
        )
        : []
    if (!effectAssignments) return null
    return {
        draft_id: draftId,
        layout_id: DESIGN_LAYOUT_ID,
        player_count: value.player_count,
        players: expectedPlayers,
        controls: [
            ...expectedControlIds.map(controlId => controlsById.get(controlId)),
            ...migratedUtilities,
        ],
        effect_assignments: effectAssignments,
    }
}

/**
 * Capture the exact player-control colors currently visible in the cabinet designer.
 * Cabinet legend labels may be supplied either as controls.json or its mappings object.
 */
export function captureBlinkyDesignDraft({
    colors,
    effectAssignments = [],
    includeTrackball,
    playerCount,
    legend = {},
    draftId,
} = {}) {
    if (!isBlinkyPlayerCount(playerCount)) {
        throw new TypeError('A Blinky design draft requires exactly 2 or 4 players.')
    }
    const mappings = isPlainObject(legend?.mappings) ? legend.mappings : legend
    const normalizedColors = {}
    Object.entries(isPlainObject(colors) ? colors : {}).forEach(([key, color]) => {
        const canonicalKey = key.replace(/^p(\d+)_/i, 'p$1.').toLowerCase()
        const normalizedColor = normalizeDesignColor(color)
        if (normalizedColor) normalizedColors[canonicalKey] = normalizedColor
    })

    const generatedDraftId = draftId || (
        `blinky_design_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`
    )
    const players = Array.from({ length: playerCount }, (_, index) => index + 1)
    const shouldIncludeTrackball = includeTrackball
        ?? Boolean(normalizedColors[BLINKY_TRACKBALL_CONTROL.id])
    const controls = getBlinkyDesignControlIds(
        playerCount,
        { includeTrackball: shouldIncludeTrackball }
    ).map((controlId) => {
        const utilityControl = UTILITY_CONTROLS_BY_ID.get(controlId)
        if (utilityControl) {
            return {
                control_id: controlId,
                player: null,
                kind: 'utility',
                physical_button: null,
                legend_label:
                    normalizeText(mappings?.[controlId]?.label, 80)
                    || utilityControl.title,
                color: normalizedColors[controlId] || utilityControl.defaultColor,
            }
        }

        const match = /^p(\d+)\.(button(\d+)|start|coin)$/.exec(controlId)
        const player = Number(match[1])
        const physicalButton = match[3] ? Number(match[3]) : null
        const fallbackLabel = physicalButton === null
            ? `P${player} ${match[2] === 'coin' ? 'Coin' : 'Start'}`
            : `P${player} Button ${physicalButton}`
        return {
            control_id: controlId,
            player,
            kind: 'button',
            physical_button: physicalButton,
            legend_label: normalizeText(mappings?.[controlId]?.label, 80) || fallbackLabel,
            color: normalizedColors[controlId] || '#333333',
        }
    })
    const draft = normalizeDesignDraft({
        draft_id: generatedDraftId,
        layout_id: DESIGN_LAYOUT_ID,
        player_count: playerCount,
        players,
        controls,
        effect_assignments: effectAssignments,
    })
    if (!draft) throw new TypeError('The current Blinky design could not be captured.')
    return draft
}

/**
 * Validate and canonicalize the immutable, cabinet-grounded design proposal.
 */
export function normalizeDesignProposal(value) {
    const schemaVersion = value?.schema_version
    if (
        schemaVersion !== 1
        && schemaVersion !== 2
    ) return null
    if (
        schemaVersion === 1
            ? !hasExactKeys(value, DESIGN_PROPOSAL_V1_KEYS)
            : !hasExactKeys(value, DESIGN_PROPOSAL_V2_KEYS)
    ) return null

    const preferenceId = normalizeText(value.preference_id, 200)
    if (
        !preferenceId
        || !PREFERENCE_ID_PATTERN.test(preferenceId)
        || FORBIDDEN_IDS.has(preferenceId)
    ) return null

    if (
        !hasExactKeys(value.scope, SCOPE_KEYS)
        || !['game', 'family', 'platform', 'global'].includes(value.scope.kind)
    ) {
        return null
    }
    const scopeId = normalizeDesignScopeId(value.scope.id)
    const scopeLabel = normalizeText(value.scope.label, 200)
    const designDraft = normalizeDesignDraft(value.draft)
    if (!scopeId || !scopeLabel || !designDraft) return null

    const draftDigest = schemaVersion === 2
        ? normalizeText(value.draft_digest, 64)?.toLowerCase()
        : null
    if (schemaVersion === 2 && (!draftDigest || !SHA256_PATTERN.test(draftDigest))) {
        return null
    }

    return {
        schema_version: schemaVersion,
        preference_id: preferenceId,
        scope: {
            kind: value.scope.kind,
            id: scopeId,
            label: scopeLabel,
        },
        ...(schemaVersion === 2 ? { draft_digest: draftDigest } : {}),
        draft: designDraft,
    }
}

/**
 * Derive exact visualizer colors and accessible control metadata from a draft.
 */
export function buildDesignDraftIndex(value) {
    const draft = normalizeDesignDraft(value)
    if (!draft) return null
    const controls = {}
    const colors = {}
    const effects = {}
    draft.controls.forEach((control) => {
        controls[control.control_id] = {
            controlId: control.control_id,
            player: control.player,
            physicalButton: control.physical_button,
            legendLabel: control.legend_label,
            color: control.color,
        }
        colors[control.control_id] = control.color
    })
    draft.effect_assignments.forEach((assignment) => {
        assignment.control_ids.forEach((controlId, index) => {
            effects[controlId] = {
                assignmentId: assignment.assignment_id,
                effectId: assignment.effect_id,
                targetId: assignment.target_id,
                index,
                count: assignment.control_ids.length,
            }
        })
    })
    return { draft, controls, colors, effects }
}

/**
 * Derive exact visualizer colors and accessible control metadata from a proposal.
 */
export function buildDesignProposalIndex(value) {
    const proposal = normalizeDesignProposal(value)
    if (!proposal) return null
    const index = buildDesignDraftIndex(proposal.draft)
    return index
        ? {
            proposal,
            controls: index.controls,
            colors: index.colors,
            effects: index.effects,
        }
        : null
}

const RENDER_MODES = new Set([
    'idle',
    'active',
    'calibration',
    'design',
    'preview-design',
    'proposed-design',
    'saved-design',
])

export function buildBlinkyRenderState({
    panelMode = 'idle',
    focusedDesignProposal = null,
    previewDesignDraft = null,
    savedDesignProposal = null,
} = {}) {
    const proposedDesign = normalizeDesignProposal(focusedDesignProposal)
    const previewDesign = normalizeDesignDraft(previewDesignDraft)
    const savedDesign = normalizeDesignProposal(savedDesignProposal)

    let mode = RENDER_MODES.has(panelMode) && panelMode !== 'preview-design'
        ? panelMode
        : 'idle'
    let designProposal = null
    let designDraft = null
    if (panelMode === 'calibration') {
        mode = 'calibration'
    } else if (proposedDesign) {
        mode = 'proposed-design'
        designProposal = proposedDesign
        designDraft = proposedDesign.draft
    } else if (previewDesign) {
        mode = 'preview-design'
        designDraft = previewDesign
    } else if (panelMode === 'design') {
        mode = 'design'
    } else if (panelMode !== 'calibration' && savedDesign) {
        mode = 'saved-design'
        designProposal = savedDesign
        designDraft = savedDesign.draft
    }

    return { mode, designProposal, designDraft }
}

export function buildBlinkyVisualizerState({
    renderState = { mode: 'idle', designProposal: null, designDraft: null },
    selectedColor = null,
    paintedControlIds = [],
    visibleDraft = null,
    savedPreferences = [],
} = {}) {
    const renderMode = RENDER_MODES.has(renderState?.mode) ? renderState.mode : 'idle'
    const mode = ['design', 'preview-design', 'proposed-design', 'saved-design'].includes(renderMode)
        ? renderMode
        : 'idle'
    const preferenceMode = mode === 'proposed-design' || mode === 'saved-design'
    const designProposal = preferenceMode
        ? normalizeDesignProposal(renderState?.designProposal)
        : null
    if (
        preferenceMode && !designProposal
    ) {
        throw new TypeError('Visualizer preference modes require a complete design proposal.')
    }

    const normalizedVisibleDraft = normalizeDesignDraft(
        designProposal?.draft || renderState?.designDraft || visibleDraft
    )
    if (!normalizedVisibleDraft) {
        throw new TypeError('Visualizer visible_draft must be a complete 2P or 4P cabinet draft.')
    }

    const normalizedSelectedColor = selectedColor === null
        ? null
        : normalizeDesignColor(selectedColor)
    if (selectedColor !== null && !normalizedSelectedColor) {
        throw new TypeError('Visualizer selected_color must be a six-digit hex color or null.')
    }

    const requestedPaintedIds = mode === 'design' && Array.isArray(paintedControlIds)
        ? paintedControlIds
        : []
    const visibleControlIds = normalizedVisibleDraft.controls.map(control => control.control_id)
    const allowedControlIds = new Set(visibleControlIds)
    const normalizedPaintedIds = visibleControlIds
        .filter(controlId => (
            allowedControlIds.has(controlId)
            && requestedPaintedIds.includes(controlId)
        ))
    const activePreference = designProposal
        ? {
            status: mode === 'proposed-design' ? 'proposed' : 'saved',
            preference_id: designProposal.preference_id,
            scope: designProposal.scope,
        }
        : null
    const normalizedSavedPreferences = Array.isArray(savedPreferences)
        ? savedPreferences
            .map(normalizeDesignProposal)
            .filter(Boolean)
            .slice(0, 20)
            .map(proposal => ({
                status: 'saved',
                preference_id: proposal.preference_id,
                scope: proposal.scope,
            }))
        : []

    return {
        schema_version: 1,
        mode,
        selected_color: mode === 'design' ? normalizedSelectedColor : null,
        painted_control_ids: normalizedPaintedIds,
        visible_draft: normalizedVisibleDraft,
        active_preference: activePreference,
        saved_preferences: normalizedSavedPreferences,
    }
}

const resolveStorage = (storage) => {
    if (storage !== undefined) return storage
    try {
        return typeof window !== 'undefined' ? window.localStorage : null
    } catch {
        return null
    }
}

const resolveNow = (now) => {
    const supplied = typeof now === 'function' ? now() : now
    const date = supplied === undefined ? new Date() : supplied instanceof Date ? supplied : new Date(supplied)
    if (Number.isNaN(date.getTime())) throw new TypeError('A valid save timestamp is required.')
    return date.toISOString()
}

const emptyDesignPreferences = () => ({
    schemaVersion: 1,
    activePreferenceId: null,
    updatedAt: null,
    preferences: {},
})

const normalizeDesignPreferencesEnvelope = (value) => {
    if (!hasExactKeys(value, ENVELOPE_KEYS) || value.schemaVersion !== 1) return null
    if (!isPlainObject(value.preferences)) return null

    const preferenceEntries = Object.entries(value.preferences)
    const preferences = {}
    for (const [preferenceId, savedPreference] of preferenceEntries) {
        if (
            FORBIDDEN_IDS.has(preferenceId)
            || !hasExactKeys(savedPreference, SAVED_PREFERENCE_KEYS)
        ) return null
        const proposal = normalizeDesignProposal(savedPreference.proposal)
        const confirmedAt = normalizeIsoTimestamp(savedPreference.confirmedAt)
        if (!proposal || proposal.preference_id !== preferenceId || !confirmedAt) return null
        preferences[preferenceId] = { proposal, confirmedAt }
    }

    if (value.activePreferenceId === null) {
        if (preferenceEntries.length > 0 || value.updatedAt !== null) return null
    } else if (
        typeof value.activePreferenceId !== 'string'
        || !Object.prototype.hasOwnProperty.call(preferences, value.activePreferenceId)
        || !normalizeIsoTimestamp(value.updatedAt)
    ) {
        return null
    }

    return {
        schemaVersion: 1,
        activePreferenceId: value.activePreferenceId,
        updatedAt: value.updatedAt,
        preferences,
    }
}

export function loadBlinkyDesignPreferences({ storage } = {}) {
    const target = resolveStorage(storage)
    if (!target || typeof target.getItem !== 'function') return emptyDesignPreferences()
    try {
        const raw = target.getItem(BLINKY_DESIGN_PREFERENCES_KEY)
        if (!raw) return emptyDesignPreferences()
        return normalizeDesignPreferencesEnvelope(JSON.parse(raw)) || emptyDesignPreferences()
    } catch {
        return emptyDesignPreferences()
    }
}

export function saveBlinkyDesignPreference(proposal, { storage, now } = {}) {
    const normalized = normalizeDesignProposal(proposal)
    if (!normalized) throw new TypeError('Cannot save an invalid Blinky design proposal.')

    const target = resolveStorage(storage)
    if (!target || typeof target.setItem !== 'function') {
        throw new Error('Blinky design preference storage is unavailable.')
    }

    const confirmedAt = resolveNow(now)
    const current = loadBlinkyDesignPreferences({ storage: target })
    const envelope = {
        schemaVersion: 1,
        activePreferenceId: normalized.preference_id,
        updatedAt: confirmedAt,
        preferences: {
            ...current.preferences,
            [normalized.preference_id]: {
                proposal: normalized,
                confirmedAt,
            },
        },
    }

    try {
        target.setItem(BLINKY_DESIGN_PREFERENCES_KEY, JSON.stringify(envelope))
    } catch (cause) {
        throw new Error('Blinky design preference could not be saved.', { cause })
    }
    return envelope
}

export function getActiveDesignPreference(envelope = loadBlinkyDesignPreferences()) {
    const normalized = normalizeDesignPreferencesEnvelope(envelope)
    if (!normalized?.activePreferenceId) return null
    return normalized.preferences[normalized.activePreferenceId]?.proposal || null
}
