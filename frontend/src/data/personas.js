/**
 * Persona config contracts
 *
 * This module is the shared source for assistant chooser and PersonaDock
 * metadata. EngineeringBaySidebar persona configs still live beside their
 * panels, but their expected shape is documented here so new personas have one
 * contract to check before they are wired into shared UI.
 *
 * assistantPersonas entries:
 * - Required: id, name, role, summary, hero, avatar.
 * - Optional: dockName, when the slide-out dock needs a shorter label.
 *
 * dockPersonas entries:
 * - Derived from assistantPersonas; do not maintain a second manual list.
 *
 * EngineeringBayPersonaConfig entries:
 * - Required: id, name, icon, accentColor, accentGlow, scannerLabel,
 *   voiceProfile or voiceId, chatEndpoint, buildGreeting, exitMessage,
 *   emptyHint, and chips.
 * - chips must use { id, label, prompt } so ContextChips can send the prompt.
 * - Optional: icon2, avatar, diagPermanent, diagLabel, showDiagnosisToggle,
 *   and sessionAudience.
 * - micHandlers, capability action handlers, and diagnostic refs are
 *   EngineeringBaySidebar props, not persona config fields.
 */
export const assistantPersonas = [
  {
    id: 'launchbox',
    name: 'LaunchBox LoRa',
    role: 'AI Agent: LoRa',
    summary: 'Launch retro titles, manage playlists, and import content sources.',
    hero: '/lora-hero.png',
    avatar: '/lora-avatar.jpeg'
  },
  {
    id: 'dewey',
    name: 'Dewey AI Assistant',
    dockName: 'Dewey',
    role: 'AI Agent: Dewey',
    summary: 'Ask questions, browse manuals, and get step-by-step repair help.',
    hero: '/dewey-hero.png',
    avatar: '/dewey-avatar.jpeg'
  },
  {
    id: 'scorekeeper',
    name: 'ScoreKeeper Sam',
    role: 'AI Agent: Scorekeeper',
    summary: 'Track high scores, manage tournaments, and archive run histories.',
    hero: '/sam-hero.png',
    avatar: '/sam-avatar.jpeg'
  },
  {
    id: 'voice',
    name: 'Voice Assistant',
    role: 'AI Agent: Voice',
    summary: 'Hands-free control, speech input, and text-to-speech.',
    hero: '/voice-hero.png',
    avatar: '/vicky-avatar.jpeg'
  },
  {
    id: 'interface',
    name: 'Arcade Interface',
    role: 'Control Panel',
    summary: 'Unified arcade controls, overlays, and quick actions.',
    hero: '/chuck-hero.png',
    avatar: '/chuck-avatar.jpeg'
  },
  {
    id: 'controller-wizard',
    name: 'Console Controller Wizard',
    dockName: 'Console Wizard',
    role: 'AI Agent: Controls',
    summary: 'Emulator profiles and console controller mapping (NES/SNES/etc).',
    hero: '/wiz-hero.png',
    avatar: '/wiz-avatar.jpeg'
  },
  {
    id: 'led',
    name: 'LED Blinky',
    role: 'Lighting',
    summary: 'Game-aware button lighting and effects integrated with LaunchBox/MAME.',
    hero: '/led-hero.png',
    avatar: '/led-avatar.jpeg'
  },
  {
    id: 'lightguns',
    name: 'Light Guns',
    role: 'Calibration',
    summary: 'Sinden/Gun4IR setup, auto-calibration, and CRT-friendly profiles.',
    hero: '/lightguns-hero.png',
    avatar: '/gunner-avatar.jpeg'
  },
  {
    id: 'health',
    name: 'System Health Integration',
    dockName: 'System Health',
    role: 'System',
    summary: 'Monitor drives, builds, emulators, and configs in real time.',
    hero: '/doc-hero.png',
    avatar: '/doc-avatar.jpeg'
  }
]

export const dockPersonas = assistantPersonas.map(({ id, name, dockName, avatar }) => ({
  id,
  name: dockName || name,
  avatar
}))
