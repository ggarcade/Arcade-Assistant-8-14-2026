import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from '@jest/globals'

const __filename = fileURLToPath(import.meta.url)
const repoRoot = path.resolve(path.dirname(__filename), '..', '..')
const launchBoxPanelSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'launchbox', 'LaunchBoxPanel.jsx'),
  'utf8',
)

describe('LoRa library filter freshness contract', () => {
  it('does not render stale all-games data under a newly selected platform filter', () => {
    expect(launchBoxPanelSource).toContain('loadedLibraryPageCacheKey')
    expect(launchBoxPanelSource).toContain('setLoadedLibraryPageCacheKey(libraryPageCacheKey)')
    expect(launchBoxPanelSource).toContain('libraryResultsStale')
    expect(launchBoxPanelSource).toContain('libraryResultsStale ? [] : (games || [])')
    expect(launchBoxPanelSource).toContain('loading && (!hasLoadedOnce || libraryResultsStale)')
    expect(launchBoxPanelSource).toContain('error && (!hasLoadedOnce || libraryResultsStale)')
  })
})
