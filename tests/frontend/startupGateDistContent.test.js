/**
 * DIST-REBUILD-01 shipped-bundle contract.
 *
 * The gateway serves frontend/dist directly on the cabinet. Source-only tests
 * are not enough; this guard fails when the committed production bundle loses
 * the startup readiness gate.
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from '@jest/globals'

const __filename = fileURLToPath(import.meta.url)
const repoRoot = path.resolve(path.dirname(__filename), '..', '..')
const distRoot = path.join(repoRoot, 'frontend', 'dist')
const indexHtmlPath = path.join(distRoot, 'index.html')

function readRequiredTextFile(filePath) {
  if (!fs.existsSync(filePath)) {
    throw new Error(`Required shipped bundle file is missing: ${filePath}`)
  }
  return fs.readFileSync(filePath, 'utf8')
}

function getMainBundlePath() {
  const indexHtml = readRequiredTextFile(indexHtmlPath)
  const scriptMatch = indexHtml.match(/<script type="module" crossorigin src="([^"]*\/assets\/index-[^"]+\.js)"/)
  if (!scriptMatch) {
    throw new Error(`Could not find the main Vite bundle in ${indexHtmlPath}`)
  }
  const bundleHref = scriptMatch[1].replace(/^\//, '')
  return path.join(distRoot, bundleHref)
}

describe('DIST-REBUILD-01: shipped startup gate bundle', () => {
  it('contains the readiness-gate markers served by the cabinet gateway', () => {
    const mainBundle = readRequiredTextFile(getMainBundlePath())

    expect(mainBundle).toContain('/api/health')
    expect(mainBundle).toContain('Starting local services')
    expect(mainBundle).toContain('warming_up')
    expect(mainBundle).toContain('startup_warnings')
    expect(mainBundle).toContain('Startup warnings')
    expect(mainBundle).toContain('warmup_progress')
    expect(mainBundle).toContain('library')
    expect(mainBundle).toContain('Loading game library')
    expect(mainBundle).toContain('launchbox_index')
    expect(mainBundle).toContain('Gateway index')
    expect(mainBundle).toContain('Preloading assistant panels')
    expect(mainBundle).toContain('Panel chunks')
    expect(mainBundle).toContain('panel_prefetch_failed')
    expect(mainBundle).toContain('launchbox-lora')
  })
})
