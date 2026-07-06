import React from 'react'

const NOT_MEASURED_SENSORS = [
    { position: 'Top Left', status: 'unknown', signal: 'Not measured' },
    { position: 'Top Right', status: 'unknown', signal: 'Not measured' },
    { position: 'Bottom Left', status: 'unknown', signal: 'Not measured' },
    { position: 'Bottom Right', status: 'unknown', signal: 'Not measured' },
]

/**
 * SensorGrid - 2x2 quadrant sensor evidence display.
 */
export default function SensorGrid({ sensors = NOT_MEASURED_SENSORS }) {
    const visibleSensors = Array.isArray(sensors) && sensors.length ? sensors : NOT_MEASURED_SENSORS
    return (
        <div className="gunner-info-panel">
            <h4 className="gunner-info-panel__title">Sensor Grid</h4>
            <div className="gunner-sensor-grid">
                {visibleSensors.map((sensor, i) => (
                    <div key={i} className={`gunner-sensor-cell gunner-sensor-cell--${sensor.status}`}>
                        <div className="gunner-sensor-cell__icon">+</div>
                        <div className="gunner-sensor-cell__info">
                            <span className="gunner-sensor-cell__label">{sensor.position}:</span>
                            <span className="gunner-sensor-cell__status">{sensor.signal}</span>
                        </div>
                    </div>
                ))}
            </div>
        </div>
    )
}
