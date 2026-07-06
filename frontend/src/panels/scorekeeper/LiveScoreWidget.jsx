/**
 * LiveScoreWidget - compact ScoreKeeper score display.
 *
 * Hydrates from the local MAME live-score file when present, falls back to the
 * cabinet's local top score, then updates from ScoreKeeper gateway events.
 */
import { useState, useEffect } from 'react'
import { buildGatewayWsIdentityUrl, generateCorrelationId } from '../../utils/network'
import { getLiveScore, getTopScore } from '../../services/scorekeeperClient'
import { normalizeScoreEvent } from '../../services/scorekeeperEvents'
import { buildLiveScoreState } from './liveScoreState'

export default function LiveScoreWidget() {
    const [data, setData] = useState(null)
    const [connectionState, setConnectionState] = useState('connecting')

    useEffect(() => {
        let cancelled = false

        const hydrateScoreState = async () => {
            let liveScoreDisplayed = false
            try {
                const live = await getLiveScore()
                const liveState = buildLiveScoreState(live)
                if (!cancelled && liveState.data) {
                    setData(liveState.data)
                    liveScoreDisplayed = liveState.blockTopScoreFallback
                    if (liveState.data.kind === 'live') return
                }
            } catch (err) {
                console.warn('[LiveScoreWidget] Live score check failed:', err)
            }

            try {
                const result = await getTopScore()
                const score = Number(result?.score)
                if (!cancelled && !liveScoreDisplayed && Number.isFinite(score) && score > 0) {
                    setData(prev => prev?.kind === 'latest' ? prev : {
                        kind: 'top',
                        score,
                        player: result?.player ?? null,
                        rom: result?.game || result?.game_id || 'Local score',
                        date: result?.date || null,
                    })
                } else if (!cancelled && !liveScoreDisplayed) {
                    setData(prev => prev?.kind === 'latest' ? prev : null)
                }
            } catch (err) {
                console.warn('[LiveScoreWidget] Top score hydration failed:', err)
                if (!cancelled && !liveScoreDisplayed) {
                    setData(prev => prev?.kind === 'latest' ? prev : null)
                }
            }
        }

        const renderLiveScore = (scoreEvent) => {
            if (!scoreEvent || cancelled) return
            setData({
                kind: 'latest',
                score: scoreEvent.score,
                player: scoreEvent.player || null,
                rom: scoreEvent.game || scoreEvent.game_id || null,
                timestamp: scoreEvent.timestamp || null,
                receivedAt: Date.now(),
            })
        }

        hydrateScoreState()
        const livePollId = window.setInterval(hydrateScoreState, 2500)

        const wsUrl = buildGatewayWsIdentityUrl('/scorekeeper/ws', {
            panel: 'live-score-widget',
            corrId: generateCorrelationId('live-score-widget')
        })

        let ws
        try {
            ws = new WebSocket(wsUrl)
        } catch (err) {
            setConnectionState('offline')
            console.warn('[LiveScoreWidget] WebSocket unavailable:', err)
        }

        if (ws) {
            ws.onopen = () => {
                if (!cancelled) {
                    setConnectionState('connected')
                }
            }

            ws.onmessage = (ev) => {
                try {
                    const msg = JSON.parse(ev.data)
                    const normalized = normalizeScoreEvent(msg)
                    if (normalized?.kind === 'score') {
                        renderLiveScore(normalized.score)
                    } else if (normalized?.kind === 'refresh') {
                        hydrateScoreState()
                    }
                } catch (err) {
                    console.warn('[LiveScoreWidget] WebSocket message parse failed:', err)
                }
            }

            ws.onclose = () => {
                if (!cancelled) {
                    setConnectionState('offline')
                }
            }

            ws.onerror = (err) => {
                if (!cancelled) {
                    setConnectionState('offline')
                }
                console.warn('[LiveScoreWidget] WebSocket error:', err)
            }
        }

        return () => {
            cancelled = true
            window.clearInterval(livePollId)
            if (ws) {
                ws.close()
            }
        }
    }, [])

    const isLatest = data?.kind === 'latest'
    const isLive = data?.kind === 'live'
    const isStaleLive = data?.kind === 'stale-live'
    const isOffline = connectionState === 'offline'
    const hasScore = !!data && data.score !== null && data.score !== undefined
    const label = isLive ? 'MAME LIVE SCORE' : isLatest ? 'LATEST SUBMITTED' : isStaleLive ? 'MAME SCORE STALE' : hasScore ? 'LOCAL TOP SCORE FALLBACK' : 'WAITING FOR SCORE SOURCE'
    const connectionLabel = isOffline ? 'Local updates offline' : connectionState === 'connected' ? 'Local updates ready' : 'Checking local score source'

    const formatScore = (val) => {
        if (val == null) return '--'
        return Number(val).toLocaleString()
    }

    const scoreTiming = () => {
        if (data?.kind === 'live') return 'live now'
        if (data?.kind === 'stale-live') return 'waiting for fresh MAME output'
        if (data?.kind === 'latest') return 'just now'
        if (data?.date) return `recorded ${data.date}`
        return null
    }

    return (
        <div className={`live-score-widget ${(isLive || isLatest) && !isOffline ? 'live' : isOffline || isStaleLive ? 'stale' : 'idle'}`}>
            <div className="live-score-header">
                <span className={`live-dot ${(isLive || isLatest) && !isOffline ? 'active' : ''}`} />
                <span className="live-label">
                    {label}
                </span>
            </div>
            {hasScore ? (
                <div className="live-score-body">
                    <div className="live-rom">{data.rom || '--'}</div>
                    <div className="live-score-value">{formatScore(data.score)}</div>
                    <div className="live-meta">
                        Player {data.player || '--'}
                        {scoreTiming() && (
                            <span className="live-age"> - {scoreTiming()}</span>
                        )}
                        <span className="live-age"> - {connectionLabel}</span>
                    </div>
                </div>
            ) : isStaleLive ? (
                <div className="live-score-empty">
                    <span className="material-symbols-outlined" style={{ fontSize: '1.5rem', opacity: 0.3 }}>schedule</span>
                    <span>Stale MAME output detected. Waiting for fresh score data.</span>
                    <span className="live-age">{data?.rom ? `${data.rom} - ` : ''}{connectionLabel}</span>
                </div>
            ) : (
                <div className="live-score-empty">
                    <span className="material-symbols-outlined" style={{ fontSize: '1.5rem', opacity: 0.3 }}>sports_esports</span>
                    <span>Waiting for MAME output or a submitted score</span>
                    <span className="live-age">{connectionLabel}</span>
                </div>
            )}
        </div>
    )
}
