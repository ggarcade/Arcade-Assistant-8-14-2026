const freezeRows = (rows) => Object.freeze(rows.map(row => Object.freeze([...row])))

export const resolveBlinkyControlColor = (colors, controlId) => {
    const color = colors?.[controlId]
    return typeof color === 'string' && color.trim() ? color : '#333'
}

export const BLINKY_UTILITY_CONTROLS = Object.freeze([
    Object.freeze({
        id: 'mouse.left',
        label: 'ML',
        title: 'Mouse Left',
        defaultColor: '#06b6d4',
    }),
    Object.freeze({
        id: 'mouse.right',
        label: 'MR',
        title: 'Mouse Right',
        defaultColor: '#06b6d4',
    }),
    Object.freeze({
        id: 'aux.1',
        label: 'A1',
        title: 'Auxiliary 1',
        defaultColor: '#f59e0b',
    }),
    Object.freeze({
        id: 'aux.2',
        label: 'A2',
        title: 'Auxiliary 2',
        defaultColor: '#f59e0b',
    }),
])

export const BLINKY_TRACKBALL_CONTROL = Object.freeze({
    id: 'trackball',
    label: 'TRACK',
    title: 'Trackball',
    defaultColor: '#0ea5e9',
})

const BLINKY_UTILITY_CONTROL_IDS = new Set(
    [...BLINKY_UTILITY_CONTROLS, BLINKY_TRACKBALL_CONTROL].map(control => control.id)
)

export const BLINKY_PLAYER_GEOMETRY = Object.freeze({
    1: Object.freeze({
        label: 'P1',
        actionRows: freezeRows([
            ['button1', 'button2', 'button3', 'button7'],
            ['button4', 'button5', 'button6', 'button8'],
        ]),
        utilityControls: Object.freeze(['start', 'coin']),
    }),
    2: Object.freeze({
        label: 'P2',
        actionRows: freezeRows([
            ['button1', 'button2', 'button3', 'button7'],
            ['button4', 'button5', 'button6', 'button8'],
        ]),
        utilityControls: Object.freeze(['start', 'coin']),
    }),
    3: Object.freeze({
        label: 'P3',
        actionRows: freezeRows([
            ['button1', 'button2'],
            ['button3', 'button4'],
        ]),
        utilityControls: Object.freeze(['start', 'coin']),
    }),
    4: Object.freeze({
        label: 'P4',
        actionRows: freezeRows([
            ['button1', 'button2'],
            ['button3', 'button4'],
        ]),
        utilityControls: Object.freeze(['start', 'coin']),
    }),
})

export const BLINKY_EFFECT_TARGETS = Object.freeze([
    Object.freeze({ id: 'whole_design', label: 'Whole design' }),
    Object.freeze({ id: 'top_row', label: 'Top action row' }),
    Object.freeze({ id: 'bottom_row', label: 'Bottom action row' }),
    Object.freeze({ id: 'player_1', label: 'Player 1' }),
    Object.freeze({ id: 'player_2', label: 'Player 2' }),
    Object.freeze({ id: 'player_3', label: 'Player 3', minimumPlayers: 4 }),
    Object.freeze({ id: 'player_4', label: 'Player 4', minimumPlayers: 4 }),
    Object.freeze({ id: 'left_utilities', label: 'ML / MR / A1 / A2' }),
    Object.freeze({ id: 'start_coin', label: 'Start / Coin' }),
])

export const isBlinkyPlayerCount = value => value === 2 || value === 4

export const getBlinkyPlayerControlIds = (player) => {
    const geometry = BLINKY_PLAYER_GEOMETRY[player]
    if (!geometry) return []
    return [
        ...geometry.actionRows.flat(),
        ...geometry.utilityControls,
    ].map(control => `p${player}.${control}`)
}

export const getBlinkyDesignControlIds = (
    playerCount,
    { includeTrackball = false } = {}
) => {
    if (!isBlinkyPlayerCount(playerCount)) return []
    const playerControlIds = Array.from(
        { length: playerCount },
        (_, index) => getBlinkyPlayerControlIds(index + 1)
    ).flat()
    return [
        ...playerControlIds,
        ...BLINKY_UTILITY_CONTROLS.map(control => control.id),
        ...(includeTrackball ? [BLINKY_TRACKBALL_CONTROL.id] : []),
    ]
}

export const getBlinkyPlayerButtonCount = (player) => (
    BLINKY_PLAYER_GEOMETRY[player]?.actionRows.flat().length || 0
)

export const normalizeBlinkyDesignControlId = (value) => {
    const controlId = String(value || '').trim().toLowerCase().replace(/^p(\d+)_/, 'p$1.')
    if (BLINKY_UTILITY_CONTROL_IDS.has(controlId)) return controlId

    const match = /^p([1-4])\.(button([1-8])|start|coin)$/.exec(controlId)
    if (!match) return null
    const player = Number(match[1])
    const physicalButton = match[3] ? Number(match[3]) : null
    return physicalButton === null || physicalButton <= getBlinkyPlayerButtonCount(player)
        ? controlId
        : null
}

export const getAvailableBlinkyEffectTargets = (
    playerCount,
    { includeTrackball = false } = {}
) => (
    isBlinkyPlayerCount(playerCount)
        ? BLINKY_EFFECT_TARGETS.filter(target => (
            !target.minimumPlayers || playerCount >= target.minimumPlayers
        )).map(target => (
            includeTrackball && target.id === 'left_utilities'
                ? { ...target, label: `${target.label} / Trackball` }
                : target
        ))
        : []
)

/**
 * Resolve a semantic effect target to the exact ordered controls on this layout.
 * The returned order is always the canonical visualizer/draft order.
 */
export const getBlinkyEffectTargetControlIds = (
    targetId,
    playerCount,
    { includeTrackball = false } = {}
) => {
    if (!isBlinkyPlayerCount(playerCount)) return []
    const availableTarget = getAvailableBlinkyEffectTargets(
        playerCount,
        { includeTrackball }
    )
        .find(target => target.id === targetId)
    if (!availableTarget) return []

    const allControlIds = getBlinkyDesignControlIds(playerCount, { includeTrackball })
    if (targetId === 'whole_design') return allControlIds
    if (targetId === 'left_utilities') {
        return allControlIds.filter(controlId => BLINKY_UTILITY_CONTROL_IDS.has(controlId))
    }
    if (targetId === 'start_coin') {
        return allControlIds.filter(controlId => /\.(start|coin)$/.test(controlId))
    }
    if (targetId.startsWith('player_')) {
        const player = Number(targetId.slice('player_'.length))
        return allControlIds.filter(controlId => controlId.startsWith(`p${player}.`))
    }
    if (targetId === 'top_row' || targetId === 'bottom_row') {
        const rowIndex = targetId === 'top_row' ? 0 : 1
        const rowIds = new Set(
            Array.from({ length: playerCount }, (_, index) => {
                const player = index + 1
                return BLINKY_PLAYER_GEOMETRY[player].actionRows[rowIndex]
                    .map(control => `p${player}.${control}`)
            }).flat()
        )
        return allControlIds.filter(controlId => rowIds.has(controlId))
    }
    return []
}
