/**
 * DiagnosisToggle.jsx
 * ---------------------------------------------------------------
 * Shared pill toggle that switches between Standard and Diagnosis
 * Mode. Designed for all engineering panels (Chuck, Wizard, Blinky,
 * Gunner, Doc, Vicky).
 *
 * Visual: amber track when active, neutral when inactive.
 * Shows a spinner state during the context-assembly transition.
 *
 * Props:
 *   active          - boolean, whether Diagnosis Mode is on
 *   disabled        - boolean, disables the toggle entirely
 *   isTransitioning - boolean, shows loading state during context fetch
 *   onToggle        - callback fired when user clicks the toggle
 *   label           - optional custom label pair { on: string, off: string }
 */

import React from 'react';
import './DiagnosisToggle.css';

export function DiagnosisToggle({
    active,
    disabled,
    isTransitioning,
    onToggle,
    label,
}) {
    const activeLabel = label?.on || 'Diagnosis';
    const inactiveLabel = label?.off || 'Standard';

    return (
        <button
            type="button"
            className={[
                'diag-toggle',
                active ? 'diag-toggle--active' : '',
                isTransitioning ? 'diag-toggle--transitioning' : '',
            ].join(' ').trim()}
            onClick={onToggle}
            disabled={disabled || isTransitioning}
            aria-pressed={active}
            title={active ? 'Exit Diagnosis Mode' : 'Enter Diagnosis Mode'}
        >
            <span className="diag-toggle__track">
                <span className="diag-toggle__thumb" />
            </span>
            <span className="diag-toggle__label">
                {isTransitioning ? 'Loading...' : active ? activeLabel : inactiveLabel}
            </span>
        </button>
    );
}

DiagnosisToggle.displayName = 'DiagnosisToggle';
