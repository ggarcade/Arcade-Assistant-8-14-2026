const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')

const testDir = __dirname
const componentPath = path.resolve(testDir, '../components/StartupGate.jsx')
const mainPath = path.resolve(testDir, '../main.jsx')
const panelPrefetchPath = path.resolve(testDir, '../panelPrefetch.js')

function readSource(filePath) {
  return fs.readFileSync(filePath, 'utf8')
}

const contracts = [
  {
    name: 'polls the gateway health endpoint with the requested cadence',
    verify(componentSource) {
      assert.match(componentSource, /const HEALTH_ENDPOINT = '\/api\/health'/)
      assert.match(componentSource, /const POLL_INTERVAL_MS = 2000/)
      assert.match(componentSource, /const HEALTH_REQUEST_TIMEOUT_MS = 5000/)
      assert.match(componentSource, /window\.setInterval\(runHealthCheck, POLL_INTERVAL_MS\)/)
    },
  },
  {
    name: 'uses nested FastAPI readiness plus library readiness without blocking on Dewey index',
    verify(componentSource) {
      assert.match(componentSource, /const details = data\?\.fastapi\?\.details/)
      assert.match(componentSource, /const library = normalizeLibraryStatus\(details\?\.library\)/)
      assert.match(componentSource, /const gatewayIndex = normalizeGatewayLaunchboxIndex\(data\?\.services\?\.launchbox_index\)/)
      assert.match(componentSource, /const fastapiReady = details\?\.ready === true/)
      assert.match(componentSource, /const libraryReady = library\.loaded === true/)
      assert.match(componentSource, /the gateway LaunchBox index currently backs Dewey media lookup/)
      assert.match(componentSource, /if \(fastapiReady && libraryReady\)/)
      assert.doesNotMatch(componentSource, /fastapiReady && libraryReady && gatewayIndexReady/)
      assert.match(componentSource, /connected !== ready/)
      assert.doesNotMatch(componentSource, /!details && data\?\.fastapi\?\.connected === true/)
      assert.doesNotMatch(componentSource, /if \(details\?\.ready === true\)\s*\{\s*return \{ phase: 'ready' \}/)
      assert.doesNotMatch(componentSource, /127\.0\.0\.1:9999|10099/)
    },
  },
  {
    name: 'prefetches assistant panel chunks before opening the app',
    verify(componentSource, _mainSource, panelPrefetchSource) {
      assert.match(componentSource, /import \{ prefetchStartupPanelChunks \} from '\.\.\/panelPrefetch'/)
      assert.match(componentSource, /prefetchStartupPanelChunks\(\)/)
      assert.match(componentSource, /Preloading assistant panels\./)
      assert.match(componentSource, /panelChunksReady/)
      assert.match(componentSource, /Panel chunks: preloading/)
      assert.match(componentSource, /panel_prefetch_failed/)
      assert.match(componentSource, /gateState\.phase === 'ready' && panelChunksReady && !panelChunkError/)
      assert.match(panelPrefetchSource, /STARTUP_PANEL_CHUNKS/)
      assert.match(panelPrefetchSource, /import\('\.\/panels\/launchbox\/LaunchBoxPanel'\)/)
      assert.match(panelPrefetchSource, /import\('\.\/panels\/dewey\/DeweyPanel'\)/)
      assert.match(panelPrefetchSource, /import\('\.\/panels\/scorekeeper\/ScoreKeeperPanel'\)/)
    },
  },
  {
    name: 'does not show backend process lifetime while frontend panels are preloading',
    verify(componentSource) {
      assert.match(componentSource, /function getDisplayedElapsedSeconds\(localElapsedSeconds, gateState, effectiveGateState\)/)
      assert.match(componentSource, /gateState\.phase === 'ready' && effectiveGateState\.phase !== 'ready'/)
      assert.match(componentSource, /Showing backend process lifetime here creates fake/)
      assert.match(componentSource, /getDisplayedElapsedSeconds\(localElapsedSeconds, gateState, effectiveGateState\)/)
    },
  },
  {
    name: 'renders real warmup progress and library/index wait details',
    verify(componentSource) {
      assert.match(componentSource, /normalizeWarmupProgress/)
      assert.match(componentSource, /details\?\.warmup_progress/)
      assert.match(componentSource, /Loading game library\. This may take a few minutes on first boot\./)
      assert.match(componentSource, /Building local game search index\./)
      assert.match(componentSource, /formatLibraryStatus/)
      assert.match(componentSource, /Library: \$\{formatCount\(library\.gameCount\)\} games/)
      assert.match(componentSource, /Gateway index: building/)
    },
  },
  {
    name: 'surfaces startup errors and keeps failures visible',
    verify(componentSource) {
      assert.match(componentSource, /startup_error/)
      assert.match(componentSource, /The backend readiness check timed out after 5 seconds\./)
      assert.match(componentSource, /console\.warn\('\[StartupGate\] Startup readiness check failed\.'/)
      assert.match(componentSource, /role=\{isError \? 'alert' : 'status'\}/)
    },
  },
  {
    name: 'renders non-fatal startup warnings while the gate is visible',
    verify(componentSource) {
      assert.match(componentSource, /normalizeStartupWarnings/)
      assert.match(componentSource, /details\?\.startup_warnings/)
      assert.match(componentSource, /aria-label="Startup warnings"/)
      assert.match(componentSource, /Note: \{warning\}/)
    },
  },
  {
    name: 'cleans up polling and in-flight health checks',
    verify(componentSource) {
      assert.match(componentSource, /clearHealthInterval\(\)/)
      assert.match(componentSource, /window\.clearInterval/)
      assert.match(componentSource, /abortRef\.current\.abort\(\)/)
      assert.match(componentSource, /requestIdRef\.current \+= 1/)
    },
  },
  {
    name: 'preserves overlay mode while gating normal app routes',
    verify(componentSource) {
      assert.match(componentSource, /shouldBypassStartupGate/)
      assert.match(componentSource, /params\.get\('mode'\) === 'overlay'/)
      assert.match(componentSource, /if \(bypassGate \|\| \(gateState\.phase === 'ready' && panelChunksReady && !panelChunkError\)\)/)
    },
  },
  {
    name: 'wraps App with StartupGate in the React entrypoint',
    verify(_componentSource, mainSource) {
      assert.match(mainSource, /import StartupGate from '\.\/components\/StartupGate'/)
      assert.match(mainSource, /<StartupGate>\s*<App \/>\s*<\/StartupGate>/s)
    },
  },
]

function runStartupGateSourceContracts() {
  const componentSource = readSource(componentPath)
  const mainSource = readSource(mainPath)
  const panelPrefetchSource = readSource(panelPrefetchPath)
  for (const contract of contracts) {
    contract.verify(componentSource, mainSource, panelPrefetchSource)
  }
}

const describeFn = globalThis.describe
const testFn = globalThis.test || globalThis.it

if (describeFn && testFn) {
  describeFn('StartupGate source contract', () => {
    for (const contract of contracts) {
      testFn(contract.name, () => {
        const componentSource = readSource(componentPath)
        const mainSource = readSource(mainPath)
        const panelPrefetchSource = readSource(panelPrefetchPath)
        contract.verify(componentSource, mainSource, panelPrefetchSource)
      })
    }
  })
} else {
  // WHY: this order has no configured frontend test runner, so the file can still document the contract.
  runStartupGateSourceContracts()
  console.log('StartupGate source contracts passed')
}

module.exports = { runStartupGateSourceContracts }
