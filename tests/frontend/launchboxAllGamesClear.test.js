/**
 * LORA-ALLGAMES-CLEAR-01 source-contract tests.
 *
 * The LaunchBox panel is not mounted in the current Jest frontend harness, so
 * this pins the UI contract in source: both "All Games" and "Clear Filters"
 * must call the same six-dimension reset handler.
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

const requireSourceRegion = (pattern, label) => {
  const match = launchBoxPanelSource.match(pattern)
  if (!match) {
    throw new Error(`${label} should exist in LaunchBoxPanel.jsx`)
  }
  return match[0]
}

const extractButtonContaining = (label, startAt = 0) => {
  const labelIndex = launchBoxPanelSource.indexOf(label, startAt)
  if (labelIndex === -1) {
    throw new Error(`${label} button label should exist in LaunchBoxPanel.jsx`)
  }
  const start = launchBoxPanelSource.lastIndexOf('<button', labelIndex)
  const end = launchBoxPanelSource.indexOf('</button>', labelIndex)
  if (start === -1 || end === -1) {
    throw new Error(`${label} button should be a complete button element`)
  }
  return launchBoxPanelSource.slice(start, end)
}

describe('LORA-ALLGAMES-CLEAR-01: truthful All Games reset', () => {
  it('centralizes the library filter defaults', () => {
    const defaults = requireSourceRegion(
      /const DEFAULT_LIBRARY_FILTERS = Object\.freeze\(\{[\s\S]*?\}\)/,
      'library filter defaults',
    )

    expect(defaults).toContain("platform: 'All'")
    expect(defaults).toContain("genre: 'All'")
    expect(defaults).toContain("year: 'All'")
    expect(defaults).toContain("sortBy: 'lastPlayed'")
    expect(defaults).toContain("sortOrder: 'asc'")
    expect(defaults).toContain("searchQuery: ''")
  })

  it('uses the centralized defaults for initial filter state', () => {
    expect(launchBoxPanelSource).toContain('useState(DEFAULT_LIBRARY_FILTERS.platform)')
    expect(launchBoxPanelSource).toContain('useState(DEFAULT_LIBRARY_FILTERS.genre)')
    expect(launchBoxPanelSource).toContain('useState(DEFAULT_LIBRARY_FILTERS.year)')
    expect(launchBoxPanelSource).toContain('useState(DEFAULT_LIBRARY_FILTERS.sortBy)')
    expect(launchBoxPanelSource).toContain('useState(DEFAULT_LIBRARY_FILTERS.sortOrder)')
    expect(launchBoxPanelSource).toContain('useState(DEFAULT_LIBRARY_FILTERS.searchQuery)')
  })

  it('reset handler clears all six filter dimensions', () => {
    const handler = requireSourceRegion(
      /const handleClearAllFilters = useCallback\(\(\) => \{[\s\S]*?\}, \[\]\)/,
      'handleClearAllFilters handler',
    )

    expect(handler).toContain('setPlatformFilter(DEFAULT_LIBRARY_FILTERS.platform)')
    expect(handler).toContain('setGenreFilter(DEFAULT_LIBRARY_FILTERS.genre)')
    expect(handler).toContain('setYearFilter(DEFAULT_LIBRARY_FILTERS.year)')
    expect(handler).toContain('setSortBy(DEFAULT_LIBRARY_FILTERS.sortBy)')
    expect(handler).toContain('setSortOrder(DEFAULT_LIBRARY_FILTERS.sortOrder)')
    expect(handler).toContain('setSearchQuery(DEFAULT_LIBRARY_FILTERS.searchQuery)')
    expect(handler).toContain('WHY(LORA-ALLGAMES-CLEAR-01)')
  })

  it('tracks active filters across all six dimensions', () => {
    const activeCheck = requireSourceRegion(
      /const hasActiveLibraryFilters = \([\s\S]*?\)/,
      'hasActiveLibraryFilters check',
    )

    expect(activeCheck).toContain('platformFilter !== DEFAULT_LIBRARY_FILTERS.platform')
    expect(activeCheck).toContain('genreFilter !== DEFAULT_LIBRARY_FILTERS.genre')
    expect(activeCheck).toContain('yearFilter !== DEFAULT_LIBRARY_FILTERS.year')
    expect(activeCheck).toContain('sortBy !== DEFAULT_LIBRARY_FILTERS.sortBy')
    expect(activeCheck).toContain('sortOrder !== DEFAULT_LIBRARY_FILTERS.sortOrder')
    expect(activeCheck).toContain('searchQuery !== DEFAULT_LIBRARY_FILTERS.searchQuery')
  })

  it('All Games button calls the shared clear handler and only appears active at true defaults', () => {
    const allGamesButton = requireSourceRegion(
      /<button\s+className=\{`lora-sidebar-item \$\{!hasActiveLibraryFilters \? 'active' : ''\}`\}\s+onClick=\{handleClearAllFilters\}[\s\S]*?All Games[\s\S]*?<\/button>/,
      'sidebar All Games button',
    )

    expect(allGamesButton).toContain('onClick={handleClearAllFilters}')
    expect(allGamesButton).toContain("!hasActiveLibraryFilters ? 'active' : ''")
  })

  it('renders a conditional Clear Filters button wired to the shared handler', () => {
    const clearFiltersButton = extractButtonContaining('Clear Filters')

    expect(launchBoxPanelSource).toContain('{hasActiveLibraryFilters && (')
    expect(clearFiltersButton).toContain('className="lora-clear-filters-btn"')
    expect(clearFiltersButton).toContain('onClick={handleClearAllFilters}')
    expect(clearFiltersButton).toContain('aria-label="Clear all filters"')
  })
})
