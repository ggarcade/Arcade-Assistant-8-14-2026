/**
 * ButtonVisualizer — Central arcade panel visualizer
 *
 * Evolved from ArcadePanelPreview. Renders the 4-player button layout
 * with a central trackball. Supports multiple modes:
 *   - idle: uniform preset colors, passive display
 *   - active: game-specific colors per button
 *   - calibration: highlight blinking port, click to map
 *   - design: click to open color picker
 *   - preview-design: review a frozen design before choosing a scope
 *   - proposed-design: show a frozen, unsaved cabinet design
 *   - saved-design: show the active durable cabinet design
 *
 * Layout toggle: 2-Player shows P1+P2 only, 4-Player shows all.
 */
import React, { useMemo } from 'react'
import {
    BLINKY_DESIGN_EFFECTS,
    buildDesignDraftIndex,
    buildDesignProposalIndex,
} from './blinkyLayoutPreference'
import {
    BLINKY_EFFECT_TARGETS,
    BLINKY_PLAYER_GEOMETRY,
    BLINKY_TRACKBALL_CONTROL,
    BLINKY_UTILITY_CONTROLS,
    getBlinkyDesignControlIds,
    resolveBlinkyControlColor,
} from './blinkyControlGeometry'

// ─── Button Layout Definitions ───────────────────────────────────────
// The visual order and draft order intentionally share one cabinet geometry.
const BUTTON_LAYOUTS = Object.fromEntries(
    Object.entries(BLINKY_PLAYER_GEOMETRY).map(([player, geometry]) => [
        `p${player}`,
        {
            label: geometry.label,
            buttons: [
                ...geometry.utilityControls.map((id, col) => ({
                    id,
                    row: 0,
                    col,
                    label: id === 'start' ? 'ST' : 'SE',
                    isUtil: true,
                })),
                ...geometry.actionRows.flatMap((row, rowIndex) => (
                    row.map((id, col) => ({
                        id,
                        row: rowIndex + 1,
                        col,
                        label: id.slice('button'.length),
                    }))
                )),
            ],
        },
    ])
)

// ─── Single LED Button ───────────────────────────────────────────────
const describeDesignControl = (designControl, designMode) => {
    if (!designControl) return ''
    const prefix = designMode === 'saved-design'
        ? 'Saved design'
        : designMode === 'preview-design'
            ? 'Preview design'
            : 'Proposed design'
    return `${prefix}: ${designControl.legendLabel} is ${designControl.color}.`
}

const designStateForMode = (mode) => (
    mode === 'saved-design'
        ? 'saved'
        : mode === 'preview-design'
            ? 'preview'
            : mode === 'design'
                ? 'editing'
            : 'proposed'
)

const DESIGN_EFFECT_LABELS = new Map(
    BLINKY_DESIGN_EFFECTS.map(effect => [effect.effect_id, effect.label])
)
const DESIGN_EFFECT_TARGET_LABELS = new Map(
    BLINKY_EFFECT_TARGETS.map(target => [target.id, target.label])
)

// A draft has not been compiled yet, so there is no real period to honour.
// These are the reviewed templates' own cycle lengths, used only until the
// design is published and the compiled animation reports its true duration.
const DESIGN_EFFECT_DRAFT_SECONDS = new Map([
    ['knight_rider', 1.4],
    ['forward_sweep', 1.4],
    ['slow_fade', 2.8],
    ['dissolve', 2.2],
    ['curtain', 2],
    ['zippy', 0.95],
])

// What the compiled .lwax actually does: GroundedLwaxCompiler maps control N of
// an assignment onto source port round(N * 31 / (count - 1)), and the reviewed
// template walks its 32 ports exactly once per period. So a control's phase is
// its position through the group, spread across exactly one period -- never
// more. The previous fixed 0.09s step spread 24 controls over 2.07s inside a
// 1.7s cycle, which wrapped and drew two sweep heads where the panel has one.
const effectPhaseFraction = (designEffect) => {
    const count = Math.max(designEffect.count || 1, 1)
    const index = Math.max(designEffect.index || 0, 0)
    if (count <= 1) return 0
    if (designEffect.effectId === 'curtain') {
        // Curtain closes from both edges towards the middle.
        const distanceFromCenter = Math.abs(index - (count - 1) / 2)
        return distanceFromCenter / (count - 1)
    }
    if (designEffect.effectId === 'dissolve') {
        // Dissolve scatters rather than sweeps, but still inside one period.
        return ((index * 7) % count) / count
    }
    return index / (count - 1)
}

const effectDelay = (designEffect, durationSeconds) => {
    if (!designEffect) return undefined
    return `${-(effectPhaseFraction(designEffect) * durationSeconds)}s`
}

function LEDButton({
    color = '#333',
    label,
    title,
    ariaLabel,
    controlId,
    designControl,
    designEffect,
    designMode,
    compact = false,
    isActive = true,
    isBlinking = false,
    isUtil = false,
    onClick,
    style,
}) {
    const radius = compact ? (isUtil ? 13 : 17) : (isUtil ? 16 : 22)
    const glowColor = isActive ? color : '#222'
    const fillColor = isActive ? color : '#1a1a1a'
    const designDescription = describeDesignControl(designControl, designMode)
    const effectDescription = designEffect
        ? `${DESIGN_EFFECT_LABELS.get(designEffect.effectId) || designEffect.effectId} effect`
        : ''
    const completeAriaLabel = [
        ariaLabel || title || label,
        designDescription,
        effectDescription,
    ].filter(Boolean).join('. ')

    return (
        <div
            className={[
                'led-btn',
                isBlinking ? 'led-btn--blinking' : '',
                isUtil ? 'led-btn--util' : '',
                // Only animate what the boards are actually doing. A published
                // effect that has been stopped stays described but stays still.
                designEffect?.animate
                    ? `led-btn--design-effect led-btn--effect-${designEffect.effectId}`
                    : '',
            ].filter(Boolean).join(' ')}
            role={onClick ? 'button' : 'img'}
            tabIndex={onClick ? 0 : undefined}
            title={title}
            aria-label={completeAriaLabel}
            data-control-id={controlId}
            data-design-state={designControl ? designStateForMode(designMode) : undefined}
            data-effect-id={designEffect?.effectId || undefined}
            data-effect-target={designEffect?.targetId || undefined}
            onClick={onClick}
            onKeyDown={onClick ? (event) => {
                if (event.key === 'Enter' || event.key === ' ') onClick()
            } : undefined}
            style={{
                width: radius * 2 + 8,
                height: radius * 2 + 8,
                borderRadius: '50%',
                background: '#1a1a1a',
                border: `2px solid ${isActive ? glowColor : '#333'}`,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: onClick ? 'pointer' : 'default',
                position: 'relative',
                boxShadow: isActive
                    ? `0 0 8px ${glowColor}, 0 0 16px ${glowColor}40, inset 0 0 6px ${glowColor}30`
                    : 'none',
                transition: 'all 0.2s ease',
                ...(designEffect?.animate
                    ? {
                        animationDuration: `${designEffect.durationSeconds}s`,
                        '--blinky-effect-delay': effectDelay(
                            designEffect,
                            designEffect.durationSeconds,
                        ),
                    }
                    : {}),
                ...style,
            }}
        >
            {/* Button face */}
            <div
                style={{
                    width: radius * 2,
                    height: radius * 2,
                    borderRadius: '50%',
                    background: fillColor,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    position: 'relative',
                    overflow: 'hidden',
                }}
            >
                {/* Highlight shine */}
                <div
                    style={{
                        position: 'absolute',
                        top: '15%',
                        left: '25%',
                        width: '50%',
                        height: '25%',
                        borderRadius: '50%',
                        background: `rgba(255,255,255,${isActive ? 0.35 : 0.08})`,
                        pointerEvents: 'none',
                    }}
                />
                {/* Label */}
                <span
                    style={{
                        color: isActive ? '#fff' : '#555',
                        fontSize: compact ? (isUtil ? 9 : 11) : (isUtil ? 10 : 13),
                        fontWeight: 700,
                        fontFamily: 'system-ui, sans-serif',
                        textShadow: isActive ? '0 0 4px rgba(0,0,0,0.8)' : 'none',
                        pointerEvents: 'none',
                        userSelect: 'none',
                        position: 'relative',
                        zIndex: 1,
                    }}
                >
                    {label}
                </span>
            </div>
        </div>
    )
}

// ─── Trackball ───────────────────────────────────────────────────────
// Auxiliary top-panel controls.
function AuxiliaryControls({
    buttonColors,
    blinkingButton,
    mode,
    showP3P4,
    hasPreferenceBanner,
    compact,
    designControls,
    designEffects,
    onAuxiliaryControlClick,
}) {
    const isClickable = mode === 'calibration' || mode === 'design'

    return (
        <div
            className="auxiliary-control-stack"
            aria-label="Top panel controls"
            style={{
                position: 'absolute',
                left: compact ? 14 : 28,
                top: hasPreferenceBanner
                    ? (compact ? 82 : (showP3P4 ? 118 : 110))
                    : (compact ? 16 : (showP3P4 ? 30 : 22)),
                zIndex: 2,
                display: 'flex',
                flexDirection: 'column',
                gap: compact ? 6 : 10,
            }}
        >
            {BLINKY_UTILITY_CONTROLS.map(control => (
                <LEDButton
                    key={control.id}
                    color={resolveBlinkyControlColor(buttonColors, control.id)}
                    label={control.label}
                    title={control.title}
                    ariaLabel={`Top panel ${control.title}`}
                    controlId={control.id}
                    designControl={designControls?.[control.id]}
                    designEffect={designEffects?.[control.id]}
                    designMode={mode}
                    compact={compact}
                    isActive={true}
                    isUtil={true}
                    isBlinking={mode === 'calibration' && blinkingButton === control.id}
                    onClick={isClickable && onAuxiliaryControlClick ? () => onAuxiliaryControlClick(control.id) : undefined}
                />
            ))}
        </div>
    )
}

// Central trackball target.
function Trackball({
    color,
    designControl,
    designEffect,
    designMode,
    onClick,
    calibrationActive = false,
    compact = false,
}) {
    const diameter = compact ? 84 : 120
    const designDescription = describeDesignControl(designControl, designMode)
    const effectDescription = designEffect
        ? `${DESIGN_EFFECT_LABELS.get(designEffect.effectId) || designEffect.effectId} effect`
        : ''
    const ariaLabel = [
        calibrationActive ? 'Trackball calibration target' : BLINKY_TRACKBALL_CONTROL.title,
        designDescription,
        effectDescription,
    ].filter(Boolean).join('. ')
    return (
        <div
            className={designEffect?.animate
                ? `led-btn--design-effect led-btn--effect-${designEffect.effectId}`
                : undefined}
            role={onClick ? 'button' : 'img'}
            tabIndex={onClick ? 0 : undefined}
            onClick={onClick}
            onKeyDown={onClick ? (event) => {
                if (event.key === 'Enter' || event.key === ' ') onClick()
            } : undefined}
            aria-label={ariaLabel}
            data-control-id={BLINKY_TRACKBALL_CONTROL.id}
            data-design-state={designControl ? designStateForMode(designMode) : undefined}
            data-effect-id={designEffect?.effectId || undefined}
            data-effect-target={designEffect?.targetId || undefined}
            style={{
                width: diameter,
                height: diameter,
                borderRadius: '50%',
                background: `radial-gradient(circle at 40% 35%, ${color}, #0a1520 75%)`,
                border: `3px solid ${color}`,
                boxShadow: `0 0 20px ${color}80, 0 0 40px ${color}40, inset 0 0 20px ${color}30`,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: onClick ? 'pointer' : 'default',
                outline: calibrationActive ? '3px solid #fbbf24' : 'none',
                ...(designEffect?.animate
                    ? {
                        animationDuration: `${designEffect.durationSeconds}s`,
                        '--blinky-effect-delay': effectDelay(
                            designEffect,
                            designEffect.durationSeconds,
                        ),
                    }
                    : {}),
            }}
        >
            <span
                style={{
                    color: '#ffffff',
                    fontSize: compact ? 10 : 14,
                    fontWeight: 700,
                    letterSpacing: 2,
                    textTransform: 'uppercase',
                    opacity: 0.7,
                }}
            >
                {calibrationActive ? 'CLICK TRACKBALL' : 'TRACK'}
            </span>
        </div>
    )
}

// ─── Player Button Group ─────────────────────────────────────────────
function PlayerGroup({
    player,
    layout,
    buttonColors,
    blinkingButton,
    mode,
    designControls,
    designEffects,
    compact,
    onButtonClick,
}) {
    const { label, buttons } = layout

    // Separate util buttons and action buttons by row
    const utilButtons = buttons.filter(b => b.isUtil)
    const row1 = buttons.filter(b => b.row === 1 && !b.isUtil)
    const row2 = buttons.filter(b => b.row === 2 && !b.isUtil)

    const getColor = (buttonId) => {
        const key = `p${player}.${buttonId}`
        if (mode === 'saved-design' && !designControls?.[key]) return '#333'
        return resolveBlinkyControlColor(buttonColors, key)
    }

    const isBlinking = (buttonId) => {
        return mode === 'calibration' && blinkingButton === `p${player}.${buttonId}`
    }

    const handleClick = (buttonId) => {
        if (onButtonClick) {
            onButtonClick(player, buttonId)
        }
    }

    const isClickable = mode === 'calibration' || mode === 'design'
    const controlProps = (button) => {
        const controlId = `p${player}.${button.id}`
        const physicalLabel = button.id.startsWith('button')
            ? `Button ${button.id.slice('button'.length)}`
            : button.id === 'start' ? 'Start' : 'Select'
        return {
            ariaLabel: `Player ${player} ${physicalLabel}`,
            controlId,
            designControl: designControls?.[controlId],
            designEffect: designEffects?.[controlId],
            designMode: mode,
            compact,
        }
    }

    return (
        <div className="player-group" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: compact ? 2 : 4 }}>
            <span style={{ color: '#9ca3af', fontSize: compact ? 12 : 14, fontWeight: 700, letterSpacing: 1, marginBottom: compact ? 2 : 4 }}>
                {label}
            </span>

            {/* Utility buttons (ST/SE) */}
            <div style={{ display: 'flex', gap: compact ? 4 : 6, marginBottom: compact ? 2 : 4 }}>
                {utilButtons.map(btn => (
                    <LEDButton
                        key={btn.id}
                        color={getColor(btn.id)}
                        label={btn.label}
                        isActive={true}
                        isUtil={true}
                        isBlinking={isBlinking(btn.id)}
                        onClick={isClickable ? () => handleClick(btn.id) : undefined}
                        {...controlProps(btn)}
                    />
                ))}
            </div>

            {/* Row 1 — action buttons */}
            <div style={{ display: 'flex', gap: compact ? 4 : 6 }}>
                {row1.map(btn => (
                    <LEDButton
                        key={btn.id}
                        color={getColor(btn.id)}
                        label={btn.label}
                        isActive={true}
                        isBlinking={isBlinking(btn.id)}
                        onClick={isClickable ? () => handleClick(btn.id) : undefined}
                        {...controlProps(btn)}
                    />
                ))}
            </div>

            {/* Row 2 — action buttons */}
            <div style={{ display: 'flex', gap: compact ? 4 : 6 }}>
                {row2.map(btn => (
                    <LEDButton
                        key={btn.id}
                        color={getColor(btn.id)}
                        label={btn.label}
                        isActive={true}
                        isBlinking={isBlinking(btn.id)}
                        onClick={isClickable ? () => handleClick(btn.id) : undefined}
                        {...controlProps(btn)}
                    />
                ))}
            </div>
        </div>
    )
}

// ─── Main Visualizer ─────────────────────────────────────────────────
export default function ButtonVisualizer({
    playerCount = 4,
    layoutPlayerCount = null,
    buttonColors = {},
    mode = 'idle',         // idle | active | calibration | design | preview-design | proposed-design | saved-design
    designDraft = null,
    designProposal = null,
    designAnimation = null, // { durationMs, live } for a published design
    liveOutputColor = null, // flat colour the boards are really outputting, if any
    compact = false,
    blinkingButton = null, // e.g. "p1.button3" — for calibration mode
    onButtonClick,         // (player, buttonId) => void
    onTrackballClick,
    onAuxiliaryControlClick,
    includeTrackball = false,
}) {
    const designIndex = useMemo(() => {
        if (mode === 'design' || mode === 'preview-design') return buildDesignDraftIndex(designDraft)
        if (mode === 'proposed-design' || mode === 'saved-design') {
            return buildDesignProposalIndex(designProposal)
        }
        return null
    }, [designDraft, designProposal, mode])

    // Motion on screen means motion on the boards, in every mode. Draft modes
    // used to animate their assigned effects unconditionally, which held the
    // whole panel dim for most of every cycle and buried the paint being
    // edited; a draft now names its effects (banner and per-button
    // description) and stays still. Only a published design animates, only
    // while the commercial engine is really running its compiled animation,
    // and at that animation's own period rather than a guess.
    const designEffects = useMemo(() => {
        const effects = designIndex?.effects
        if (!effects) return undefined
        const isDraft = mode === 'design' || mode === 'preview-design'
        const animate = !isDraft && Boolean(designAnimation?.live)
        if (!animate) return effects
        const durationMs = Number(designAnimation?.durationMs)
        return Object.fromEntries(
            Object.entries(effects).map(([controlId, effect]) => [
                controlId,
                {
                    ...effect,
                    animate: true,
                    durationSeconds: durationMs > 0
                        ? durationMs / 1000
                        : DESIGN_EFFECT_DRAFT_SECONDS.get(effect.effectId) || 1.7,
                },
            ])
        )
    }, [designAnimation, designIndex, mode])

    const hasPreferenceBanner = Boolean(designIndex) && mode !== 'design'
    const indexedDraft = designIndex?.proposal?.draft || designIndex?.draft
    const frozenDraftOwnsLayout = mode === 'preview-design' || mode === 'proposed-design'
    const effectivePlayerCount = frozenDraftOwnsLayout
        ? indexedDraft?.player_count || layoutPlayerCount || playerCount
        : layoutPlayerCount || playerCount
    const showP3P4 = effectivePlayerCount > 2
    const effectSummary = (indexedDraft?.effect_assignments || [])
        .map(assignment => (
            `${DESIGN_EFFECT_LABELS.get(assignment.effect_id) || assignment.effect_id}`
            + ` · ${DESIGN_EFFECT_TARGET_LABELS.get(assignment.target_id) || assignment.target_id}`
        ))
        .join('  |  ')
    const trackballClick = (
        mode === 'calibration'
        || (mode === 'design' && includeTrackball)
    ) ? onTrackballClick : undefined
    const trackballColorEligible = (
        includeTrackball
        || (
            mode === 'calibration'
            && blinkingButton === BLINKY_TRACKBALL_CONTROL.id
        )
    )

    // Design mode is showing intent, so the boards get no vote there. Every
    // other mode is a claim about the cabinet, so a flat live output wins over
    // the design: paint the panel red and the panel reads red.
    const showsLiveOutput = Boolean(liveOutputColor)
        && mode !== 'design'
        && mode !== 'preview-design'

    // Build color map from either mapped form or direct colors
    const resolvedColors = useMemo(() => {
        if (showsLiveOutput) {
            return Object.fromEntries(
                getBlinkyDesignControlIds(
                    playerCount,
                    { includeTrackball: trackballColorEligible }
                )
                    .map(id => [id, liveOutputColor])
            )
        }
        const colors = {}
        Object.entries(buttonColors).forEach(([key, color]) => {
            // Support both formats: "p1.button1" and "p1_button1"
            const dotKey = key.replace(/_/g, '.').toLowerCase()
            // Normalize to dot format
            if (BLINKY_UTILITY_CONTROLS.some(control => control.id === dotKey)) {
                colors[dotKey] = color
            } else if (key.includes('_')) {
                const match = key.match(/^p(\d+)_(.+)$/i)
                if (match) colors[`p${match[1]}.${match[2]}`] = color
            } else {
                colors[key] = color
            }
        })
        return designIndex ? { ...colors, ...designIndex.colors } : colors
    }, [
        buttonColors,
        designIndex,
        liveOutputColor,
        playerCount,
        showsLiveOutput,
        trackballColorEligible,
    ])
    const trackballColor = resolveBlinkyControlColor(
        trackballColorEligible ? resolvedColors : {},
        BLINKY_TRACKBALL_CONTROL.id
    )

    return (
        <div
            className="button-visualizer"
            data-mode={mode}
            data-design-preference-id={designIndex?.proposal?.preference_id || undefined}
            data-design-draft-id={indexedDraft?.draft_id || undefined}
            style={{
                background: '#0a0b14',
                border: '1px solid #1f2937',
                borderRadius: 16,
                padding: compact ? '14px 12px' : '32px 24px',
                position: 'relative',
                overflow: 'hidden',
            }}
        >
            {/* Subtle gradient overlay */}
            <div
                style={{
                    position: 'absolute',
                    inset: 0,
                    background: 'radial-gradient(ellipse at center, transparent 40%, #0a0b1480 100%)',
                    pointerEvents: 'none',
                }}
            />

            {designIndex && (
                <div
                    className={`button-visualizer__design-banner button-visualizer__design-banner--${mode}`}
                    role="status"
                    aria-live="polite"
                    style={{
                        position: 'relative',
                        zIndex: 2,
                        maxWidth: 760,
                        margin: compact ? '0 auto 10px' : '0 auto 22px',
                        padding: compact ? '8px 12px' : '12px 16px',
                        borderRadius: 10,
                        border: `1px solid ${
                            mode === 'proposed-design'
                                ? '#f59e0b'
                                : mode === 'preview-design'
                                    ? '#38bdf8'
                                    : '#22c55e'
                        }`,
                        background: mode === 'proposed-design'
                            ? '#2a1809e8'
                            : mode === 'preview-design'
                                ? '#08243be8'
                                : '#082516e8',
                        boxShadow: mode === 'proposed-design'
                            ? '0 0 18px #f59e0b28'
                            : mode === 'preview-design'
                                ? '0 0 18px #38bdf828'
                                : '0 0 18px #22c55e28',
                        textAlign: 'center',
                    }}
                >
                    <div style={{
                        color: mode === 'proposed-design'
                            ? '#fbbf24'
                            : mode === 'preview-design'
                                ? '#7dd3fc'
                                : '#4ade80',
                        fontSize: compact ? 11 : 13,
                        fontWeight: 900,
                        letterSpacing: 1.2,
                    }}>
                        {mode === 'proposed-design'
                            ? 'PROPOSED \u2014 NOT SAVED'
                            : mode === 'preview-design'
                                ? 'PREVIEW \u2014 NOT SAVED'
                                : 'SAVED'}
                    </div>
                    <div style={{ color: '#e5e7eb', fontSize: compact ? 10 : 12, marginTop: 3 }}>
                        {designIndex.proposal?.scope.label || 'Current cabinet design'}
                        {' \u00b7 '}
                        {indexedDraft.player_count} Players
                        {' \u00b7 '}
                        {indexedDraft.controls.length} cabinet controls
                    </div>
                    {effectSummary && (
                        <div
                            className="button-visualizer__effect-summary"
                            style={{
                                color: '#c4b5fd',
                                fontSize: compact ? 9 : 11,
                                marginTop: 3,
                                overflow: 'hidden',
                                textOverflow: 'ellipsis',
                                whiteSpace: 'nowrap',
                            }}
                        >
                            {effectSummary}
                        </div>
                    )}
                </div>
            )}

            <AuxiliaryControls
                buttonColors={resolvedColors}
                blinkingButton={blinkingButton}
                mode={mode}
                showP3P4={showP3P4}
                hasPreferenceBanner={hasPreferenceBanner}
                compact={compact}
                designControls={designIndex?.controls}
                designEffects={designEffects}
                onAuxiliaryControlClick={onAuxiliaryControlClick}
            />

            {/* Layout grid */}
            <div
                style={{
                    position: 'relative',
                    display: 'grid',
                    gridTemplateColumns: '1fr auto 1fr',
                    gridTemplateRows: showP3P4 ? 'auto auto' : 'auto',
                    gap: compact ? '12px 14px' : '24px 32px',
                    alignItems: 'center',
                    justifyItems: 'center',
                    minHeight: compact ? (showP3P4 ? 260 : 145) : (showP3P4 ? 360 : 200),
                    paddingLeft: compact ? (showP3P4 ? 56 : 48) : (showP3P4 ? 84 : 72),
                }}
            >
                {/* Row 1: P3 / Trackball / P4 (only if 4-player) */}
                {showP3P4 && (
                    <>
                        <PlayerGroup
                            player={3}
                            layout={BUTTON_LAYOUTS.p3}
                            buttonColors={resolvedColors}
                            blinkingButton={blinkingButton}
                            mode={mode}
                            designControls={designIndex?.controls}
                            designEffects={designEffects}
                            compact={compact}
                            onButtonClick={onButtonClick}
                        />
                        <Trackball
                            color={trackballColor}
                            designControl={designIndex?.controls?.[BLINKY_TRACKBALL_CONTROL.id]}
                            designEffect={designEffects?.[BLINKY_TRACKBALL_CONTROL.id]}
                            designMode={mode}
                            onClick={trackballClick}
                            calibrationActive={mode === 'calibration'}
                            compact={compact}
                        />
                        <PlayerGroup
                            player={4}
                            layout={BUTTON_LAYOUTS.p4}
                            buttonColors={resolvedColors}
                            blinkingButton={blinkingButton}
                            mode={mode}
                            designControls={designIndex?.controls}
                            designEffects={designEffects}
                            compact={compact}
                            onButtonClick={onButtonClick}
                        />
                    </>
                )}

                {/* Row 2 (or Row 1 if 2-player): P1 / (Trackball if 2P) / P2 */}
                <PlayerGroup
                    player={1}
                    layout={BUTTON_LAYOUTS.p1}
                    buttonColors={resolvedColors}
                    blinkingButton={blinkingButton}
                    mode={mode}
                    designControls={designIndex?.controls}
                    designEffects={designEffects}
                    compact={compact}
                    onButtonClick={onButtonClick}
                />
                {!showP3P4 && (
                    <Trackball
                        color={trackballColor}
                        designControl={designIndex?.controls?.[BLINKY_TRACKBALL_CONTROL.id]}
                        designEffect={designEffects?.[BLINKY_TRACKBALL_CONTROL.id]}
                        designMode={mode}
                        onClick={trackballClick}
                        calibrationActive={mode === 'calibration'}
                        compact={compact}
                    />
                )}
                {showP3P4 && <div />} {/* Empty center cell for 4P */}
                <PlayerGroup
                    player={2}
                    layout={BUTTON_LAYOUTS.p2}
                    buttonColors={resolvedColors}
                    blinkingButton={blinkingButton}
                    mode={mode}
                    designControls={designIndex?.controls}
                    designEffects={designEffects}
                    compact={compact}
                    onButtonClick={onButtonClick}
                />
            </div>
        </div>
    )
}
