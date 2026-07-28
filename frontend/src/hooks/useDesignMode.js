/**
 * useDesignMode — Hook for LED button color painting.
 *
 * When design mode is active, the user clicks buttons on the visualizer
 * and the selected color from the palette is applied. Colors are tracked
 * per-button and can be saved/loaded as named profiles.
 *
 * Usage:
 *   const design = useDesignMode({ showToast })
 *   design.selectedColor     → current brush color
 *   design.setSelectedColor  → change brush
 *   design.paintButton(player, buttonId) → apply color
 *   design.customColors      → { 'p1.button1': '#ff0000', ... }
 *   design.saveProfile(name) → persist current layout
 *   design.loadProfile(name) → restore saved layout
 */
import { useState, useCallback, useMemo } from 'react'
import {
    BLINKY_TRACKBALL_CONTROL,
    getBlinkyDesignControlIds,
    normalizeBlinkyDesignControlId,
} from '../components/led-blinky/blinkyControlGeometry.js'
import {
    applyBlinkyDesignEffect,
    normalizeDesignEffectAssignments,
} from '../components/led-blinky/blinkyLayoutPreference.js'

// ─── Curated arcade color palette ────────────────────────────────────
export const PALETTE_COLORS = [
    { id: 'red', hex: '#FF0000', label: 'Red' },
    { id: 'orange', hex: '#FF7F00', label: 'Orange' },
    { id: 'amber', hex: '#FFC000', label: 'Amber' },
    { id: 'yellow', hex: '#FFFF00', label: 'Yellow' },
    { id: 'lime', hex: '#80FF00', label: 'Lime' },
    { id: 'green', hex: '#00FF00', label: 'Green' },
    { id: 'cyan', hex: '#00FFFF', label: 'Cyan' },
    { id: 'blue', hex: '#0000FF', label: 'Blue' },
    { id: 'purple', hex: '#8000FF', label: 'Purple' },
    { id: 'pink', hex: '#FF00FF', label: 'Pink' },
    { id: 'white', hex: '#FFFFFF', label: 'White' },
    { id: 'off', hex: '#000000', label: 'Off' },
]

// ─── Local storage key for saved profiles ────────────────────────────
const STORAGE_KEY = 'aa_led_design_profiles'
const LOCAL_DRAFT_SCHEMA_VERSION = 2

export const editableColorsOnly = (colors, playerCount = null) => {
    const normalizedEntries = Object.entries(
        colors && typeof colors === 'object' ? colors : {}
    ).map(([controlId, color]) => [
        normalizeBlinkyDesignControlId(controlId),
        color,
    ])
    const includeTrackball = normalizedEntries.some(
        ([controlId]) => controlId === BLINKY_TRACKBALL_CONTROL.id
    )
    const allowedControlIds = playerCount
        ? new Set(getBlinkyDesignControlIds(playerCount, { includeTrackball }))
        : null
    return Object.fromEntries(
        normalizedEntries
        .filter(([controlId]) => controlId && (!allowedControlIds || allowedControlIds.has(controlId)))
    )
}

/**
 * Load saved profiles from localStorage
 */
function loadSavedProfiles() {
    try {
        const raw = localStorage.getItem(STORAGE_KEY)
        return raw ? JSON.parse(raw) : {}
    } catch {
        return {}
    }
}

/**
 * Persist profiles to localStorage
 */
function persistProfiles(profiles) {
    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(profiles))
    } catch (err) {
        console.error('[DesignMode] Failed to save profiles:', err)
    }
}

/**
 * @param {Object} opts
 * @param {Function} opts.showToast
 */
export default function useDesignMode({ showToast }) {
    const [selectedColor, setSelectedColor] = useState(PALETTE_COLORS[0].hex)
    const [customColors, setCustomColors] = useState({})
    const [effectAssignments, setEffectAssignments] = useState([])
    const [savedProfiles, setSavedProfiles] = useState(() => loadSavedProfiles())
    const [activeProfileName, setActiveProfileName] = useState(null)

    // ─── Paint a button with selected color ──────────────────────────
    const paintLogicalButton = useCallback((logicalId) => {
        const key = normalizeBlinkyDesignControlId(logicalId)
        if (!key) return
        setCustomColors(prev => ({
            ...prev,
            [key]: selectedColor,
        }))
    }, [selectedColor])

    const paintButton = useCallback((player, buttonId) => {
        paintLogicalButton(`p${player}.${buttonId}`)
    }, [paintLogicalButton])

    // ─── Clear all custom colors ─────────────────────────────────────
    const clearAll = useCallback(() => {
        setCustomColors({})
        setEffectAssignments([])
        setActiveProfileName(null)
        showToast('Design cleared', 'success')
    }, [showToast])

    const replaceCustomColors = useCallback((colors, name = null, {
        effectAssignments: nextEffects = [],
        playerCount = 4,
        silent = false,
    } = {}) => {
        const nextColors = editableColorsOnly(colors, playerCount)
        const includeTrackball = Object.hasOwn(
            nextColors,
            BLINKY_TRACKBALL_CONTROL.id
        )
        const normalizedEffects = normalizeDesignEffectAssignments(
            nextEffects,
            playerCount,
            { includeTrackball }
        ) || []
        setCustomColors(nextColors)
        setEffectAssignments(normalizedEffects)
        setActiveProfileName(name)
        if (!silent) {
            showToast(
                name ? `Loaded backend profile "${name}" into the designer` : 'Designer colors updated',
                'success'
            )
        }
    }, [showToast])

    const applyEffect = useCallback((effectId, targetId, playerCount = 4) => {
        try {
            const includeTrackball = Object.hasOwn(
                customColors,
                BLINKY_TRACKBALL_CONTROL.id
            )
            setEffectAssignments(previous => applyBlinkyDesignEffect(previous, {
                effectId,
                targetId,
                playerCount,
                includeTrackball,
            }))
            showToast(
                effectId === 'static'
                    ? 'That group now uses its painted static colors'
                    : 'Visual effect added to the design',
                'success'
            )
        } catch (error) {
            showToast(error?.message || 'The design effect could not be applied.', 'error')
        }
    }, [customColors, showToast])

    // ─── Fill all buttons with selected color ────────────────────────
    const fillAll = useCallback((playerCount = 4) => {
        const filled = Object.fromEntries(
            getBlinkyDesignControlIds(playerCount).map(controlId => [controlId, selectedColor])
        )
        setCustomColors(filled)
        showToast('All buttons filled', 'success')
    }, [selectedColor, showToast])

    // ─── Save current layout as a named profile ──────────────────────
    const saveProfile = useCallback((name, playerCount = 4) => {
        if (!name?.trim()) {
            showToast('Profile name required', 'error')
            return
        }
        const profiles = {
            ...savedProfiles,
            [name]: {
                schema_version: LOCAL_DRAFT_SCHEMA_VERSION,
                player_count: playerCount,
                colors: { ...customColors },
                effect_assignments: effectAssignments,
            },
        }
        setSavedProfiles(profiles)
        persistProfiles(profiles)
        setActiveProfileName(name)
        showToast(`Local draft "${name}" saved`, 'success')
    }, [customColors, effectAssignments, savedProfiles, showToast])

    // ─── Load a saved profile ────────────────────────────────────────
    const loadProfile = useCallback((name, playerCount = 4) => {
        const profile = savedProfiles[name]
        if (!profile) {
            showToast(`Profile "${name}" not found`, 'error')
            return
        }
        const isVersionedProfile = profile?.schema_version === LOCAL_DRAFT_SCHEMA_VERSION
        if (isVersionedProfile && profile.player_count !== playerCount) {
            showToast(
                `Local draft "${name}" uses the ${profile.player_count}-player layout`,
                'error'
            )
            return
        }
        const colors = isVersionedProfile ? profile.colors : profile
        const editableColors = editableColorsOnly(colors, playerCount)
        const includeTrackball = Object.hasOwn(
            editableColors,
            BLINKY_TRACKBALL_CONTROL.id
        )
        const effects = isVersionedProfile
            ? normalizeDesignEffectAssignments(
                profile.effect_assignments,
                playerCount,
                { includeTrackball }
            )
            : []
        if (isVersionedProfile && !effects) {
            showToast(`Local draft "${name}" has invalid effect data`, 'error')
            return
        }
        setCustomColors(editableColors)
        setEffectAssignments(effects || [])
        setActiveProfileName(name)
        showToast(`Loaded local draft "${name}"`, 'success')
    }, [savedProfiles, showToast])

    // ─── Delete a saved profile ──────────────────────────────────────
    const deleteProfile = useCallback((name) => {
        const profiles = { ...savedProfiles }
        delete profiles[name]
        setSavedProfiles(profiles)
        persistProfiles(profiles)
        if (activeProfileName === name) setActiveProfileName(null)
        showToast(`Deleted local draft "${name}"`, 'success')
    }, [savedProfiles, activeProfileName, showToast])

    // ─── Profile names list ──────────────────────────────────────────
    const profileNames = useMemo(() => Object.keys(savedProfiles), [savedProfiles])

    // ─── Has any custom colors? ──────────────────────────────────────
    const hasChanges = Object.keys(customColors).length > 0 || effectAssignments.length > 0

    return {
        // Brush
        selectedColor,
        setSelectedColor,

        // Button colors
        customColors,
        effectAssignments,
        paintButton,
        paintLogicalButton,
        clearAll,
        fillAll,
        replaceCustomColors,
        applyEffect,
        hasChanges,

        // Profiles
        saveProfile,
        loadProfile,
        deleteProfile,
        profileNames,
        activeProfileName,

        // Constants
        PALETTE_COLORS,
    }
}
