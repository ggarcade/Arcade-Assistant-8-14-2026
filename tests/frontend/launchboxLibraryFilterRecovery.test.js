/**
 * LORA-11 recovery path tests — source-contract style
 *
 * Tests (a)-(e) from the LORA-11 work order, verifying that a stale-blanked
 * grid always has a way home: warmup, error, or data — never a silent blank.
 *
 * TEST STYLE NOTE (audit amendment): These are source-contract string pins.
 * The defect class (runtime state combination) would ideally use mounted-panel
 * tests with mocked fetch + fake timers, but the existing suite infrastructure
 * (launchboxLibraryFilterFreshness.test.js) is source-contract only, and the
 * repo's Jest config does not mount JSX components. These pins ensure the
 * structural conditions for recovery exist in the source; runtime behavior is
 * verified by Greg's manual acceptance tests and the esbuild bundle check.
 */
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

const countLoadedCacheKeyRefMirrors = (source) => (
  source.match(/loadedLibraryPageCacheKeyRef\.current = libraryPageCacheKey/g) || []
).length

const requireSourceRegion = (pattern, label) => {
  const match = launchBoxPanelSource.match(pattern)
  if (!match) {
    throw new Error(`${label} should exist in LaunchBoxPanel.jsx`)
  }
  return match[0]
}

describe('LORA-11: stale-filter recovery paths', () => {
  // ─── Structural prerequisites ─────────────────────────────────────────────

  it('has a ref mirror for the loaded cache key (closure truth)', () => {
    // The loadedLibraryPageCacheKeyRef must exist so the fetch closure can
    // compute staleForThisFetch without relying on stale React state.
    expect(launchBoxPanelSource).toContain('const loadedLibraryPageCacheKeyRef = useRef(null)')
  })

  it('mirrors the ref at both mutation sites (hydrate + fetch success)', () => {
    const hydrateEffect = requireSourceRegion(
      /useEffect\(\(\) => {\s*if \(loadedLibraryPageCacheKey === libraryPageCacheKey\) return[\s\S]*?}, \[libraryPageCacheKey, loadedLibraryPageCacheKey\]\)/,
      'cache-hydrate effect',
    )
    const fetchSuccessBlock = requireSourceRegion(
      /if \(!cancelled\) {\s*writeLibraryPageCache\(libraryPageCacheKey, normalized\)[\s\S]*?setError\(null\)\s*}/,
      'fetch-success block',
    )

    // WHY(LORA-13): the old assertion only counted two writes, allowing both
    // to live in hydrate. This pins one write per mutation site.
    expect(countLoadedCacheKeyRefMirrors(launchBoxPanelSource)).toBe(2)
    expect(countLoadedCacheKeyRefMirrors(hydrateEffect)).toBe(1)
    expect(countLoadedCacheKeyRefMirrors(fetchSuccessBlock)).toBe(1)
    expect(fetchSuccessBlock.indexOf('hasLoadedOnceRef.current = true')).toBeLessThan(
      fetchSuccessBlock.indexOf('loadedLibraryPageCacheKeyRef.current = libraryPageCacheKey')
    )
    expect(fetchSuccessBlock.indexOf('loadedLibraryPageCacheKeyRef.current = libraryPageCacheKey')).toBeLessThan(
      fetchSuccessBlock.indexOf('setGames(normalized.games)')
    )
  })

  it('computes staleForThisFetch from the ref in the fetch closure', () => {
    expect(launchBoxPanelSource).toContain('const staleForThisFetch = loadedLibraryPageCacheKeyRef.current !== null')
    expect(launchBoxPanelSource).toContain('&& loadedLibraryPageCacheKeyRef.current !== libraryPageCacheKey')
  })

  // ─── (a) Timeout-abort recovery ───────────────────────────────────────────

  it('(a) timeout-abort catch gate treats stale like first-load', () => {
    // The timeout-abort branch must fire for stale grids, not just first loads.
    // Before LORA-11: `!hasLoadedOnceRef.current && (err.name === 'AbortError' && timedOut)`
    // After LORA-11:  `(!hasLoadedOnceRef.current || staleForThisFetch) && ...`
    expect(launchBoxPanelSource).toContain(
      "(!hasLoadedOnceRef.current || staleForThisFetch) && (err.name === 'AbortError' && timedOut)"
    )
  })

  it('(a) timeout-abort has a committed success key before stale recovery reads it', () => {
    const fetchSuccessBlock = requireSourceRegion(
      /if \(!cancelled\) {\s*writeLibraryPageCache\(libraryPageCacheKey, normalized\)[\s\S]*?setError\(null\)\s*}/,
      'fetch-success block',
    )

    // WHY(LORA-13): after the first successful load, a later timeout-abort can
    // only enter the stale recovery gate if the success path mirrored the loaded key.
    expect(fetchSuccessBlock).toContain('loadedLibraryPageCacheKeyRef.current = libraryPageCacheKey')
    expect(launchBoxPanelSource).toContain('const staleForThisFetch = loadedLibraryPageCacheKeyRef.current !== null')
    expect(launchBoxPanelSource).toContain('&& loadedLibraryPageCacheKeyRef.current !== libraryPageCacheKey')
    expect(launchBoxPanelSource).toContain(
      "(!hasLoadedOnceRef.current || staleForThisFetch) && (err.name === 'AbortError' && timedOut)"
    )
    expect(launchBoxPanelSource).toContain("setStartupWarmup(makeLocalWarmupState(startupWarmupRef.current, 'warming_up'))")
  })

  // ─── (b) Restart-window recovery ──────────────────────────────────────────

  it('(b) warmup countdown renders for stale grids, not just first loads', () => {
    // showWarmupLoad must consider libraryResultsStale
    expect(launchBoxPanelSource).toContain(
      "const showWarmupLoad = startupWarmup && (!hasLoadedOnce || libraryResultsStale) && startupWarmup.status !== 'error'"
    )
  })

  it('(b) warmup tick effect fires for stale grids', () => {
    // The tick effect guard must allow stale grids through
    expect(launchBoxPanelSource).toContain(
      '!startupWarmup || (hasLoadedOnce && !libraryResultsStale)'
    )
  })

  it('(b) auto-retry effect fires for stale grids', () => {
    // The retry effect guard must allow stale grids through
    expect(launchBoxPanelSource).toContain(
      "!startupWarmup || (hasLoadedOnce && !libraryResultsStale) || startupWarmup.status === 'error'"
    )
  })

  it('(b) both warmup effects include libraryResultsStale in deps', () => {
    // The deps arrays must include libraryResultsStale for re-evaluation
    const depsMatches = launchBoxPanelSource.match(
      /\[startupWarmup, hasLoadedOnce, libraryResultsStale\]/g
    )
    expect(depsMatches).not.toBeNull()
    expect(depsMatches.length).toBeGreaterThanOrEqual(2)
  })

  // ─── (c) Hard error wall ──────────────────────────────────────────────────

  it('(c) showBlockingError renders for stale grids (a303c83 preserved)', () => {
    expect(launchBoxPanelSource).toContain(
      'const showBlockingError = error && (!hasLoadedOnce || libraryResultsStale)'
    )
  })

  // ─── (d) A→B race pin ─────────────────────────────────────────────────────

  it('(d) cancelled early-return prevents stranded state from aborted fetches', () => {
    // The cancelled guard must exist in the catch to prevent stale A results
    // from overwriting live B results
    expect(launchBoxPanelSource).toContain('if (cancelled) {')
    expect(launchBoxPanelSource).toContain('return')
  })

  // ─── (e) S11: stale + warmup error → startup-problem wall ─────────────────

  it('(e) showStartupProblem renders for stale grids with warmup error', () => {
    // Before LORA-11: `startupWarmup && !hasLoadedOnce && startupWarmup.status === 'error'`
    // After LORA-11:  `startupWarmup && (!hasLoadedOnce || libraryResultsStale) && ...`
    expect(launchBoxPanelSource).toContain(
      "const showStartupProblem = startupWarmup && (!hasLoadedOnce || libraryResultsStale) && startupWarmup.status === 'error'"
    )
  })

  // ─── Network error recovery ───────────────────────────────────────────────

  it('network-failure catch gate treats stale like first-load', () => {
    expect(launchBoxPanelSource).toContain(
      "(!hasLoadedOnceRef.current || staleForThisFetch) && (err?.message || '').includes('Failed to fetch')"
    )
  })

  it('generic non-abort catch gate treats stale like first-load', () => {
    expect(launchBoxPanelSource).toContain(
      "(!hasLoadedOnceRef.current || staleForThisFetch) && err.name !== 'AbortError'"
    )
  })

  // ─── Hoisted stale computation ────────────────────────────────────────────

  it('libraryResultsStale is not declared twice (hoisted correctly)', () => {
    const declarations = launchBoxPanelSource.match(
      /const libraryResultsStale = hasLoadedOnce && loadedLibraryPageCacheKey !== libraryPageCacheKey/g
    )
    expect(declarations).not.toBeNull()
    expect(declarations.length).toBe(1)
  })
})
