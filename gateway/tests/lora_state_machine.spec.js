import { describe, expect, it } from '@jest/globals';

import { createCandidateEnvelope } from '../gems/aa-lora/conversation_engine.js';
import { LORA_INTENTS } from '../gems/aa-lora/intent_classifier.js';
import {
  deriveLoRaMachineState,
  LORA_MACHINE_ACTIONS,
  LORA_MACHINE_STATES,
  LORA_STATE_POLICY,
  routeLoRaTurn,
  selectLoRaTransition
} from '../gems/aa-lora/state_machine.js';

describe('LoRa state machine foundation module', () => {
  it('derives explicit states from current session envelopes', () => {
    const now = Date.now();

    expect(deriveLoRaMachineState({}, { now })).toBe(LORA_MACHINE_STATES.IDLE);
    expect(deriveLoRaMachineState({
      pendingLaunch: createCandidateEnvelope({
        candidates: [{ id: 'galaga', title: 'Galaga' }],
        createdAt: now
      })
    }, { now })).toBe(LORA_MACHINE_STATES.PENDING_SELECTION);
    expect(deriveLoRaMachineState({
      pendingLibraryBrowse: createCandidateEnvelope({
        candidates: [{ id: 'tecmo', title: 'Tecmo Bowl' }],
        createdAt: now
      })
    }, { now })).toBe(LORA_MACHINE_STATES.PENDING_BROWSE);
    expect(deriveLoRaMachineState({
      lastLaunchedAt: now - 1000
    }, { now })).toBe(LORA_MACHINE_STATES.POST_LAUNCH_UNDO);
  });

  it('routes read-only intents to read-only handlers', () => {
    expect(selectLoRaTransition({ intent: LORA_INTENTS.COUNT })).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_COUNT,
      nextState: LORA_MACHINE_STATES.PENDING_BROWSE
    });
    expect(selectLoRaTransition({ intent: LORA_INTENTS.BROWSE })).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_BROWSE,
      nextState: LORA_MACHINE_STATES.PENDING_BROWSE
    });
    expect(selectLoRaTransition({ intent: LORA_INTENTS.POSSESSION })).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_POSSESSION,
      nextState: LORA_MACHINE_STATES.PENDING_SELECTION
    });
  });

  it('lets pending browse and pending selection claim refinement answers differently', () => {
    expect(selectLoRaTransition(
      { intent: LORA_INTENTS.REFINEMENT_ANSWER },
      LORA_MACHINE_STATES.PENDING_SELECTION
    )).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_REFINEMENT,
      claim: true
    });
    expect(selectLoRaTransition(
      { intent: LORA_INTENTS.REFINEMENT_ANSWER },
      LORA_MACHINE_STATES.PENDING_BROWSE
    )).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_BROWSE_FOLLOWUP,
      claim: true
    });
  });

  it('keeps plain pending follow-ups on their pending handlers', () => {
    expect(selectLoRaTransition(
      { intent: LORA_INTENTS.CHAT },
      LORA_MACHINE_STATES.PENDING_SELECTION
    )).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_REFINEMENT,
      claim: true
    });
    expect(selectLoRaTransition(
      { intent: LORA_INTENTS.CHAT },
      LORA_MACHINE_STATES.PENDING_BROWSE
    )).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_BROWSE_FOLLOWUP,
      claim: true
    });
  });

  it('routes launch text matching pending candidates back to pending handlers', () => {
    const pendingSelection = {
      pendingLaunch: createCandidateEnvelope({
        requestedTitle: 'Galaga',
        candidates: [{ id: 'galaga-arcade', title: 'Galaga', platform: 'Arcade MAME' }],
        createdAt: Date.now()
      })
    };
    expect(routeLoRaTurn(
      { intent: LORA_INTENTS.LAUNCH, payload: { title: 'Galaga', platform: 'Arcade MAME' } },
      pendingSelection
    )).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_REFINEMENT,
      claim: true
    });

    const pendingBrowse = {
      pendingLibraryBrowse: createCandidateEnvelope({
        subject: 'football',
        candidates: [{ id: 'tecmo', title: 'Tecmo Bowl', platform: 'Nintendo Entertainment System' }],
        createdAt: Date.now()
      })
    };
    expect(routeLoRaTurn(
      { intent: LORA_INTENTS.LAUNCH, payload: { title: 'Tecmo Bowl', platform: 'Arcade MAME' } },
      pendingBrowse
    )).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_BROWSE_FOLLOWUP,
      claim: true
    });
  });

  it('lets launch text supersede pending state when it names a different title', () => {
    const pendingSelection = {
      pendingLaunch: createCandidateEnvelope({
        requestedTitle: 'Galaga',
        candidates: [{ id: 'galaga-arcade', title: 'Galaga', platform: 'Arcade MAME' }],
        createdAt: Date.now()
      })
    };

    expect(routeLoRaTurn(
      { intent: LORA_INTENTS.LAUNCH, payload: { title: 'Pac-Man', platform: 'Arcade MAME' } },
      pendingSelection
    )).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_LAUNCH,
      claim: true
    });
  });

  it('routes post-launch plain chat through deterministic launch/context handling', () => {
    expect(selectLoRaTransition(
      { intent: LORA_INTENTS.CHAT },
      LORA_MACHINE_STATES.POST_LAUNCH_UNDO
    )).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_LAUNCH,
      claim: true
    });
  });

  it('keeps the launch policy object centralized', () => {
    expect(routeLoRaTurn({ intent: LORA_INTENTS.LAUNCH }, {}, { state: LORA_MACHINE_STATES.IDLE })).toMatchObject({
      action: LORA_MACHINE_ACTIONS.HANDLE_LAUNCH,
      policy: LORA_STATE_POLICY
    });
    expect(LORA_STATE_POLICY).toMatchObject({
      autoLaunchConfidence: 0.81,
      arcadeWinsTies: false
    });
  });
});
