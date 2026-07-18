import React from 'react'

const panelCard = (active) => ({
    padding: '20px',
    background: active ? '#1a0a2e' : '#0f0f0f',
    borderRadius: '8px',
    border: active ? '2px solid #10b981' : '1px solid #9333ea',
    transition: 'all 0.3s ease'
})

const CalibrationTab = ({
    WiringWizard,
    wizardState,
    setWizardState,
    cabinetPlayerCount,
    handleWizardMapButton,
    showToast,
    channelState,
    ArcadePanelPreview,
    mappingForm,
    currentActiveButtons,
    toggleLED,
    finishCalibration,
    cancelCalibration
}) => (
    <div style={{
        padding: '24px',
        overflowY: 'auto',
        display: 'grid',
        gridTemplateColumns: '1fr 1fr',
        gap: '24px'
    }}>
        <div>
            <WiringWizard
                wizardState={wizardState}
                onStateChange={setWizardState}
                numPlayers={cabinetPlayerCount}
                onMapButton={handleWizardMapButton}
                onComplete={finishCalibration}
                onCancel={cancelCalibration}
            />

            <div style={{
                marginTop: '24px',
                padding: '20px',
                background: '#0f0f0f',
                borderRadius: '8px',
                border: '1px solid #7c3aed'
            }}>
                <div style={{
                    fontSize: '16px',
                    fontWeight: '700',
                    color: '#9333ea',
                    marginBottom: '12px'
                }}>
                    Current LED Channel Mappings
                </div>
                <p style={{ color: '#9ca3af', fontSize: '13px' }}>
                    {Object.keys(channelState.channels || {}).length > 0
                        ? `${Object.keys(channelState.channels).length} control(s) mapped`
                        : 'No mappings configured. Use the wizard above to create mappings.'}
                </p>
            </div>
        </div>

        <div>
            <div style={panelCard(wizardState.isActive)}>
                <div style={{
                    fontSize: '16px',
                    fontWeight: '700',
                    color: wizardState.isActive ? '#10b981' : '#9333ea',
                    marginBottom: '16px'
                }}>
                    {wizardState.isActive ? 'Click the Matching GUI Control' : 'Arcade Panel Preview'}
                </div>

                {wizardState.isActive && (
                    <div style={{
                        marginBottom: '16px',
                        padding: '12px',
                        background: 'rgba(16, 185, 129, 0.15)',
                        borderRadius: '8px',
                        textAlign: 'center',
                        color: '#34d399',
                        fontSize: '14px',
                        fontWeight: '600'
                    }}>
                        Find the flashing control, then click that same control here. For RGB, click it once for red, again for green, and again for blue. The next output advances automatically.
                    </div>
                )}

                <ArcadePanelPreview
                    mappingForm={mappingForm}
                    activeButtons={currentActiveButtons}
                    playerCount={cabinetPlayerCount}
                    showLabels={true}
                    onButtonClick={(player, button) => {
                        const buttonId = `p${player}.${button}`
                        if (wizardState.isActive) {
                            handleWizardMapButton(buttonId)
                        } else {
                            toggleLED(player, button)
                        }
                    }}
                    onTrackballClick={wizardState.isActive ? () => handleWizardMapButton('trackball') : undefined}
                    onAuxiliaryControlClick={wizardState.isActive ? handleWizardMapButton : undefined}
                />
            </div>
        </div>
    </div>
)

export default CalibrationTab
