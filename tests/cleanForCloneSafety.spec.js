import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const rootDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const script = fs.readFileSync(path.join(rootDir, 'clean_for_clone.bat'), 'utf8')

describe('clean_for_clone ScoreKeeper safety guard', () => {
  test('requires a ScoreKeeper-specific destructive-data confirmation', () => {
    expect(script).toContain('[SCOREKEEPER WARNING]')
    expect(script).toContain('scores.jsonl')
    expect(script).toContain('tournaments')
    expect(script).toContain('Type DELETE SCOREKEEPER')
  })

  test('generic clone confirmation is not enough to wipe ScoreKeeper history', () => {
    expect(script).toContain('call :ConfirmScoreKeeperCleanup')
    expect(script).toContain('if /I "%CLEAN_SCOREKEEPER%"=="Y"')
    expect(script).toContain('call :CleanFolderContentsExcept ".aa\\state" "scorekeeper"')
    expect(script).toContain('Preserving state\\scorekeeper due to ScoreKeeper confirmation.')
  })
})
