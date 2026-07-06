import React from 'react'

/**
 * GunnerHeader - title bar with current detector and readiness evidence.
 */
export default function GunnerHeader({ readiness = null }) {
    const status = String(readiness?.status || 'unknown').toUpperCase()
    const detectorAuthority = readiness?.evidence
        ?.find?.((item) => item?.id === 'gunner.detector')
        ?.details?.detector_status?.authority || 'registry'

    return (
        <header className="gunner-header">
            <div className="gunner-header__title-row">
                <h1 className="gunner-header__title">
                    <span className="cyan">GUNNER:</span>{' '}
                    <span className="pink">RETRO SHOOTER</span>{' '}
                    <span className="cyan">CONTROL CENTER</span>
                </h1>
                <div className="gunner-header__dots">
                    <div className="gunner-header__dot gunner-header__dot--pink" />
                    <div className="gunner-header__dot gunner-header__dot--cyan" />
                    <div className="gunner-header__dot gunner-header__dot--green" />
                </div>
            </div>
            <div className="gunner-header__status-row">
                <span>Detector: <span className="value-cyan">{detectorAuthority}</span></span>
                <span className="separator">|</span>
                <span>Readiness: <span className="value-green">{status}</span></span>
            </div>
        </header>
    )
}
