import React, { useEffect, useState } from 'react'
import { listProfiles } from '../../services/gunnerClient'
import { useProfileContext } from '../../context/ProfileContext'

export default function ProfilesTab() {
    const { profile } = useProfileContext()
    const userId = profile?.userId || profile?.activeActor?.profile_id || 'guest'
    const [profiles, setProfiles] = useState([])
    const [selectedProfile, setSelectedProfile] = useState(null)
    const [loading, setLoading] = useState(false)
    const [error, setError] = useState(null)

    useEffect(() => {
        let alive = true
        setLoading(true)
        setError(null)
        listProfiles({ userId })
            .then((result) => {
                if (!alive) return
                const items = Array.isArray(result?.profiles) ? result.profiles : []
                setProfiles(items)
                setSelectedProfile(items[0] || null)
            })
            .catch((err) => {
                if (!alive) return
                setProfiles([])
                setSelectedProfile(null)
                setError(err?.message || 'Profile list unavailable')
            })
            .finally(() => {
                if (alive) setLoading(false)
            })
        return () => { alive = false }
    }, [userId])

    return (
        <div className="gunner-profiles">
            <div className="gunner-profiles__list">
                <h4 className="gunner-profiles__list-title">LOCAL CALIBRATION PROFILES</h4>
                {loading ? (
                    <div className="gunner-tab-placeholder">Loading local profiles...</div>
                ) : profiles.length ? profiles.map((item) => (
                    <button
                        key={`${item.user_id}-${item.game}`}
                        className={`gunner-profiles__item${selectedProfile?.game === item.game ? ' gunner-profiles__item--selected' : ''}`}
                        onClick={() => setSelectedProfile(item)}
                    >
                        <span className="gunner-profiles__item-icon">GUN</span>
                        <div className="gunner-profiles__item-info">
                            <span className="gunner-profiles__item-name">{item.game || 'Default'}</span>
                            <span className="gunner-profiles__item-date">{item.updated_at || item.created_at || 'No timestamp'}</span>
                        </div>
                    </button>
                )) : (
                    <div className="gunner-tab-placeholder">
                        No local Gunner calibration profile is saved for {userId}.
                    </div>
                )}
                {error && <div className="gunner-tab-placeholder">{error}</div>}
            </div>

            <div className="gunner-profiles__detail">
                <div className="gunner-profiles__detail-header">
                    <h2 className="gunner-profiles__detail-title">
                        {(selectedProfile?.game || 'NO PROFILE').toUpperCase()}
                    </h2>
                </div>

                <div className="gunner-profiles__config-area">
                    <div className="gunner-profiles__config-grid">
                        <h4 className="gunner-info-panel__title">PROFILE TRUTH</h4>
                        <div className="gunner-profiles__config-row">
                            <span className="gunner-profiles__config-label">Owner:</span>
                            <span className="gunner-profiles__config-value">{selectedProfile?.user_id || userId}</span>
                        </div>
                        <div className="gunner-profiles__config-row">
                            <span className="gunner-profiles__config-label">Source:</span>
                            <span className="gunner-profiles__config-value">{selectedProfile?.source || 'none'}</span>
                        </div>
                        <div className="gunner-profiles__config-row">
                            <span className="gunner-profiles__config-label">Hardware Sync:</span>
                            <span className="gunner-profiles__config-value">Not wired in V1</span>
                        </div>
                    </div>

                    <div className="gunner-profiles__schematic">
                        <div className="gunner-tab-placeholder">
                            Calibration profiles are local cabinet files. Gunner does not push settings into Retro Shooter hardware in V1.
                        </div>
                    </div>
                </div>
            </div>
        </div>
    )
}
