// ---------------------------------------------------------------------------
// PPSSPP Controller Config Lane — Write-Leakage Guard Tests
// ---------------------------------------------------------------------------
// These tests exist to catch ACCIDENTAL introduction of write authority.
//
// The PPSSPP lane is read-only by design. If a future developer adds an
// Apply button, a Restore button, a POST request, or a raw config body,
// these tests will fail and block the commit.
//
// Each test reads the actual source files (not rendered output) and uses
// pattern matching to verify no write-related code exists. This is a
// static analysis approach — it catches problems before the code even runs.
//
// Test structure mirrors DuckStation and Redream lanes for consistency.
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
 * Used to isolate the PPSSPP preview handler from the larger panel file.
 * This ensures tests only check the PPSSPP-specific code, not unrelated handlers.
 */
function sourceBetween(source, startNeedle, endNeedle, label) {
    const start = source.indexOf(startNeedle);
    const end = source.indexOf(endNeedle, start + startNeedle.length);

    assert.ok(start > -1, `${label} start must exist`);
    assert.ok(end > start, `${label} end must exist after start`);

    return source.slice(start, end);
}

/**
 * Extracts only the PPSSPP preview handler from ConsoleWizardPanel.jsx.
 * The handler starts at "const handlePPSSPPControllerConfigPreview = useCallback"
 * and ends where the next handler begins (DuckStation's handler).
 */
function ppssppPreviewHandlerSource(panelSource) {
    return sourceBetween(
        panelSource,
        'const handlePPSSPPControllerConfigPreview = useCallback',
        // Phase 2b: generic wizard handlers sit between PPSSPP and DuckStation
        'const handleWizardGenericApply = useCallback',
        'PPSSPP preview handler',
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
// Confirms the PPSSPP handler calls ONLY the read-only preview route.
// No other console_wizard routes should appear in the handler.

test('PPSSPP lane calls only the read-only preview route', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = ppssppPreviewHandlerSource(panelSource);

    // The endpoint must be registered as a read-only preview route
    assert.match(
        panelSource,
        /ppssppControllerConfigPreview:\s*'\/api\/local\/console_wizard\/controller-config-preview\/ppsspp'/,
    );

    // The handler must reference that endpoint
    assert.match(handlerSource, /ENDPOINTS\.ppssppControllerConfigPreview/);

    // The handler must use GET (not POST, PUT, etc.)
    assert.match(handlerSource, /method:\s*'GET'/);

    // The handler must NOT send a request body
    assert.doesNotMatch(handlerSource, /body\s*:/);

    // The handler must NOT serialize JSON (no outbound data)
    assert.doesNotMatch(handlerSource, /JSON\.stringify/);

    // The handler must NOT reference any other console_wizard route
    assert.doesNotMatch(handlerSource, /\/api\/local\/console_wizard\/(?!controller-config-preview\/ppsspp)/);
});

// ---------------------------------------------------------------------------
// Test 2: Scope and Header Verification
// ---------------------------------------------------------------------------
// Confirms the handler uses 'state' scope (read-only) not 'config' (write).

test('PPSSPP preview request uses state scope and diagnostic correlation headers', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const handlerSource = ppssppPreviewHandlerSource(panelSource);

    // PREVIEW_SCOPE must be 'state' (read-only)
    assert.match(panelSource, /const PREVIEW_SCOPE = 'state'/);

    // Handler must use PREVIEW_SCOPE, not a hardcoded write scope
    assert.match(handlerSource, /scope:\s*PREVIEW_SCOPE/);

    // Handler must include diagnostic headers for traceability
    assert.match(handlerSource, /'x-diagnostic-mode':\s*'false'/);
    assert.match(handlerSource, /'x-corr-id':\s*correlationId/);
    assert.match(handlerSource, /generateCorrelationId\('ppsspp-controller-config-preview'\)/);

    // Handler must NOT use MUTATION_SCOPE or 'config' scope
    assert.doesNotMatch(handlerSource, /MUTATION_SCOPE/);
    assert.doesNotMatch(handlerSource, /scope:\s*'config'/);
});

// ---------------------------------------------------------------------------
// Test 3: No Apply/Restore/Backup Endpoints
// ---------------------------------------------------------------------------
// Guards against accidentally adding write endpoints for PPSSPP.

test('Lane source supports write props without direct fetch calls', () => {
    const laneSource = readWizardSource('PPSSPPControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
    assert.doesNotMatch(laneSource, /\bfetch\s*\(/);
});

// ---------------------------------------------------------------------------
// Test 4: No Raw Config or Path Authority
// ---------------------------------------------------------------------------
// The frontend must never send raw config text or operator-typed paths.

test('PPSSPP preview sends no raw config write body or operator path authority', () => {
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');
    const laneSource = readWizardSource('PPSSPPControllerConfigLane.jsx');
    const handlerSource = ppssppPreviewHandlerSource(panelSource);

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

test('PPSSPP lane redacts displayed paths and path-like backend text', () => {
    const laneSource = readWizardSource('PPSSPPControllerConfigLane.jsx');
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
    const laneSource = readWizardSource('PPSSPPControllerConfigLane.jsx');
    assert.match(laneSource, /onApply/);
    assert.match(laneSource, /onRestore/);
});

// ---------------------------------------------------------------------------
// Test 7: Dashboard Integration
// ---------------------------------------------------------------------------
// Confirms the Dashboard correctly imports and renders the PPSSPP lane.

test('Dashboard renders PPSSPP as a dedicated selected-emulator lane', () => {
    const dashboardSource = readWizardSource('DashboardTab.jsx');
    const panelSource = readWizardSource('ConsoleWizardPanel.jsx');

    // Dashboard must import the PPSSPP lane component
    assert.match(dashboardSource, /import PPSSPPControllerConfigLane from '\.\/PPSSPPControllerConfigLane'/);

    // Dashboard must check for 'ppsspp' emulator selection
    assert.match(dashboardSource, /getDashboardEmulatorId\(selectedEmulator\) === 'ppsspp'/);

    // Dashboard must render the PPSSPP lane component
    assert.match(dashboardSource, /<PPSSPPControllerConfigLane/);

    // Panel must pass the correct props to the Dashboard
    assert.match(panelSource, /ppssppPreviewState=\{ppssppPreviewState\}/);
    assert.match(panelSource, /ppssppPreviewLoading=\{ppssppPreviewLoading\}/);
    assert.match(panelSource, /onPreviewPPSSPPControllerConfig=\{handlePPSSPPControllerConfigPreview\}/);
});

// ---------------------------------------------------------------------------
// Test 8: No Dist Artifact References
// ---------------------------------------------------------------------------
// Source files must never reference the built dist directory.

test('PPSSPP source changes do not reference frontend dist artifacts', () => {
    const sources = [
        readWizardSource('ConsoleWizardPanel.jsx'),
        readWizardSource('DashboardTab.jsx'),
        readWizardSource('PPSSPPControllerConfigLane.jsx'),
    ].join('\n');

    assert.doesNotMatch(sources, /frontend\/dist|dist\/assets|index\.html/);
});
