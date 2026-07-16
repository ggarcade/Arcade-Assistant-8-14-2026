import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf-8')

test('Blinky capability actions are executable by the shared sidebar', () => {
  const sidebar = read('../../../panels/_kit/EngineeringBaySidebar.jsx')
  const panel = read('../LEDBlinkyPanelNew.jsx')

  assert.match(sidebar, /endsWith\('_capability_action'\)/)
  assert.match(panel, /type !== 'blinky_capability_action'/)
  assert.match(panel, /autoExecuteCapabilityAction=\{shouldAutoExecuteBlinkyCapability\}/)
})

test('LED orientation wizard prefers cabinet input with screen fallback wording', () => {
  const hook = read('../../../hooks/useLEDCalibrationWizard.js')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const calibrationTab = read('../CalibrationTab.jsx')

  const combined = `${hook}\n${panel}\n${calibrationTab}`
  assert.match(combined, /Press the lit cabinet control/i)
  assert.match(combined, /on-screen fallback/i)
  assert.match(combined, /\/api\/local\/controller\/input\/start/)
  assert.match(combined, /\/api\/local\/controller\/input\/latest/)
})

test('LED Device Doctor is wired as a user-triggered repair flow', () => {
  const client = read('../../../services/ledBlinkyClient.js')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const hardwareTab = read('../HardwareTab.jsx')
  const context = read('../blinkyContextAssembler.js')

  assert.match(client, /device-doctor\/status/)
  assert.match(client, /device-doctor\/repair/)
  assert.match(panel, /getLEDDeviceDoctorStatus/)
  assert.match(panel, /repairLEDDeviceDoctor/)
  assert.match(hardwareTab, /LED-Wiz Device Doctor/)
  assert.match(hardwareTab, /Repair LEDBlinky Detection/)
  assert.match(hardwareTab, /repair_available/)
  assert.match(context, /Windows sees LED-Wiz Unit/)
})

test('Blinky appliance actions use mounted local LED routes and one capability schema', () => {
  const prompt = read('../../../../../prompts/blinky.prompt')
  const knowledge = read('../../../../../prompts/blinky_knowledge.md')
  const constitution = read('../../../../../backend/services/blinky_constitution.py')

  const combined = `${prompt}\n${knowledge}\n${constitution}`
  assert.match(combined, /blinky_capability_action/)
  assert.match(combined, /led\.game_profile\.read/)
  assert.match(combined, /led\.roll_call/)
  assert.match(combined, /led\.blinky_export\.status/)
  assert.match(combined, /led\.blinky_export\.sync/)
  assert.match(combined, /led\.device_doctor\.repair/)
  assert.match(combined, /led\.diagnostic_proof\.start/)
  assert.match(combined, /led\.diagnostic_proof\.record/)
  assert.match(combined, /led\.diagnostic_proof\.history/)
  assert.match(combined, /\/api\/local\/led\/appliance-readiness/)
  assert.match(combined, /\/api\/local\/led\/diagnostics\/proof\/pulse/)
  assert.doesNotMatch(combined, /\/api\/led\//)
  assert.doesNotMatch(combined, /"endpoint"\s*:/)
  assert.doesNotMatch(combined, /"type"\s*:\s*"led_config_fix"/)
  assert.doesNotMatch(combined, /Allowed LED action-card endpoints/)
})

test('LED client exposes appliance readiness, export sync, and confirmed voice headers', () => {
  const client = read('../../../services/ledBlinkyClient.js')

  assert.match(client, /getLEDApplianceReadiness/)
  assert.match(client, /appliance-readiness/)
  assert.match(client, /getLEDBlinkyExportStatus/)
  assert.match(client, /BLINKY_BASE = '\/api\/local\/blinky'/)
  assert.match(client, /BLINKY_BASE\}\/translator-status/)
  assert.match(client, /syncLEDBlinkyExport/)
  assert.match(client, /BLINKY_BASE\}\/translate/)
  assert.match(client, /x-aa-voice-confirmed/)
  assert.match(client, /pulseLEDDiagnosticProof/)
  assert.match(client, /recordLEDDiagnosticProofResult/)
  assert.match(client, /getLEDDiagnosticProofHistory/)
  assert.match(client, /diagnostics\/proof\/pulse/)
  assert.match(client, /diagnostics\/proof\/result/)
  assert.match(client, /diagnostics\/proof\/history/)
})

test('LED panel dispatcher handles easy-win appliance capabilities', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')

  assert.match(panel, /led\.appliance_readiness/)
  assert.match(panel, /led\.game_profile\.read/)
  assert.match(panel, /led\.roll_call/)
  assert.match(panel, /led\.blinky_export\.status/)
  assert.match(panel, /led\.blinky_export\.sync/)
  assert.match(panel, /led\.device_doctor\.repair/)
  assert.match(panel, /led\.diagnostic_proof\.start/)
  assert.match(panel, /led\.diagnostic_proof\.record/)
  assert.match(panel, /led\.diagnostic_proof\.history/)
  assert.match(panel, /pendingAction/)
  assert.match(panel, /voiceConfirmed/)
  assert.match(panel, /mode === 'voice' && !voiceConfirmed/)
})

test('Blinky panel separates software readiness from physical LED proof', () => {
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const hardwareTab = read('../HardwareTab.jsx')
  const context = read('../blinkyContextAssembler.js')

  const combined = `${panel}\n${hardwareTab}\n${context}`
  assert.match(combined, /LED-Wiz Detected/)
  assert.match(combined, /physical output proof remains pending downstairs/i)
  assert.match(combined, /Software Readiness \/ Physical Proof/)
  assert.match(combined, /physicalValidationStatus/)
  assert.match(combined, /software_ready_physical_pending/)
  assert.doesNotMatch(combined, /No physical LED controller is attached\. Preview and tests stay honest but virtual\./)
})

test('Blinky diagnostic proof mode records spoken visual evidence without GUI changes', () => {
  const sidebar = read('../../../panels/_kit/EngineeringBaySidebar.jsx')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const context = read('../blinkyContextAssembler.js')
  const prompt = read('../../../../../prompts/blinky.prompt')
  const knowledge = read('../../../../../prompts/blinky_knowledge.md')

  const combined = `${sidebar}\n${panel}\n${context}\n${prompt}\n${knowledge}`
  assert.match(sidebar, /BLINKY_PROOF_RESULT_PHRASES/)
  assert.match(sidebar, /resolveBlinkyProofObservedResult/)
  assert.match(sidebar, /led\.diagnostic_proof\.record/)
  assert.match(sidebar, /observedResult/)
  assert.match(sidebar, /spokenPhrase/)
  assert.match(context, /diagnostics\/proof\/history\?limit=8/)
  assert.match(prompt, /operator visually confirmed/)
  assert.match(knowledge, /does not edit mappings, profiles, or LEDBlinky configuration/)
  assert.doesNotMatch(combined, /\bcamera\b/i)
  assert.doesNotMatch(combined, /current[-_ ]sense/i)
})

test('Blinky voice confirmation is phrase-based and does not add keyboard shortcuts', () => {
  const sidebar = read('../../../panels/_kit/EngineeringBaySidebar.jsx')
  const panel = read('../LEDBlinkyPanelNew.jsx')
  const client = read('../../../services/ledBlinkyClient.js')
  const context = read('../blinkyContextAssembler.js')
  const prompt = read('../../../../../prompts/blinky.prompt')

  const combined = `${sidebar}\n${panel}\n${client}\n${context}\n${prompt}`
  assert.match(sidebar, /BLINKY_CONFIRM_PHRASES/)
  assert.match(sidebar, /BLINKY_CANCEL_PHRASES/)
  assert.match(sidebar, /confirmed: true/)
  assert.match(sidebar, /voiceConfirmed: true/)
  assert.match(sidebar, /persona\.id === 'blinky'/)
  assert.doesNotMatch(combined, /addEventListener\(['"]key(?:down|up)/i)
  assert.doesNotMatch(combined, /accessKey\s*=/i)
  assert.doesNotMatch(combined, /\b(?:shortcut|hotkey|accelerator)\b/i)
})
