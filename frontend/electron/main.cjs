/**
 * Dewey HUD - Electron Overlay for Arcade Assistant
 *
 * Creates a frameless, transparent, always-on-top overlay window.
 * - Backslash (\): Toggle visibility (global shortcut path)
 * - Ctrl+\: Quit the overlay
 * - Backend hotkey bridge fallback: /ws/hotkey events can also toggle the HUD
 *
 * Golden-image note: start-aa.bat launches or reuses this sidecar.
 * The backend hotkey bridge remains a fallback path if the sidecar is not live.
 */

const fs = require('fs');
const path = require('path');
const { app, BrowserWindow, dialog, globalShortcut, screen, session } = require('electron');
const WebSocket = require('ws');

const gotSingleInstanceLock = app.requestSingleInstanceLock();
if (!gotSingleInstanceLock) {
    try { console.log('[Dewey] Overlay already running; exiting duplicate process'); } catch { }
    app.quit();
    process.exit(0);
}

// ============================================================================
// CONFIGURATION
// ============================================================================

const GATEWAY_URL = 'http://127.0.0.1:8787/assistants?agent=dewey&mode=overlay';
// WHY(LORA-ELECTRON-1): the persistent window hosts ALL 9 Arcade Assistant
// panels via the persona chooser — not just LoRa. The constant name is a legacy
// artifact from the original single-panel design. Bare /assistants renders the
// chooser grid; ?agent=launchbox would skip straight to LoRa and hide the
// other 8 panels (regression flagged by Greg on 2026-06-16).
const LORA_URL = 'http://127.0.0.1:8787/assistants';
const WINDOW_WIDTH = 420;
const WINDOW_HEIGHT = 700;
const WINDOW_OPACITY = 0.95;
const MARGIN_RIGHT = 24;
const MARGIN_BOTTOM = 48;
const MIN_TOGGLE_INTERVAL_MS = 120;
const CROSS_SOURCE_DUPLICATE_MS = 400;
const WS_PING_INTERVAL_MS = 15000;
const OVERLAY_CMD_PARAM = '__overlay_cmd';
const DEWEY_SUMMON_ACCELERATOR = '\\';
const DEWEY_QUIT_ACCELERATOR = 'Ctrl+\\';
const SHELL_LOAD_RETRY_MS = 3000;
const SHELL_LOAD_MAX_FAILURES = 10;

const REPO_ROOT = path.resolve(__dirname, '..', '..');
const IDENTITY_ROOT = process.env.AA_IDENTITY_ROOT || REPO_ROOT;
const SHELL_MARKER_DIR = path.join(IDENTITY_ROOT, '.aa');
const SHELL_READY_MARKER = path.join(SHELL_MARKER_DIR, 'electron-shell-ready.json');
const SHELL_FAILED_MARKER = path.join(SHELL_MARKER_DIR, 'electron-shell-failed.json');

function writeShellMarker(markerPath, payload) {
    const marker = {
        ...payload,
        pid: process.pid,
        timestamp: new Date().toISOString(),
    };
    try {
        fs.mkdirSync(SHELL_MARKER_DIR, { recursive: true });
        fs.writeFileSync(markerPath, `${JSON.stringify(marker, null, 2)}\n`, 'utf8');
    } catch (error) {
        console.error(`[AA] Failed to write Electron shell marker ${markerPath}:`, error);
    }
}

function removeShellMarker(markerPath) {
    try {
        fs.rmSync(markerPath, { force: true });
    } catch (error) {
        console.error(`[AA] Failed to clear Electron shell marker ${markerPath}:`, error);
    }
}

// ============================================================================
// STATE
// ============================================================================

const windows = {
    dewey: {
        win: null,
        // WHY(OVERLAY-1): was `true` — the toggle at toggleHud() reads this first.
        // If the window is born hidden (show:false) but isVisible says true, the first
        // backslash press takes the HIDE branch and does nothing visible. The second
        // press would finally show. Setting this to false makes the first press enter
        // the SHOW branch correctly. Triple-confirmed: Claude, Codex, Antigravity.
        isVisible: false,
        isExpanded: false,
        lastToggleAt: 0,
        pendingShowTimer: null,
    },
    lora: {
        win: null,
        isVisible: false,
        isExpanded: false,
        lastToggleAt: 0,
        pendingShowTimer: null,
        pendingLoadRetryTimer: null,
    },
};
let lastGlobalShortcutAt = 0;
let lastBackendWsAt = 0;
let hotkeyWs = null;
let hotkeyReconnectTimer = null;
let hotkeyReconnectDelay = 2000;
let hotkeyPingTimer = null;

// ============================================================================
// WINDOW HELPERS
// ============================================================================

function getTargetDisplay() {
    try {
        const cursorPoint = screen.getCursorScreenPoint();
        return screen.getDisplayNearestPoint(cursorPoint) || screen.getPrimaryDisplay();
    } catch {
        return screen.getPrimaryDisplay();
    }
}

function getWorkArea() {
    return getTargetDisplay().workArea;
}

function getCompactBounds() {
    const area = getWorkArea();
    return {
        x: area.x + area.width - WINDOW_WIDTH - MARGIN_RIGHT,
        y: area.y + area.height - WINDOW_HEIGHT - MARGIN_BOTTOM,
        width: WINDOW_WIDTH,
        height: WINDOW_HEIGHT,
    };
}

function getLoraDisplay() {
    try {
        const rawDisplayIndex = (process.env.AA_LORA_DISPLAY || '0').trim();
        const hasExplicitOverride = Boolean(process.env.AA_LORA_DISPLAY);
        const displayIndex = /^\d+$/.test(rawDisplayIndex) ? Number(rawDisplayIndex) : NaN;
        const displays = screen.getAllDisplays();
        const requestedDisplay = Number.isInteger(displayIndex) ? displays[displayIndex] : null;

        if (requestedDisplay) {
            return requestedDisplay;
        }

        if (hasExplicitOverride) {
            console.warn(`[LoRa] Invalid AA_LORA_DISPLAY="${process.env.AA_LORA_DISPLAY}"; using primary display.`);
        }
        return screen.getPrimaryDisplay();
    } catch (error) {
        console.warn('[LoRa] Display lookup failed; using primary display.', error);
        return screen.getPrimaryDisplay();
    }
}

function applyLoraBounds() {
    const state = windows.lora;
    if (!state.win || state.win.isDestroyed()) return;
    const area = getLoraDisplay().workArea;
    state.win.setBounds({ x: area.x, y: area.y, width: area.width, height: area.height }, true);
    state.isExpanded = true;
}

function applyCompactBounds() {
    const state = windows.dewey;
    if (!state.win || state.win.isDestroyed()) return;
    const bounds = getCompactBounds();
    state.win.setBounds(bounds, true);
    state.win.setResizable(false);
    state.isExpanded = false;
}

function applyExpandedBounds() {
    const state = windows.dewey;
    if (!state.win || state.win.isDestroyed()) return;
    const area = getWorkArea();
    state.win.setBounds({ x: area.x, y: area.y, width: area.width, height: area.height }, true);
    state.win.setResizable(true);
    state.isExpanded = true;
}

function forceRevealWindow() {
    const state = windows.dewey;
    if (!state.win || state.win.isDestroyed()) return;
    try {
        state.win.setAlwaysOnTop(true, 'screen-saver');
        state.win.show();
        if (typeof state.win.moveTop === 'function') state.win.moveTop();
        // WHY(PAUSE-1): taking focus from the game window triggers native
        // pause-on-focus-loss in emulators that support it. The previous
        // no-focus choice avoided stealing game input; for the pause wave,
        // focus is the feature trigger, and SUMMON-2 cleared backslash from
        // emulator bindings so the focus steal has no summon-key side effect.
        state.win.focus();
    } catch (error) {
        try { console.warn('[Dewey] forceRevealWindow failed:', error); } catch { }
    }
}

function resetToCompactDeweyShell() {
    const state = windows.dewey;
    if (state.pendingShowTimer) {
        clearTimeout(state.pendingShowTimer);
        state.pendingShowTimer = null;
    }
    applyCompactBounds();
    setTimeout(() => {
        if (state.win && !state.win.isDestroyed()) {
            state.win.loadURL(GATEWAY_URL);
        }
    }, 50);
}

// ============================================================================
// WINDOW CREATION
// ============================================================================

function createWindow() {
    const state = windows.dewey;
    const bounds = getCompactBounds();

    state.win = new BrowserWindow({
        width: bounds.width,
        height: bounds.height,
        x: bounds.x,
        y: bounds.y,
        frame: false,
        transparent: true,
        alwaysOnTop: true,
        skipTaskbar: true,
        resizable: false,
        hasShadow: false,
        opacity: WINDOW_OPACITY,
        // WHY(OVERLAY-1): Electron defaults show to true when omitted.
        // The overlay was born visible on every boot — Greg's 2026-06-12
        // field report confirmed it. Log evidence: "HUD overlay created"
        // followed by "HUD hidden (overlay_close_button)" with NO "HUD shown"
        // in between. The window was never summoned — it was born visible.
        show: false,
        webPreferences: {
            nodeIntegration: false,
            contextIsolation: true,
            // WHY(DEWEY-9 R1): hidden-renderer throttling made F9 reveal lag under game-frontend GPU load.
            backgroundThrottling: false,
        },
    });

    // Float above fullscreen apps when possible.
    state.win.setAlwaysOnTop(true, 'screen-saver');
    // Keep visible across workspaces/fullscreen contexts.
    state.win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });

    // WHY(OVERLAY-1): born hidden, born click-through. Without this, the
    // transparent overlay rectangle (420x700 bottom-right) intercepts mouse
    // clicks over BigBox menus even though the user never summoned Dewey.
    // The show branch at toggleHud() sets this back to false on reveal.
    state.win.setIgnoreMouseEvents(true);

    // Load Gateway in overlay mode — renderer hydrates while hidden so the
    // first summon reveal is fast (backgroundThrottling:false keeps it warm).
    state.win.loadURL(GATEWAY_URL);

    // Suppress navigation errors (Gateway not running yet).
    state.win.webContents.on('did-fail-load', (event, errorCode, errorDescription) => {
        try { console.log(`[Dewey] Load failed: ${errorDescription} - retrying in 3s...`); } catch { }
        setTimeout(() => {
            if (state.win && !state.win.isDestroyed()) {
                state.win.loadURL(GATEWAY_URL);
            }
        }, 3000);
    });

    state.win.webContents.on('will-navigate', (event, targetUrl) => {
        if (handleOverlayCommand(targetUrl)) {
            event.preventDefault();
        }
    });

    state.win.webContents.setWindowOpenHandler(({ url }) => {
        if (handleOverlayCommand(url)) {
            return { action: 'deny' };
        }
        return { action: 'allow' };
    });

    state.win.on('closed', () => {
        state.win = null;
        state.isVisible = false;
        state.isExpanded = false;
    });

    try { console.log('[Dewey] HUD overlay created - \\ to toggle, Ctrl+\\ to quit'); } catch { }
}

function createLoraWindow() {
    const state = windows.lora;
    if (state.win && !state.win.isDestroyed()) return;

    const area = getLoraDisplay().workArea;
    let didShowInitialLoad = false;
    let shellLoadFailures = 0;
    let lastMainFrameLoadFailed = false;

    state.isVisible = false;
    state.isExpanded = true;
    state.win = new BrowserWindow({
        width: area.width,
        height: area.height,
        x: area.x,
        y: area.y,
        frame: true,
        transparent: false,
        alwaysOnTop: false,
        skipTaskbar: false,
        resizable: true,
        hasShadow: true,
        opacity: 1.0,
        // WHY(LORA-ELECTRON-1): LoRa should appear only after the first
        // successful app load, so startup shows one native window instead of
        // a blank white Electron surface while the gateway warms.
        show: false,
        webPreferences: {
            nodeIntegration: false,
            contextIsolation: true,
            // LoRa stays warm while hidden or covered by games; the old browser
            // tab paid a cold React boot cost on every startup.
            backgroundThrottling: false,
        },
    });

    state.win.loadURL(LORA_URL);

    state.win.webContents.on('did-finish-load', () => {
        // WHY(STARTUP-READY-2): Chromium fires did-finish-load for its internal
        // error document right after a main-frame did-fail-load. Counting that
        // as success showed a blank white shell (and reset the retry counter)
        // while the gateway was still binding port 8787. Only a genuine app
        // load may show the window and write the ready marker.
        const loadedUrl = (state.win && !state.win.isDestroyed())
            ? state.win.webContents.getURL()
            : '';
        if (lastMainFrameLoadFailed || loadedUrl.startsWith('chrome-error://')) return;
        if (didShowInitialLoad) return;
        didShowInitialLoad = true;
        shellLoadFailures = 0;
        if (!state.win || state.win.isDestroyed()) return;
        applyLoraBounds();
        state.win.show();
        state.isVisible = true;
        removeShellMarker(SHELL_FAILED_MARKER);
        writeShellMarker(SHELL_READY_MARKER, {
            status: 'ready',
            window: 'arcade-assistant-shell',
            url: LORA_URL,
        });
        try { console.log('[LoRa] Window shown after first successful load'); } catch { }
    });

    state.win.webContents.on('did-fail-load', (event, errorCode, errorDescription, validatedURL, isMainFrame) => {
        if (isMainFrame === false) return;
        lastMainFrameLoadFailed = true;
        shellLoadFailures += 1;
        const failureContext = {
            status: 'failed',
            window: 'arcade-assistant-shell',
            url: validatedURL || LORA_URL,
            errorCode,
            errorDescription,
            attempts: shellLoadFailures,
            maxAttempts: SHELL_LOAD_MAX_FAILURES,
        };
        if (shellLoadFailures >= SHELL_LOAD_MAX_FAILURES) {
            // WHY(STARTUP-READY-1): an infinite hidden retry made the launcher
            // print "running" while operators saw no window. Cap retries and
            // write a failure marker the batch launcher can prove and display.
            console.error(`[AA] Arcade Assistant shell failed to load after ${shellLoadFailures} attempts: ${errorDescription} (${errorCode})`);
            removeShellMarker(SHELL_READY_MARKER);
            writeShellMarker(SHELL_FAILED_MARKER, failureContext);
            dialog.showErrorBox(
                'Arcade Assistant startup failed',
                `The Arcade Assistant shell could not load ${failureContext.url} after ${shellLoadFailures} attempts.\n\n${errorDescription} (${errorCode})`
            );
            app.exit(1);
            return;
        }
        try { console.log(`[LoRa] Load failed: ${errorDescription} - retrying in ${SHELL_LOAD_RETRY_MS / 1000}s (${shellLoadFailures}/${SHELL_LOAD_MAX_FAILURES})...`); } catch { }
        if (state.pendingLoadRetryTimer) {
            clearTimeout(state.pendingLoadRetryTimer);
        }
        state.pendingLoadRetryTimer = setTimeout(() => {
            state.pendingLoadRetryTimer = null;
            if (state.win && !state.win.isDestroyed()) {
                lastMainFrameLoadFailed = false;
                state.win.loadURL(LORA_URL);
            }
            }, 3000);
    });

    state.win.on('closed', () => {
        if (state.pendingLoadRetryTimer) {
            clearTimeout(state.pendingLoadRetryTimer);
            state.pendingLoadRetryTimer = null;
        }
        didShowInitialLoad = false;
        state.win = null;
        state.isVisible = false;
        state.isExpanded = false;
        // WHY(LORA-ELECTRON-RELAUNCH R2): window-all-closed never fires while
        // the hidden Dewey overlay window still exists, so closing the main
        // window used to strand a headless process (2026-07-19 incident).
        // Keep running only when the operator is actively using the overlay.
        if (!windows.dewey.isVisible) {
            try { console.log('[AA] Main window closed with overlay hidden - quitting app'); } catch { }
            app.quit();
        }
    });

    try { console.log('[AA] Persistent Arcade Assistant window created (all 9 panels)'); } catch { }
}

function registerLoraDisplayListeners() {
    screen.on('display-metrics-changed', applyLoraBounds);
    screen.on('display-added', applyLoraBounds);
    screen.on('display-removed', applyLoraBounds);
}

function getHotkeyWsUrl() {
    if (process.env.DEWEY_HOTKEY_WS_URL) {
        return process.env.DEWEY_HOTKEY_WS_URL;
    }
    const parsed = new URL(GATEWAY_URL);
    const wsProto = parsed.protocol === 'https:' ? 'wss:' : 'ws:';
    // Gateway /ws/hotkey now rejects anonymous connections (close code 4401).
    // Identify this sidecar so the hotkey bridge accepts the socket and
    // forwards backend hotkey_pressed events for backslash summon.
    const deviceId =
        (process.env.AA_DEVICE_ID || '').trim() || 'dewey-overlay';
    const params = new URLSearchParams({
        device: deviceId,
        panel: 'dewey_overlay'
    });
    return `${wsProto}//${parsed.host}/ws/hotkey?${params.toString()}`;
}

function getToggleSourceKind(source) {
    if ((source || '').startsWith('global_shortcut:')) return 'global_shortcut';
    if ((source || '').startsWith('backend_ws:')) return 'backend_ws';
    if (source === 'overlay_close_button') return 'overlay_close_button';
    return 'other';
}

function toggleHud(source) {
    const state = windows.dewey;
    if (!state.win || state.win.isDestroyed()) return;

    const now = Date.now();
    const sourceKind = getToggleSourceKind(source);

    if (now - state.lastToggleAt < MIN_TOGGLE_INTERVAL_MS) {
        try { console.log('[Dewey] Toggle ignored (min-interval) source=' + source); } catch { }
        return;
    }

    // Prefer Electron's local shortcut path when it fires; the backend WS
    // event is usually an echo of the same physical summon press.
    if (
        sourceKind === 'backend_ws' &&
        now - lastGlobalShortcutAt < CROSS_SOURCE_DUPLICATE_MS
    ) {
        try { console.log('[Dewey] Toggle ignored (duplicate backend echo) source=' + source); } catch { }
        return;
    }

    // Keep the reverse guard in case event ordering flips under load.
    if (
        sourceKind === 'global_shortcut' &&
        now - lastBackendWsAt < CROSS_SOURCE_DUPLICATE_MS
    ) {
        try { console.log('[Dewey] Toggle ignored (duplicate global echo) source=' + source); } catch { }
        return;
    }

    state.lastToggleAt = now;
    if (sourceKind === 'global_shortcut') lastGlobalShortcutAt = now;
    if (sourceKind === 'backend_ws') lastBackendWsAt = now;

    if (state.isVisible) {
        state.win.setIgnoreMouseEvents(true);
        state.win.hide();
        state.isVisible = false;
        try {
            const detail = JSON.stringify({ source, hiddenAt: now });
            state.win.webContents.executeJavaScript(
                `window.dispatchEvent(new CustomEvent('aa:overlay-hidden', { detail: ${detail} }))`,
                true
            ).catch((error) => {
                console.warn('[Dewey] Overlay hidden event dispatch failed:', error);
            });
        } catch (error) {
            console.warn('[Dewey] Overlay hidden diagnostics failed:', error);
        }
        // WHY(DEWEY-9 R1): reset expanded handoffs while hidden so the next summon reveal paints a warm Dewey shell.
        if (state.isExpanded) {
            resetToCompactDeweyShell();
        }
        try { console.log('[Dewey] HUD hidden (source=' + source + ', wasExpanded=' + state.isExpanded + ')'); } catch { }
        // WHY(LORA-ELECTRON-RELAUNCH R2): with the main window gone, hiding
        // the overlay leaves nothing user-facing - quit instead of lingering
        // as a headless process a relaunch would have to rescue.
        if (!windows.lora.win || windows.lora.win.isDestroyed()) {
            try { console.log('[AA] Overlay hidden with no main window - quitting app'); } catch { }
            app.quit();
        }
    } else {
        const revealStartedAt = Date.now();
        state.win.setIgnoreMouseEvents(false);
        state.win.setOpacity(WINDOW_OPACITY);
        applyCompactBounds();
        state.pendingShowTimer = setTimeout(() => {
            state.pendingShowTimer = null;
            if (!state.win || state.win.isDestroyed()) return;
            forceRevealWindow();
            state.isVisible = true;
            try {
                const detail = JSON.stringify({ source, revealStartedAt });
                state.win.webContents.executeJavaScript(
                    `window.dispatchEvent(new CustomEvent('aa:overlay-revealed', { detail: ${detail} }))`,
                    true
                ).catch((error) => {
                    console.warn('[Dewey] Overlay reveal event dispatch failed:', error);
                });
                console.log('[Dewey] HUD shown (source=' + source + ', revealWindowMs=' + (Date.now() - revealStartedAt) + ')');
            } catch (error) {
                console.warn('[Dewey] Overlay reveal diagnostics failed:', error);
            }
        }, 50);
    }
}

function handleOverlayCommand(targetUrl) {
    const state = windows.dewey;
    let parsed = null;
    try {
        parsed = new URL(targetUrl);
    } catch {
        return false;
    }

    const cmd = (parsed.searchParams.get(OVERLAY_CMD_PARAM) || '').toLowerCase();
    if (!cmd) {
        return false;
    }

    if (cmd === 'hide') {
        if (state.isVisible) {
            toggleHud('overlay_close_button');
        }
        // Return to compact Dewey shell for next reveal.
        resetToCompactDeweyShell();
        return true;
    }

    if (cmd === 'expand') {
        const target = parsed.searchParams.get('target') || '/assistants';
        const targetUrlExpanded = new URL(target, `${parsed.protocol}//${parsed.host}`).toString();

        applyExpandedBounds();
        if (state.win && !state.win.isDestroyed()) {
            state.win.setOpacity(WINDOW_OPACITY);
            state.win.setIgnoreMouseEvents(false);
            state.win.loadURL(targetUrlExpanded);
            if (typeof state.win.moveTop === 'function') state.win.moveTop();
            state.win.focus();
            state.isVisible = true;
            try { console.log(`[Dewey] Expanded window handoff -> ${targetUrlExpanded}`); } catch { }
        }
        return true;
    }

    if (cmd === 'quit') {
        app.quit();
        return true;
    }

    return false;
}

function scheduleHotkeyReconnect() {
    if (hotkeyReconnectTimer) return;
    hotkeyReconnectTimer = setTimeout(() => {
        hotkeyReconnectTimer = null;
        connectHotkeyBridge();
    }, hotkeyReconnectDelay);
    // Exponential backoff: 2s -> 4s -> 8s -> 16s -> 30s cap
    hotkeyReconnectDelay = Math.min(hotkeyReconnectDelay * 2, 30000);
}

function connectHotkeyBridge() {
    const wsUrl = getHotkeyWsUrl();
    try {
        hotkeyWs = new WebSocket(wsUrl);
    } catch (err) {
        try { console.error(`[Dewey] Hotkey WS connect failed (${wsUrl}): ${err.message}`); } catch { }
        scheduleHotkeyReconnect();
        return;
    }

    hotkeyWs.on('open', () => {
        try { console.log(`[Dewey] Hotkey WS connected: ${wsUrl}`); } catch { }
        // Reset backoff on successful connection
        hotkeyReconnectDelay = 2000;
        // Start heartbeat to detect dead connections
        if (hotkeyPingTimer) clearInterval(hotkeyPingTimer);
        hotkeyPingTimer = setInterval(() => {
            if (hotkeyWs && hotkeyWs.readyState === WebSocket.OPEN) {
                try { hotkeyWs.send(JSON.stringify({ type: 'ping' })); } catch { }
            }
        }, WS_PING_INTERVAL_MS);
    });

    hotkeyWs.on('message', (raw) => {
        let msg = null;
        try {
            msg = JSON.parse(raw.toString());
        } catch {
            return;
        }
        if (msg?.type === 'hotkey_pressed') {
            toggleHud(`backend_ws:${msg.key || 'unknown'}`);
        }
    });

    hotkeyWs.on('close', () => {
        try { console.log('[Dewey] Hotkey WS closed'); } catch { }
        if (hotkeyPingTimer) { clearInterval(hotkeyPingTimer); hotkeyPingTimer = null; }
        scheduleHotkeyReconnect();
    });

    hotkeyWs.on('error', (err) => {
        try { console.error(`[Dewey] Hotkey WS error: ${err.message}`); } catch { }
    });
}

// ============================================================================
// HOTKEYS
// ============================================================================

function registerShortcuts() {
    const summonRegistered = globalShortcut.register(DEWEY_SUMMON_ACCELERATOR, () => {
        toggleHud(`global_shortcut:${DEWEY_SUMMON_ACCELERATOR}`);
    });

    logShortcutRegistrationVerdict(
        DEWEY_SUMMON_ACCELERATOR,
        summonRegistered,
        'summon',
        'Backend-WS hotkey path remains available if the Electron accelerator is not live.'
    );

    const quitRegistered = globalShortcut.register(DEWEY_QUIT_ACCELERATOR, () => {
        try { console.log('[Dewey] Ctrl+\\ - quitting overlay'); } catch { }
        app.quit();
    });

    logShortcutRegistrationVerdict(DEWEY_QUIT_ACCELERATOR, quitRegistered, 'quit', '');
}

function logShortcutRegistrationVerdict(accelerator, registerReturned, purpose, fallbackNote) {
    let isRegistered = false;
    try {
        isRegistered = globalShortcut.isRegistered(accelerator);
    } catch (error) {
        try { console.error(`[Dewey] ${purpose} global shortcut self-check failed for ${accelerator}: ${error.message}`); } catch { }
    }

    // WHY(SUMMON-2 R1): node --check cannot prove Electron accelerator registration on every keyboard layout.
    // If the local backslash accelerator fails, the backend-WS path still summons and cross-source dedup stays key-agnostic.
    const live = Boolean(registerReturned && isRegistered);
    const message = `[Dewey] ${purpose} global shortcut ${accelerator} ${live ? 'LIVE' : 'NOT LIVE'} ` +
        `(registerReturned=${Boolean(registerReturned)}, isRegistered=${Boolean(isRegistered)})` +
        (fallbackNote ? ` ${fallbackNote}` : '');
        try {
            if (live) {
                console.log(message);
            } else {
                console.error(message);
            }
        } catch { }
}

// ============================================================================
// APP LIFECYCLE
// ============================================================================

app.on('second-instance', () => {
    const loraState = windows.lora;
    if (loraState.win && !loraState.win.isDestroyed()) {
        if (!loraState.isVisible) {
            // WHY(LORA-ELECTRON-1): the window reveals itself only after its
            // first successful load; showing it early paints a blank shell.
            try { console.log('[AA] Duplicate launch while main window is still loading - it will show when ready'); } catch { }
            return;
        }
        // WHY(LORA-ELECTRON-RELAUNCH): users relaunch the cabinet app to bring
        // the main Arcade Assistant window back. The old duplicate handler
        // returned early when the Dewey overlay was hidden, making relaunch look
        // broken even though the LoRa/all-panels window was still alive.
        // A launcher activation is a new operator session. Reset the existing
        // renderer to the canonical persona chooser instead of reviving the
        // last panel that happened to be open.
        loraState.isVisible = false;
        loraState.win.hide();
        loraState.win.loadURL(LORA_URL).then(() => {
            if (!loraState.win || loraState.win.isDestroyed()) return;
            applyLoraBounds();
            loraState.win.show();
            if (typeof loraState.win.moveTop === 'function') loraState.win.moveTop();
            loraState.win.focus();
            loraState.isVisible = true;
            removeShellMarker(SHELL_FAILED_MARKER);
            writeShellMarker(SHELL_READY_MARKER, {
                status: 'ready',
                window: 'arcade-assistant-shell',
                url: LORA_URL,
                reason: 'second-instance',
            });
            try { console.log('[AA] Existing Arcade Assistant window reset to the persona chooser'); } catch { }
        }).catch((error) => {
            removeShellMarker(SHELL_READY_MARKER);
            writeShellMarker(SHELL_FAILED_MARKER, {
                status: 'failed',
                window: 'arcade-assistant-shell',
                url: LORA_URL,
                reason: 'second-instance',
                error: error.message,
            });
            try { console.error(`[AA] Could not reload the persona chooser: ${error.message}`); } catch { }
            dialog.showErrorBox(
                'Arcade Assistant startup failed',
                `The persona chooser could not be loaded.\n\n${error.message}`
            );
            app.exit(1);
        });
        return;
    }

    // WHY(LORA-ELECTRON-RELAUNCH R2): closing the main window used to leave
    // this process alive but headless (the hidden Dewey overlay window never
    // closes, so window-all-closed never fires), and every relaunch landed
    // here and was ignored with "Duplicate instance ignored - overlay is
    // hidden" (2026-07-19 incident). Recreate the main window instead; it
    // reveals itself after its first successful load. The overlay is
    // deliberately left untouched - WHY(OVERLAY-1) still holds: the operator
    // summons Dewey with backslash, not by relaunching the app.
    try { console.log('[AA] Main window missing on duplicate launch - recreating'); } catch { }
    createLoraWindow();
});

app.whenReady().then(() => {
    // ── Microphone Permission Handler ───────────────────────────────────────────────
    // Electron blocks getUserMedia() by default. This handler grants mic/camera
    // access so LoRa's voice recording can work inside the renderer.
    // We grant only media-related permissions; all others are denied.
    session.defaultSession.setPermissionRequestHandler((webContents, permission, callback) => {
        const ALLOWED_PERMISSIONS = ['media', 'microphone', 'audioCapture', 'speaker'];
        const granted = ALLOWED_PERMISSIONS.includes(permission);
        if (granted) {
            try { console.log(`[Dewey] Permission granted: ${permission}`); } catch { }
        } else {
            try { console.log(`[Dewey] Permission denied: ${permission}`); } catch { }
        }
        callback(granted);
    });

    // WHY(STARTUP-READY-1): readiness markers are per-process startup proof;
    // stale markers from an older shell must not satisfy a fresh boot wait.
    removeShellMarker(SHELL_READY_MARKER);
    removeShellMarker(SHELL_FAILED_MARKER);

    createWindow();
    createLoraWindow();
    registerLoraDisplayListeners();
    registerShortcuts();
    connectHotkeyBridge();
});

app.on('will-quit', () => {
    globalShortcut.unregisterAll();
    if (windows.dewey.pendingShowTimer) clearTimeout(windows.dewey.pendingShowTimer);
    windows.dewey.pendingShowTimer = null;
    if (windows.lora.pendingLoadRetryTimer) clearTimeout(windows.lora.pendingLoadRetryTimer);
    windows.lora.pendingLoadRetryTimer = null;
    if (hotkeyReconnectTimer) clearTimeout(hotkeyReconnectTimer);
    hotkeyReconnectTimer = null;
    if (hotkeyPingTimer) { clearInterval(hotkeyPingTimer); hotkeyPingTimer = null; }
    if (hotkeyWs) {
        try { hotkeyWs.close(); } catch { }
    }
    hotkeyWs = null;
});

app.on('window-all-closed', () => {
    app.quit();
});
