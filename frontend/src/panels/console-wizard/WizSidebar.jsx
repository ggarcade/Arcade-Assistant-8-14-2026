import './WizSidebar.css';
import { EngineeringBaySidebar } from '../_kit/EngineeringBaySidebar';
import { assembleWizContext } from './wizContextAssembler';
import { WIZ_CHIPS } from './wizChips';

// ── Wiz Persona (thin wrapper config) ────────────────────────────────────────
const WIZ_PERSONA = {
  id: 'wiz',
  name: 'WIZ',
  chips: WIZ_CHIPS,
  // Add any additional persona metadata here if EngineeringBaySidebar evolves
};

/**
 * Thin wrapper around the shared EngineeringBaySidebar.
 * This eliminates the previous dead /console_wizard/chat endpoint
 * and reuses the standardized Diagnosis Mode + ExecutionCard flow.
 *
 * All actual chat, voice, action execution, and context logic now lives
 * in the shared _kit component.
 */
export default function WizSidebar({ className = '' }) {
  return (
    <EngineeringBaySidebar
      persona={WIZ_PERSONA}
      contextAssembler={assembleWizContext}
      className={className}
    />
  );
}
