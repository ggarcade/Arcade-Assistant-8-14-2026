import React, { useEffect, useMemo, useRef } from 'react';
import { useProfileContext } from '../../context/ProfileContext';

function formatPlayerPosition(value) {
    const text = String(value || '').trim();
    if (!text) return '';
    return text.toUpperCase().startsWith('P') ? text.toUpperCase() : `P${text}`;
}

export function ProfileBadge({ visible = true }) {
    const { profile, loading, error } = useProfileContext();
    const loggedErrorRef = useRef(null);

    useEffect(() => {
        if (!error) {
            loggedErrorRef.current = null;
            return;
        }
        if (loggedErrorRef.current === error) return;
        loggedErrorRef.current = error;
        console.warn('[ProfileBadge] ProfileContext could not load the session badge.', error);
    }, [error]);

    const statusLabel = useMemo(() => {
        if (error) return 'Profile unavailable';
        if (loading) return 'Profile loading';

        const displayName = String(profile?.displayName || '').trim() || 'Guest';
        const playerPosition = formatPlayerPosition(
            profile?.preferences?.playerPosition
            || profile?.playerPosition
            || profile?.activeActor?.seat
        );

        return playerPosition ? `${playerPosition} / ${displayName}` : displayName;
    }, [error, loading, profile]);

    if (!visible) return null;

    return (
        <div className="eb-mode-row" aria-label={`Session profile: ${statusLabel}`}>
            <span className="eb-mode-row__pill">Session</span>
            <span className="eb-mode-row__status">{statusLabel}</span>
        </div>
    );
}

export default ProfileBadge;
