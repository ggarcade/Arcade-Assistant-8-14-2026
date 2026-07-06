/*
 * Owner: Core Engineering Bay / Diagnostic Mode
 * Purpose: Read-only smoke test for persona diagnostic context wiring.
 * Verifies: EngineeringBaySidebar passes extraContext, forced diagnostic mode
 * is honored, and Vicky/Blinky/Gunner expose read-only context assemblers.
 * Safety: READ_ONLY, DIAGNOSTIC_ONLY. This script must not write files,
 * mutate runtime state, launch emulators, touch hardware, or require external
 * hard-drive folders. Keep it scoped to Engineering Bay context contracts.
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const read = (path) => readFileSync(resolve(root, path), 'utf8');

const checks = [
  {
    name: 'EngineeringBaySidebar sends extraContext to persona chat endpoints',
    file: 'frontend/src/panels/_kit/EngineeringBaySidebar.jsx',
    patterns: [
      /body:\s*JSON\.stringify\(\{\s*persona:\s*personaId,\s*message,\s*history,\s*isDiagnosisMode,\s*extraContext\s*\}\)/s,
      /buildGreeting:\s*persona\.buildGreeting/,
      /exitMessage:\s*persona\.exitMessage/,
      /forcedActive:\s*Boolean\(persona\.diagPermanent\)/,
    ],
  },
  {
    name: 'useDiagnosisMode honors forcedActive and refreshes context',
    file: 'frontend/src/hooks/useDiagnosisMode.js',
    patterns: [
      /forcedActive\s*=\s*false/,
      /if \(!forcedActive\) return undefined;/,
      /refreshContext\(\);[\s\S]*startContextRefresh\(\);/,
      /if \(forcedActive \|\| !diagMode/,
    ],
  },
  {
    name: 'Vicky is wired to read-only diagnosis context',
    file: 'frontend/src/panels/voice/VoicePanel.jsx',
    patterns: [
      /assembleVickyContext/,
      /buildVickyGreeting/,
      /contextAssembler=\{vickyContextAssembler\}/,
    ],
  },
  {
    name: 'Blinky is wired to read-only diagnosis context',
    file: 'frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx',
    patterns: [
      /assembleBlinkyContext/,
      /buildBlinkyGreeting/,
      /contextAssembler=\{blinkyContextAssembler\}/,
    ],
  },
  {
    name: 'Gunner is wired to read-only diagnosis context',
    file: 'frontend/src/components/gunner/GunnerPanel.jsx',
    patterns: [
      /assembleGunnerContext/,
      /buildGunnerGreeting/,
      /contextAssembler=\{gunnerContextAssembler\}/,
    ],
  },
];

const failures = [];

for (const check of checks) {
  const text = read(check.file);
  for (const pattern of check.patterns) {
    if (!pattern.test(text)) {
      failures.push(`${check.name}: missing ${pattern}`);
    }
  }
}

for (const file of [
  'frontend/src/panels/voice/vickyContextAssembler.js',
  'frontend/src/components/led-blinky/blinkyContextAssembler.js',
  'frontend/src/components/gunner/gunnerContextAssembler.js',
]) {
  const text = read(file);
  if (!/export async function assemble/.test(text)) {
    failures.push(`${file}: missing exported assembler`);
  }
  if (!/scope:\s*'state'/.test(text)) {
    failures.push(`${file}: context fetches must use state scope`);
  }
}

if (failures.length) {
  console.error('Engineering diagnosis context smoke failed:');
  failures.forEach((failure) => console.error(`- ${failure}`));
  process.exit(1);
}

console.log('Engineering diagnosis context smoke passed.');
