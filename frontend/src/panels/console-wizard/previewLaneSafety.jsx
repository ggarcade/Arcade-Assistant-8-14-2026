import React from 'react'

// ---------------------------------------------------------------------------
// Preview Lane Safety Utilities — Shared Presentational Layer
// ---------------------------------------------------------------------------
//
// PURPOSE:
//   This module provides shared display-safety utilities used by ALL read-only
//   preview lanes in Controller Wizard. It handles path redaction, text
//   sanitization, renderer metadata normalization, and simple display components.
//
// WHAT THIS MODULE DOES:
//   - Prevents absolute filesystem paths from leaking into the UI
//   - Normalizes backend response formats (snake_case vs camelCase)
//   - Provides reusable display components (Fact label/value pairs)
//
// WHAT THIS MODULE DOES NOT DO:
//   - No agent identity (no "Controller Wizard" or "Controller Chuck" branding)
//   - No authority declarations (no "read-only" or "write-enabled" statements)
//   - No fetch calls (no HTTP requests of any kind)
//   - No emulator-specific logic (no "YAML" or "INI" knowledge)
//   - No write/apply/restore functionality
//
// SEPARATION OF CONCERNS:
//   This is shared PPE (Personal Protective Equipment). Every agent wears
//   safety glasses, but each agent has its own tools and workspace.
//   Controller Wizard, Controller Chuck, LED Blinky, and Gunner can all
//   use these utilities without crossing domain boundaries.
//
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Path Safety
// ---------------------------------------------------------------------------
// These utilities prevent absolute filesystem paths from leaking into the UI.
// An attacker or misconfigured backend could return "C:\Users\..." in a field;
// these functions catch that and replace it with a safe placeholder.
//
// The regex matches:
//   - Drive letters:          C:\  or  D:/
//   - UNC paths:              \\server\share
//   - Leading slashes:        /etc (but NOT /api/... which are API routes)
//   - Parent-dir traversals:  ../  or  ..\
// ---------------------------------------------------------------------------

export const UNSAFE_PATH_PATTERN = /(?:[A-Za-z]:[\\\/]|\\\\|^\/(?!api\/)|(?:^|[\\\/])\.\.?(?:[\\\/]|$))/m

/**
 * Returns true if the string contains what looks like an absolute filesystem path.
 * Used as a guard before rendering any backend-supplied text.
 */
export const containsAbsolutePathText = (value) => (
    typeof value === 'string' && UNSAFE_PATH_PATTERN.test(value)
)

/**
 * Sanitizes a path-like value for display.
 * If it contains an absolute path, it is hidden entirely.
 * Intended for fields where the backend returns a relative path reference.
 *
 * @param {*} value - The value to sanitize
 * @param {string} fallback - What to show if value is empty/missing
 * @returns {string} Safe display text
 */
export const relativeText = (value, fallback = 'not reported') => {
    if (typeof value !== 'string' || !value.trim()) return fallback
    if (containsAbsolutePathText(value)) return 'hidden by safety UI'
    return value.trim()
}

/**
 * Sanitizes any backend-supplied text for display.
 * More general than relativeText — used for status messages, entry values, etc.
 * Anything that looks like a filesystem path gets replaced with an explanation.
 *
 * @param {*} value - The value to sanitize
 * @param {string} fallback - What to show if value is empty/missing
 * @returns {string} Safe display text
 */
export const safeDisplayText = (value, fallback = 'not reported') => {
    if (value === null || value === undefined) return fallback
    const text = typeof value === 'string' ? value : String(value)
    if (!text.trim()) return fallback
    if (containsAbsolutePathText(text)) return 'hidden because it contained an absolute path'
    return text.trim()
}

// ---------------------------------------------------------------------------
// Renderer Metadata Normalizer
// ---------------------------------------------------------------------------
// The backend returns renderer info in either snake_case or camelCase depending
// on the route. This normalizer handles both so lane components don't need to
// know which format the backend used.
// ---------------------------------------------------------------------------

/**
 * Reads renderer metadata from a backend preview result, normalizing both
 * snake_case and camelCase field names into a consistent shape.
 *
 * @param {object} result - The backend preview result object
 * @returns {object} Normalized renderer metadata
 */
export const readRendererMetadata = (result = {}) => {
    const renderer = result?.renderer || {}
    return {
        hasEmulatorShapedRenderer: Boolean(
            renderer.has_emulator_shaped_renderer ?? renderer.hasEmulatorShapedRenderer
        ),
        emulatorShape: renderer.emulator_shape || renderer.emulatorShape || 'not reported',
        liveConfigSyntax: renderer.live_config_syntax || renderer.liveConfigSyntax || 'not reported',
        liveWriteAuthority: renderer.live_write_authority || renderer.liveWriteAuthority || 'none',
    }
}

// ---------------------------------------------------------------------------
// Fact Display Component
// ---------------------------------------------------------------------------
// A simple label/value pair used in preview facts grids.
// Kept as its own component for readability — each fact row is one <Fact />.
// This is a pure presentational component with no agent or authority knowledge.
// ---------------------------------------------------------------------------

export function Fact({ label, value }) {
    return (
        <div>
            <label>{label}</label>
            <span>{value}</span>
        </div>
    )
}
