import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from '@jest/globals';

const __filename = fileURLToPath(import.meta.url);
const repoRoot = path.resolve(path.dirname(__filename), '..', '..');

function readSource(...segments) {
  return fs.readFileSync(path.join(repoRoot, ...segments), 'utf8');
}

describe('Gunner appliance-grade frontend contracts', () => {
  const panel = readSource('frontend', 'src', 'components', 'gunner', 'GunnerPanel.jsx');
  const devicesTab = readSource('frontend', 'src', 'components', 'gunner', 'DevicesTab.jsx');
  const sensorGrid = readSource('frontend', 'src', 'components', 'gunner', 'SensorGrid.jsx');
  const calibrationTab = readSource('frontend', 'src', 'components', 'gunner', 'CalibrationTab.jsx');
  const profilesTab = readSource('frontend', 'src', 'components', 'gunner', 'ProfilesTab.jsx');
  const retroModesTab = readSource('frontend', 'src', 'components', 'gunner', 'RetroModesTab.jsx');
  const contextAssembler = readSource('frontend', 'src', 'components', 'gunner', 'gunnerContextAssembler.js');
  const client = readSource('frontend', 'src', 'services', 'gunnerClient.js');

  it('loads Gunner readiness and diagnose context from canonical routes', () => {
    expect(client).toContain('getReadiness');
    expect(client).toContain('/readiness');
    expect(client).toContain('/diagnose');
    expect(contextAssembler).toContain('/api/local/gunner/readiness');
    expect(contextAssembler).toContain('/api/local/gunner/diagnose');
    expect(panel).toContain('refreshReadiness');
  });

  it('keeps the scan and sensor UI truthful when evidence is absent', () => {
    expect(devicesTab).toContain('Sensor Evidence');
    expect(devicesTab).toContain('Sensors: not measured');
    expect(sensorGrid).toContain('Not measured');
    expect(sensorGrid).toContain("status: 'unknown'");
    expect(panel).not.toContain('Golden Baseline: Active');
    expect(devicesTab).not.toContain('Golden Baseline');
  });

  it('uses a guided local 9-point calibration flow without hardware sync claims', () => {
    expect(calibrationTab).toContain('CALIBRATION_POINTS');
    expect(calibrationTab).toContain('guided_ui_no_raw_trigger_telemetry');
    expect(calibrationTab).toContain('Save Local Profile');
    expect(calibrationTab).toContain('hardware_synced: false');
    expect(calibrationTab).toContain('submitCalibration');
    expect(calibrationTab).not.toContain('Sync to Gun');
  });

  it('loads local profiles and removes fake fleet optimization actions', () => {
    expect(profilesTab).toContain('listProfiles');
    expect(profilesTab).toContain('Not wired in V1');
    expect(profilesTab).not.toContain('Sync to Gun');
    expect(retroModesTab).toContain('/api/local/gunner/modes');
    expect(retroModesTab).toContain('Gunner reads mode guidance in V1');
    expect(retroModesTab).not.toContain('Optimize Fleet');
  });
});
