const CONTROL_EVENT_TYPES = new Set(['connected', 'subscribed', 'pong', 'error'])

function firstMeaningful(...values) {
    for (const value of values) {
        if (value === undefined || value === null) continue
        const text = String(value).trim()
        if (text) return text
    }
    return null
}

function numericScore(value) {
    if (value === undefined || value === null || value === '') return null
    const score = Number(value)
    return Number.isFinite(score) ? score : null
}

function normalizeScoreObject(scoreLike, payload, eventType) {
    if (!scoreLike || typeof scoreLike !== 'object') return null

    const score = numericScore(scoreLike.score)
    if (score === null) return null

    const game = firstMeaningful(
        scoreLike.game,
        scoreLike.game_title,
        scoreLike.title,
        scoreLike.rom,
        payload?.game,
        payload?.game_title,
        payload?.title,
        payload?.rom,
        scoreLike.game_id,
        payload?.game_id
    )
    const player = firstMeaningful(scoreLike.player, scoreLike.initials, scoreLike.name)
    const timestamp = firstMeaningful(scoreLike.timestamp, scoreLike.achieved_at, scoreLike.date, payload?.timestamp)
    const gameId = firstMeaningful(scoreLike.game_id, payload?.game_id)
    const source = firstMeaningful(scoreLike.source, payload?.source)

    return {
        kind: 'score',
        score: {
            ...(game ? { game } : {}),
            ...(gameId ? { game_id: gameId } : {}),
            ...(player ? { player } : {}),
            score,
            ...(timestamp ? { timestamp } : {}),
            ...(source ? { source } : {}),
            ...(scoreLike.previous_top !== undefined ? { previous_top: scoreLike.previous_top } : {}),
            event_type: eventType,
        },
        raw: payload,
    }
}

export function normalizeScoreEvent(payload) {
    if (!payload || typeof payload !== 'object') return null

    const eventType = payload.type
    if (!eventType || CONTROL_EVENT_TYPES.has(eventType)) return null

    if (eventType === 'score_record') {
        const firstRecord = Array.isArray(payload.records) ? payload.records[0] : null
        return normalizeScoreObject(firstRecord, payload, eventType) || { kind: 'refresh', raw: payload }
    }

    if (eventType === 'score_updated') {
        const scorePayload = payload.entry || payload.new || payload
        const normalized = normalizeScoreObject(scorePayload, payload, eventType)
        if (normalized) return normalized
        return { kind: 'refresh', raw: payload }
    }

    return null
}
