import React, { useEffect, useState } from 'react'

async function fetchModes() {
    const response = await fetch('/api/local/gunner/modes', {
        headers: {
            'x-scope': 'state',
            'x-panel': 'gunner',
        },
    })
    if (!response.ok) throw new Error('Mode registry unavailable')
    return response.json()
}

export default function RetroModesTab() {
    const [modes, setModes] = useState([])
    const [selectedMode, setSelectedMode] = useState(null)
    const [error, setError] = useState(null)

    useEffect(() => {
        let alive = true
        fetchModes()
            .then((result) => {
                if (!alive) return
                const items = Array.isArray(result?.modes) ? result.modes : []
                setModes(items)
                setSelectedMode(items[0] || null)
            })
            .catch((err) => {
                if (!alive) return
                setError(err?.message || 'Mode registry unavailable')
            })
        return () => { alive = false }
    }, [])

    return (
        <div className="gunner-retro">
            <div className="gunner-retro__engines">
                {modes.length ? modes.map((mode) => (
                    <button
                        key={mode.key}
                        className={`gunner-retro__engine-card${selectedMode?.key === mode.key ? ' gunner-retro__engine-card--selected' : ''}`}
                        onClick={() => setSelectedMode(mode)}
                    >
                        <span className="gunner-retro__engine-icon">MODE</span>
                        <span className="gunner-retro__engine-name">{mode.name}</span>
                    </button>
                )) : (
                    <div className="gunner-tab-placeholder">{error || 'Loading Gunner mode registry...'}</div>
                )}
            </div>

            <div className="gunner-retro__details">
                <div className="gunner-retro__mode-panel">
                    <h4 className="gunner-info-panel__title">MODE GUIDANCE</h4>
                    <div className="gunner-retro__detail-row">
                        <span>Selected:</span>
                        <span className="gunner-retro__detail-value">{selectedMode?.name || 'None'}</span>
                    </div>
                    <div className="gunner-retro__detail-row">
                        <span>Recommended Hardware:</span>
                        <span className="gunner-retro__detail-value">Retro Shooter</span>
                    </div>
                    <p className="gunner-retro__description">
                        {selectedMode?.description || 'Mode registry has not returned a selected mode.'}
                    </p>
                </div>

                <div className="gunner-retro__filter-panel">
                    <div className="gunner-retro__filter-preview">
                        <h4 className="gunner-info-panel__title">FEATURE CHECK</h4>
                        <div className="gunner-tab-placeholder">
                            {(selectedMode?.features_recommended || []).length
                                ? `Recommended features: ${selectedMode.features_recommended.join(', ')}`
                                : 'No special hardware feature requirement is recorded for this mode.'}
                        </div>
                    </div>
                    <div className="gunner-retro__filter-controls">
                        <h4 className="gunner-info-panel__title">V1 BOUNDARY</h4>
                        <div className="gunner-tab-placeholder">
                            Gunner reads mode guidance in V1. Emulator file writes stay disabled until a typed owner capability exists.
                        </div>
                    </div>
                </div>
            </div>
        </div>
    )
}
