/**
 * ColorPalette - Arcade-themed color swatch picker for Design Mode.
 *
 * Renders a row of 12 color circles with glow effects.
 * Includes fill-all, clear, and local-draft save/load controls.
 */
import React, { useEffect, useState } from 'react'

const ColorPalette = ({
    colors = [],
    selectedColor,
    onColorSelect,
    onFillAll,
    onClearAll,
    onSaveProfile,
    onLoadProfile,
    onDeleteProfile,
    onTryDesign,
    onBackToEditing,
    onUseWithBlinky,
    onStartCabinetTry,
    onStopCabinetTry,
    profileNames = [],
    activeProfileName,
    hasChanges,
    isCapturingDesign = false,
    draftReady = false,
    previewMode = false,
    physicalPreviewMessage = '',
    cabinetTryReady = false,
    cabinetTryStatus = 'idle',
    cabinetTryRemainingSeconds = 0,
    cabinetTryError = '',
    cabinetTryCanStop = false,
    editingLocked = false,
    effectCatalog = [],
    effectTargets = [],
    effectAssignments = [],
    effectCatalogMessage = '',
    onApplyEffect,
}) => {
    const [showProfileMenu, setShowProfileMenu] = useState(false)
    const [showEffectMenu, setShowEffectMenu] = useState(false)
    const [newProfileName, setNewProfileName] = useState('')
    const [selectedEffectTarget, setSelectedEffectTarget] = useState(
        effectTargets[0]?.id || 'whole_design'
    )
    const cabinetTryBusy = cabinetTryStatus === 'checking'
        || cabinetTryStatus === 'restoring'
        || (cabinetTryStatus === 'starting' && !cabinetTryCanStop)
    const cabinetTrySeconds = Math.max(0, Math.ceil(Number(cabinetTryRemainingSeconds) || 0))
    const cabinetTryButtonLabel = cabinetTryStatus === 'checking'
        ? 'Checking cabinet\u2026'
        : cabinetTryStatus === 'starting'
            ? cabinetTryCanStop
                ? `Stop cabinet Try \u2014 ${cabinetTrySeconds}s`
                : 'Starting cabinet Try\u2026'
            : cabinetTryStatus === 'running'
                ? `Stop cabinet Try \u2014 ${cabinetTrySeconds}s`
                : cabinetTryStatus === 'restoring'
                    ? 'Returning to DEFAULT\u2026'
                    : cabinetTryStatus === 'error' && cabinetTryCanStop
                        ? 'Retry return to DEFAULT'
                        : cabinetTryStatus === 'error'
                            ? 'Recheck cabinet Try'
                            : 'Try on cabinet \u2014 15s'

    useEffect(() => {
        if (!effectTargets.some(target => target.id === selectedEffectTarget)) {
            setSelectedEffectTarget(effectTargets[0]?.id || 'whole_design')
        }
    }, [effectTargets, selectedEffectTarget])

    useEffect(() => {
        if (!editingLocked) return
        setShowEffectMenu(false)
        setShowProfileMenu(false)
    }, [editingLocked])

    const handleSave = () => {
        if (newProfileName.trim()) {
            onSaveProfile(newProfileName.trim())
            setNewProfileName('')
            setShowProfileMenu(false)
        }
    }

    return (
        <div className={`color-palette${previewMode ? ' color-palette--preview' : ''}`}>
            <div className="color-palette__header">
                <div>
                    <div className="color-palette__eyebrow">
                        {previewMode ? 'DESIGN PREVIEW' : 'DESIGN TOOLS'}
                    </div>
                    <div className="color-palette__title">
                        {previewMode
                            ? 'Inspect this frozen design, then choose where Blinky should use it.'
                            : 'Paint the cabinet, preview it, then tell Blinky where it belongs.'}
                    </div>
                </div>
                {(previewMode || draftReady) && (
                    <span className="color-palette__draft-status" role="status">
                        {previewMode ? 'Not saved' : 'Draft ready'}
                    </span>
                )}
            </div>

            {!previewMode && <div className="color-palette__swatches">
                {colors.map((color) => (
                    <button
                        type="button"
                        key={color.id}
                        className={`color-palette__swatch ${selectedColor === color.hex ? 'color-palette__swatch--active' : ''}`}
                        style={{
                            backgroundColor: color.hex,
                            boxShadow:
                                selectedColor === color.hex
                                    ? `0 0 12px ${color.hex}, 0 0 24px ${color.hex}40`
                                    : 'none',
                        }}
                        onClick={() => onColorSelect(color.hex)}
                        disabled={editingLocked}
                        title={color.label}
                    >
                        {selectedColor === color.hex && (
                            <span className="color-palette__check">OK</span>
                        )}
                    </button>
                ))}
            </div>}

            <div className="color-palette__actions">
                {!previewMode && onTryDesign && (
                    <button
                        type="button"
                        className="color-palette__action-btn color-palette__action-btn--preview"
                        onClick={onTryDesign}
                        disabled={editingLocked || !hasChanges || isCapturingDesign}
                        title="Freeze and inspect this design without saving it or changing cabinet lights"
                    >
                        Try this design
                    </button>
                )}
                {onStartCabinetTry && (
                    <button
                        type="button"
                        className="color-palette__action-btn color-palette__action-btn--blinky"
                        onClick={cabinetTryCanStop ? onStopCabinetTry : onStartCabinetTry}
                        disabled={cabinetTryBusy || (!cabinetTryCanStop && !cabinetTryReady)}
                        title="Light this design on the cabinet for 15 seconds, then return to neutral DEFAULT. This does not publish the design."
                        aria-describedby="cabinet-try-help"
                    >
                        {cabinetTryButtonLabel}
                    </button>
                )}
                {previewMode && onBackToEditing && (
                    <button
                        type="button"
                        className="color-palette__action-btn"
                        onClick={onBackToEditing}
                        disabled={editingLocked}
                    >
                        Back to editing
                    </button>
                )}
                {previewMode && onUseWithBlinky && (
                    <button
                        type="button"
                        className="color-palette__action-btn color-palette__action-btn--blinky"
                        onClick={onUseWithBlinky}
                        disabled={editingLocked || isCapturingDesign}
                        title="Use this exact preview with a game or platform"
                    >
                        {isCapturingDesign ? 'Capturing…' : 'Use with Blinky…'}
                    </button>
                )}
                {!previewMode && (
                    <>
                        <button
                            type="button"
                            className="color-palette__action-btn"
                            onClick={onFillAll}
                            disabled={editingLocked}
                            title="Fill all buttons with selected color"
                        >
                            Fill All
                        </button>
                        <button
                            type="button"
                            className="color-palette__action-btn"
                            onClick={onClearAll}
                            disabled={editingLocked || !hasChanges}
                            title="Clear all custom colors"
                        >
                            Clear
                        </button>
                    </>
                )}

                {/* Stays reachable during Try on purpose: Static is the only
                    control that removes an assigned effect, and hiding it in
                    the one mode where the effect is being reviewed left no way
                    to clear it from where it was seen. */}
                {onApplyEffect && (
                    <div className="color-palette__effect-menu">
                        <button
                            type="button"
                            className={`color-palette__action-btn ${
                                effectAssignments.length > 0
                                    ? 'color-palette__action-btn--effects-active'
                                    : ''
                            }`}
                            onClick={() => {
                                setShowEffectMenu(previous => !previous)
                                setShowProfileMenu(false)
                            }}
                            disabled={editingLocked}
                            aria-expanded={showEffectMenu}
                            aria-haspopup="dialog"
                        >
                            Effects{effectAssignments.length ? ` (${effectAssignments.length})` : ''}
                        </button>
                        {showEffectMenu && (
                            <div
                                className="color-palette__effect-popover"
                                role="dialog"
                                aria-label="Design effects"
                            >
                                <div className="color-palette__effect-popover-header">
                                    <strong>Animate a group</strong>
                                    <button
                                        type="button"
                                        className="color-palette__effect-close"
                                        onClick={() => setShowEffectMenu(false)}
                                        aria-label="Close design effects"
                                    >
                                        ×
                                    </button>
                                </div>
                                <label className="color-palette__effect-field">
                                    <span>Target</span>
                                    <select
                                        value={selectedEffectTarget}
                                        onChange={event => setSelectedEffectTarget(event.target.value)}
                                        disabled={editingLocked}
                                    >
                                        {effectTargets.map(target => (
                                            <option key={target.id} value={target.id}>
                                                {target.label}
                                            </option>
                                        ))}
                                    </select>
                                </label>
                                <div className="color-palette__effect-grid">
                                    <button
                                        type="button"
                                        className="color-palette__effect-choice"
                                        onClick={() => onApplyEffect('static', selectedEffectTarget)}
                                        disabled={editingLocked}
                                    >
                                        Static
                                    </button>
                                    {effectCatalog.map(effect => (
                                        <button
                                            type="button"
                                            key={effect.effect_id}
                                            className="color-palette__effect-choice"
                                            onClick={() => onApplyEffect(
                                                effect.effect_id,
                                                selectedEffectTarget
                                            )}
                                            disabled={editingLocked}
                                        >
                                            {effect.label}
                                        </button>
                                    ))}
                                </div>
                                <div className="color-palette__effect-note" role="status">
                                    {effectCatalogMessage
                                        || 'Effects are visual until a reviewed Blinky publication is confirmed.'}
                                </div>
                            </div>
                        )}
                    </div>
                )}

                {!previewMode && <div className="color-palette__profile-menu">
                    <button
                        type="button"
                        className="color-palette__action-btn"
                        onClick={() => {
                            setShowProfileMenu(!showProfileMenu)
                            setShowEffectMenu(false)
                        }}
                        disabled={editingLocked}
                    >
                        Local Drafts {activeProfileName ? `(${activeProfileName})` : ''}
                    </button>

                    {showProfileMenu && (
                        <div className="color-palette__dropdown">
                            <div className="color-palette__dropdown-row">
                                <input
                                    className="color-palette__profile-input"
                                    placeholder="Draft name..."
                                    value={newProfileName}
                                    onChange={(event) => setNewProfileName(event.target.value)}
                                    onKeyDown={(event) => event.key === 'Enter' && handleSave()}
                                    disabled={editingLocked}
                                />
                                <button
                                    type="button"
                                    className="color-palette__dropdown-btn color-palette__dropdown-btn--save"
                                    onClick={handleSave}
                                    disabled={editingLocked || !newProfileName.trim() || !hasChanges}
                                >
                                    Save
                                </button>
                            </div>

                            {profileNames.length === 0 && (
                                <div className="color-palette__dropdown-empty">No local drafts</div>
                            )}
                            {profileNames.map((name) => (
                                <div key={name} className="color-palette__dropdown-row">
                                    <button
                                        type="button"
                                        className={`color-palette__dropdown-btn color-palette__dropdown-btn--load ${activeProfileName === name ? 'color-palette__dropdown-btn--active' : ''}`}
                                        onClick={() => {
                                            onLoadProfile(name)
                                            setShowProfileMenu(false)
                                        }}
                                        disabled={editingLocked}
                                    >
                                        {name}
                                    </button>
                                    <button
                                        type="button"
                                        className="color-palette__dropdown-btn color-palette__dropdown-btn--delete"
                                        onClick={() => onDeleteProfile(name)}
                                        disabled={editingLocked}
                                        title={`Delete "${name}"`}
                                    >
                                        X
                                    </button>
                                </div>
                            ))}
                        </div>
                    )}
                </div>}
            </div>
            {onStartCabinetTry && (
                <div
                    id="cabinet-try-help"
                    className="color-palette__preview-note"
                    role={cabinetTryStatus === 'error' ? 'alert' : 'status'}
                    aria-live={cabinetTryStatus === 'error' ? 'assertive' : 'polite'}
                >
                    {cabinetTryStatus === 'checking'
                        ? 'Checking whether a cabinet Try is already running.'
                        : cabinetTryStatus === 'starting'
                            ? 'Starting a 15-second cabinet Try. Nothing is being published.'
                            : cabinetTryStatus === 'running'
                                ? `Cabinet Try active \u2014 ${cabinetTrySeconds}s remaining. It will return to neutral DEFAULT without publishing.`
                                : cabinetTryStatus === 'restoring'
                                    ? 'Returning the cabinet to neutral DEFAULT. Nothing was published.'
                                    : cabinetTryStatus === 'restored'
                                        ? 'Cabinet returned to neutral DEFAULT. Nothing was published.'
                                        : cabinetTryStatus === 'error'
                                            ? `Cabinet Try error: ${cabinetTryError || 'The cabinet state could not be confirmed.'}`
                                            : 'Lights the cabinet for 15 seconds, then returns to neutral DEFAULT. This does not publish the design.'}
                </div>
            )}
            {previewMode && physicalPreviewMessage && (
                <div className="color-palette__preview-note" role="status">
                    {physicalPreviewMessage}
                </div>
            )}
        </div>
    )
}

export default ColorPalette
