import fs from 'fs'
import path from 'path'
import { fileURLToPath } from 'url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(__dirname, '..', '..')

function readRepoFile(relativePath) {
  return fs.readFileSync(path.join(repoRoot, relativePath), 'utf8')
}

describe('ScoreKeeper Sam live path static regressions', () => {
  test('canonical panel no longer references undefined profile setter', () => {
    const source = readRepoFile('frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx')

    expect(source).not.toContain('setProfileData')
    expect(source).toContain('setFallbackProfileData')
    expect(source).toContain("searchParams.get('display') === 'bigboard'")
  })

  test('Assistants still routes action=highscores to CabinetHighScoresPanel', () => {
    const source = readRepoFile('frontend/src/components/Assistants.jsx')

    expect(source).toContain("agent === 'scorekeeper' || agent === 'sam' || agent === 'historian'")
    expect(source).toContain("action === 'highscores'")
    expect(source).toContain('<CabinetHighScoresPanel />')
  })

  test('completed backend tournament payload remains completed and surfaces champion', () => {
    const panelSource = readRepoFile('frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx')
    const tournamentSource = readRepoFile('frontend/src/panels/scorekeeper/useTournament.js')

    expect(tournamentSource).toContain("status: data.status || 'active'")
    expect(tournamentSource).toContain("const winnerObject = finalMatch?.winner || (data.winner ? createPlayerObject(data.winner, 'winner') : null)")
    expect(panelSource).toContain("tournament.status === 'completed'")
    expect(panelSource).toContain('Champion: {tournament.winner.name}')
    expect(tournamentSource).toContain("if (serverData.status === 'completed')")
  })

  test('direct bracket clicks are backend-first and local archive UI is wired', () => {
    const panelSource = readRepoFile('frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx')
    const tournamentSource = readRepoFile('frontend/src/panels/scorekeeper/useTournament.js')
    const client = readRepoFile('frontend/src/services/scorekeeperClient.js')
    const advanceStart = tournamentSource.indexOf('const advancePlayer = useCallback(async')
    const advanceEnd = tournamentSource.indexOf('const createCustomBracket = useCallback(async')
    const advanceBody = tournamentSource.slice(advanceStart, advanceEnd)

    expect(tournamentSource).toContain('archiveTournament')
    expect(tournamentSource).toContain('archivedTournamentList')
    expect(panelSource).toContain('Archive Completed')
    expect(panelSource).toContain("tournament.status === 'archived' ? 'Archived'")
    expect(tournamentSource).toContain('Archived tournament')
    expect(advanceStart).toBeGreaterThan(-1)
    expect(advanceBody).toContain('await previewTournamentReport(payload)')
    expect(advanceBody).toContain('const result = await applyTournamentReport(payload)')
    expect(advanceBody).toContain('applyBackendTournament(serverData, { silent: true })')
    expect(advanceBody).toContain('TOURNAMENT_SAVE_FAILURE_MESSAGE')
    expect(advanceBody).not.toContain('setTournament(prev =>')
    expect(client).toContain('export async function archiveTournament')
    expect(client).toContain("method: 'POST'")
    expect(client).toContain('/archive')
  })

  test('LiveScoreWidget hydrates honestly and keeps score_updated realtime path', () => {
    const source = readRepoFile('frontend/src/panels/scorekeeper/LiveScoreWidget.jsx')

    expect(source).toContain('getTopScore')
    expect(source).toContain('getLiveScore')
    expect(source).toContain("import { normalizeScoreEvent }")
    expect(source).toContain('getTopScore()')
    expect(source).toContain("buildGatewayWsIdentityUrl('/scorekeeper/ws'")
    expect(source).toContain("normalized?.kind === 'score'")
    expect(source).toContain("normalized?.kind === 'refresh'")
    expect(source).toContain("'MAME LIVE SCORE'")
    expect(source).toContain("'LATEST SUBMITTED'")
    expect(source).toContain("'LOCAL TOP SCORE FALLBACK'")
    expect(source).toContain("'WAITING FOR SCORE SOURCE'")
    expect(source).toContain('Waiting for MAME output or a submitted score')
    expect(source).toContain('Stale MAME output detected. Waiting for fresh score data.')
    expect(source).toContain('Local updates offline')
    expect(source).toContain('buildLiveScoreState(live)')
    expect(source).not.toContain('Start a MAME game')
    expect(source).not.toContain("player: live?.player || 'P1'")
    expect(source).not.toContain("player: result?.player || 'P1'")
    expect(source).not.toContain('age_seconds: 0')
  })

  test('ScoreKeeperPanel only prepends normalized score events to leaderboard rows', () => {
    const source = readRepoFile('frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx')

    expect(source).toContain("subscribeToScores((event) =>")
    expect(source).toContain("event?.kind === 'score'")
    expect(source).toContain('event.score')
    expect(source).toContain('deferredRefresh()')
    expect(source).not.toContain('const next = [entry, ...prev]')
  })

  test('ScoreKeeperPanel surfaces matrix-backed MAME capture labels without proven claims', () => {
    const source = readRepoFile('frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx')
    const client = readRepoFile('frontend/src/services/scorekeeperClient.js')

    expect(source).toContain('getMameCaptureStatus')
    expect(source).toContain('MAME capture: {mameCaptureStatus.ui_label')
    expect(source).toContain("'Manual scoring available'")
    expect(client).toContain('export async function getMameCaptureStatus')
    expect(client).toContain('/mame/status')
    expect(source).not.toContain('Automatic capture proven')
  })

  test('manual score entry requires cleaned preview identity before apply', () => {
    const source = readRepoFile('frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx')

    expect(source).toContain('const EMPTY_SCORE_FORM')
    expect(source).toContain('function cleanScoreFormValue')
    expect(source).toContain('const handleManualScorePreview')
    expect(source).toContain('const handleManualScoreApply')
    expect(source).toContain('disabled={!canPreviewManualScore}')
    expect(source).toContain('disabled={!canPreviewQuickScore}')
    expect(source).toContain("scorePreview ? (guestScoreNeedsConfirmation ? 'Confirm Guest' : 'Log Score') : 'Preview Score'")
    expect(source).toContain('guestScoreNeedsConfirmation')
    expect(source).toContain('Confirm Guest')
    expect(source).toContain('GUEST_SCORE_WARNING')
    expect(source).toContain('setScorePreview(null)')
    expect(source).not.toContain('submitScoreViaLaunchboxScoreProxy')
    expect(source).not.toContain('const first = Array.isArray(matches)')
    expect(source).not.toContain("setScoreForm({ game: '--', player: '--', score: '--' })")
  })

  test('score WebSocket helper normalizes score_record and refresh-only score_updated events', () => {
    const helperSource = readRepoFile('frontend/src/services/scorekeeperEvents.js')
    const wsSource = readRepoFile('frontend/src/services/supabaseClient.js')

    expect(helperSource).toContain('export function normalizeScoreEvent')
    expect(helperSource).toContain("eventType === 'score_record'")
    expect(helperSource).toContain("eventType === 'score_updated'")
    expect(helperSource).toContain("{ kind: 'refresh', raw: payload }")
    expect(wsSource).toContain("import { normalizeScoreEvent } from './scorekeeperEvents.js'")
    expect(wsSource).toContain('onInsert(normalized)')
  })
})
