import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const rootDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const wrapper = fs.readFileSync(path.join(rootDir, 'clean_for_clone.bat'), 'utf8')
const engine = fs.readFileSync(path.join(rootDir, 'scripts', 'factory_seal.py'), 'utf8')
const backendStartup = fs.readFileSync(path.join(rootDir, 'start_backend.ps1'), 'utf8')
const goldenPrep = fs.readFileSync(path.join(rootDir, 'scripts', 'prepare_golden_image.bat'), 'utf8')

describe('factory seal safety contract', () => {
  test('requires a ScoreKeeper-specific destructive-data confirmation', () => {
    expect(wrapper).toContain('[SCOREKEEPER WARNING]')
    expect(wrapper).toContain('scores.jsonl')
    expect(wrapper).toContain('tournaments')
    expect(wrapper).toContain('Type DELETE SCOREKEEPER')
    expect(wrapper).toContain('--scorekeeper-confirm "DELETE SCOREKEEPER"')
  })

  test('delegates all deletion to the guarded Python engine', () => {
    expect(wrapper).toContain('scripts\\factory_seal.py" seal')
    expect(wrapper).toContain('--source-root')
    expect(wrapper).toContain('--target-root')
    expect(wrapper).toContain('--report-dir')
    expect(wrapper).not.toMatch(/\brd\s+\/s\s+\/q\b/i)
    expect(wrapper).not.toMatch(/\bdel\s+\/f\s+\/q\b/i)
  })

  test('engine enforces marker, live-source refusal, rollback, and preservation hashes', () => {
    expect(engine).toContain('factory-seal-target.json')
    expect(engine).toContain('refusing equal or nested source/target roots')
    expect(engine).toContain('journal.rollback()')
    expect(engine).toContain('preserved asset changed during seal')
    expect(engine).toContain('dewey_library_index_v1.json')
    expect(engine).toContain('electron_runtime')
  })

  test('first boot installs only from the shipped offline wheelhouse', () => {
    expect(goldenPrep).toContain('factory_seal.py prepare-runtime')
    expect(goldenPrep).toContain('frontend\\node_modules\\electron\\dist\\electron.exe')
    expect(backendStartup).toContain('factory_seal.py") verify-runtime')
    expect(backendStartup).toContain('pip install --no-index --find-links')
    expect(backendStartup).not.toMatch(/pip install -r \$ReqFile/)
    expect(backendStartup).toContain('backend.log')
  })
})
