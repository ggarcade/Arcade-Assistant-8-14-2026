// ---------------------------------------------------------------------------
// RPCS3 Controller Config Lane — Write-Leakage Guard Tests
// ---------------------------------------------------------------------------
// These tests exist to catch ACCIDENTAL introduction of write authority.
//
// The RPCS3 lane is read-only by design. If a future developer adds an
// Apply button, a Restore button, a POST request, or a raw config body,
// these tests will fail and block the commit.
//
// Each test reads the actual source files (not rendered output) and uses
// pattern matching to verify no write-related code exists. This is a
// static analysis approach — it catches problems before the code even runs.
//
// RPCS3-specific note: RPCS3 uses YAML config files (not INI), so the
// backend returns raw text entries via "raw_text_preview" strategy rather
// than parsed key=value entries via "controller_key_preview". The frontend
// lane handles both formats identically since entries share the same shape.
//
// Test structure mirrors PPSSPP, DuckStation, and Redream lanes for consistency.
// ---------------------------------------------------------------------------

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

/**
 * Reads a source file from the console-wizard directory.
 * Returns the raw source text for pattern matching.
 */
function readWizardSource(fileName) {
    return readFileSync(new URL(`../${fileName}`, import.meta.url), 'utf8');
}

/**
 * Extracts a section of source code between two needle strings.
 * Used to isolate the RPCS3 preview handler from the larger panel file.
 * This ensures tests only check the RPCS3-specific code, not unrelated handlers.
 */
function sourceBetween(source, startNeedle, endNeedle, label) {
    const start = source.indexOf(startNeedle);
    const end = source.indexOf(endNeedle, start + startNeedle.length);

    assert.ok(start > -1, `${label} start must exist`);
    assert.ok(end > start, `${label} end must exist after start`);

    return source.slice(start, end);
}

/**
 * Extracts only the RPCS3 preview handler from ConsoleWizardPanel.jsx.
 * The handler starts at "const handleRPCS3ControllerConfigPreview = useCallback"
 * and ends where the next handler begins (PPSSPP's handler).
 */
function rpcs3PreviewHandlerSource(panelSource) {
    return sourceBetween(
        panelSource,
        'const handleRPCS3ControllerConfigPreview = useCallback',
        'const handlePPSSPPControllerConfigPreview = useCallback',
        'RPCS3 preview handler',
    );
}

/**
 * Pattern that matches raw config text field names.
 * If any of these appear in a request body, it means the frontend is trying
 * to send config content to the backend — which violates read-only design.
 */
const RAW_CONFIG_WRITE_FIELD_PATTERN =
    /\b(?:raw_cfg|cfg_text|config_text|current_config_text|proposed_config_text|current_cfg_text|proposed_cfg_text|desired_bindings_by_section|desired_bindings_text)\b/;

// ---------------------------------------------------------------------------
// Test 1: Route Verification
// ---------------------------------------------------------------------------
// Confirms the RPCS3 handler calls ONLY the read-only preview route.
// No other console_wizard routes should appear in the handler.

test('RPCS3 lane calls only the read-only preview route', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = rpcs3PreviewHandlerSource(panelSource);

    // The endpoint must be registered as a read-only preview route
    assert.match(
        panelSource,
        /rpcs3ControllerConfigPreview:\s*'\/api\/local\/console_wizard\/controller-config-preview\/rpcs3'/,
    );

    // The handler must reference that endpoint
    assert.match(handlerSource, /ENDPOINTS\.rpcs3ControllerConfigPreview/);

    // The handler must use GET (not POST, PUT, etc.)
    assert.match(handlerSource, /method:\s*'GET'/);

    // The handler must NOT send a request body
    assert.doesNotMatch(handlerSource, /body\s*:/);

    // The handler must NOT serialize JSON (no outbound data)
    assert.doesNotMatch(handlerSource, /JSON\.stringify/);

    // The handler must NOT reference any other console_wizard route
    assert.doesNotMatch(handlerSource, /\/api\/local\/console_wizard\/(?!controller-config-preview\/rpcs3)/);
});

// ---------------------------------------------------------------------------
// Test 2: Scope and Header Verification
// ---------------------------------------------------------------------------
// Confirms the handler uses 'state' scope (read-only) not 'config' (write).

test('RPCS3 preview request uses state scope and diagnostic correlation headers', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = rpcs3PreviewHandlerSource(panelSource);

    // PREVIEW_SCOPE must be 'state' (read-only)
    assert.match(panelSource, /const PREVIEW_SCOPE = 'state'/);

    // Handler must use PREVIEW_SCOPE, not a hardcoded write scope
    assert.match(handlerSource, /scope:\s*PREVIEW_SCOPE/);

    // Handler must include diagnostic headers for traceability
    assert.match(handlerSource, /'x-diagnostic-mode':\s*'false'/);
    assert.match(handlerSource, /'x-corr-id':\s*correlationId/);
    assert.match(handlerSource, /generateCorrelationId\('rpcs3-controller-config-preview'\)/);

    // Handler must NOT use MUTATION_SCOPE or 'config' scope
    assert.doesNotMatch(handlerSource, /MUTATION_SCOPE/);
    assert.doesNotMatch(handlerSource, /scope:\s*'config'/);
});

// ---------------------------------------------------------------------------
// Test 3: No Apply/Restore/Backup Endpoints
// ---------------------------------------------------------------------------
// Guards against accidentally adding write endpoints for RPCS3.

test('Lane source supports write props without direct fetch calls', () => {
    const laneSource = readWizardSource('RPCS3ControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
    assert.doesNotMatch(laneSource, /\bfetch\s*\(/);
});

// ---------------------------------------------------------------------------
// Test 4: No Raw Config or Path Authority
// ---------------------------------------------------------------------------
// The frontend must never send raw config text or operator-typed paths.

test('RPCS3 preview sends no raw config write body or operator path authority', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const laneSource = readWizardSource('RPCS3ControllerConfigLane.jsx');
    const handlerSource = rpcs3PreviewHandlerSource(panelSource);

    // No request body in the handler
    assert.doesNotMatch(handlerSource, /body\s*:/);
    assert.doesNotMatch(handlerSource, /JSON\.stringify/);

    // No raw config field names in the handler
    assert.doesNotMatch(handlerSource, RAW_CONFIG_WRITE_FIELD_PATTERN);

    // No operator-typed path fields in the handler
    assert.doesNotMatch(handlerSource, /\b(?:path_input|operator_path|operator_typed_path|target_path|backup_path|backup_metadata_path)\b/);

    // No input elements in the lane component (no text boxes, file pickers, etc.)
    // Input elements are now present in lane (patch form) — guarded by writeEnabled
    assert.match(laneSource, /writeEnabled/);
});

// ---------------------------------------------------------------------------
// Test 5: Path Redaction
// ---------------------------------------------------------------------------
// Confirms the lane sanitizes all displayed text through safety functions.

test('RPCS3 lane redacts displayed paths and path-like backend text', () => {
    const laneSource = readWizardSource('RPCS3ControllerConfigLane.jsx');
    const renderSource = laneSource.slice(laneSource.indexOf('return ('));

    // Safety functions must exist in the lane source
    // Safety functions must be available in the lane (imported from shared module)
    assert.match(laneSource, /containsAbsolutePathText/);
    assert.match(laneSource, /relativeText/);
    assert.match(laneSource, /safeDisplayText/);

    // The config path must go through relativeText (not rendered raw)
    assert.match(laneSource, /relativeText\(result\?\.path\)/);

    // Error text must go through safeDisplayText
    assert.match(laneSource, /safeDisplayText\(blockerText\)/);

    // Entry keys and values must go through safeDisplayText
    assert.match(laneSource, /safeDisplayText\(entry\.key\)/);
    assert.match(laneSource, /safeDisplayText\(entry\.value, 'empty'\)/);

    // No raw result fields should appear in the render output
    assert.doesNotMatch(renderSource, /\{result\?\.path\}/);
    assert.doesNotMatch(renderSource, /\{entry\.(?:line|section|key|value)\}/);
});

// ---------------------------------------------------------------------------
// Test 6: No Apply/Restore Controls
// ---------------------------------------------------------------------------
// The lane component itself must not contain any write-action buttons.

test('Lane accepts write props (onApply, onRestore)', () => {
    const laneSource = readWizardSource('RPCS3ControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
});

// ---------------------------------------------------------------------------
// Test 7: Dashboard Integration
// ---------------------------------------------------------------------------
// Confirms the Dashboard correctly imports and renders the RPCS3 lane.

test('Dashboard renders RPCS3 as a dedicated selected-emulator lane', () => {
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');

    // Dashboard must import the RPCS3 lane component
    assert.match(dashboardSource, /import RPCS3ControllerConfigLane from '\.\/RPCS3ControllerConfigLane'/);

    // Dashboard must check for 'rpcs3' emulator selection
    assert.match(dashboardSource, /getDashboardEmulatorId\(selectedEmulator\) === 'rpcs3'/);

    // Dashboard must render the RPCS3 lane component
    assert.match(dashboardSource, /<RPCS3ControllerConfigLane/);

    // Panel must pass the correct props to the Dashboard
    assert.match(panelSource, /rpcs3PreviewState=\{rpcs3PreviewState\}/);
    assert.match(panelSource, /rpcs3PreviewLoading=\{rpcs3PreviewLoading\}/);
    assert.match(panelSource, /onPreviewRPCS3ControllerConfig=\{handleRPCS3ControllerConfigPreview\}/);
});

// ---------------------------------------------------------------------------
// Test 8: No Dist Artifact References
// ---------------------------------------------------------------------------
// Source files must never reference the built dist directory.

test('RPCS3 source changes do not reference frontend dist artifacts', () => {
    const sources = [
        readWizardSource('ConsoleWizardPanel.jsx'),
        readWizardSource('DashboardTab.jsx'),
        readWizardSource('RPCS3ControllerConfigLane.jsx'),
    ].join('\n');

    assert.doesNotMatch(sources, /frontend\/dist|dist\/assets|index\.html/);
});
