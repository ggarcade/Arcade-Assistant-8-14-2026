// TODO(dewey-v2): Extract DeweyGalleryCarousel, DeweyChipDispatcher, DeweyHandoffListener
import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { getMicButtonCopy } from '../_kit/EngineeringBaySidebar'
import { ensureQuietBeforeListen } from '../_kit/voiceGuards'
import './DeweyPanel.css'
import { createSpeechStream, stopSpeaking, isSpeaking, speak, getTtsDiagnostics } from '../../services/ttsClient'
import { useProfileContext } from '../../context/ProfileContext'
import useGemSpeech from '../../hooks/useGemSpeech'
import TriviaExperience from './trivia/TriviaExperience'
import GamingNews from './news/GamingNews'
import {
  buildVerifiedGalleryMediaEvidence,
  isVerifiedLocalArcadeGalleryResult,
  scanForRelatedArcadeTitles,
  searchArcadeLore,
  searchWrightGrounded
} from '../../services/deweySearchClient'
import { resolveGameMedia } from '../../services/deweyResolveClient'
import { getGatewayUrl } from '../../services/gateway'
import { buildStandardHeaders } from '../../utils/identity'
import { buildGatewayWsIdentityUrl, generateCorrelationId } from '../../utils/network'
import {
  buildGalleryItemsFromImageUrls,
  buildGalleryItemsFromResolveResult,
  buildDeweyUnavailableReply,
  buildMediaFallbackReply,
  inferDeweyVisualIntent,
  isWebMediaSource,
  isDeweyMediaIntent,
  isPlatformGameListRequest,
  isExplicitPlatformTitleRequest,
  isUnsafeDeweyTextArtworkRequest,
  resolveDeweyHardwareEntity,
  buildArchiveClarificationReply,
  resolveArchiveClarificationChoice,
  buildDisplayedMediaEvidence
} from './deweyMediaUtils'
import {
  fetchOverlayRuntimeState,
  seedOverlaySubjectFromRuntimeState,
} from './deweyOverlayRuntimeSubject'
import {
  shouldArmOverlayVoiceOnReveal,
  shouldDisarmOverlayVoiceOnHide,
} from './deweyOverlayVoiceArm'
import { createDeweySpeechChunker } from './deweySpeechChunker'
import {
  READY_ARCHIVE_PLATFORM_CONTRACTS,
  readyArchivePlatformContractForText,
} from '../../../../shared/deweyReadyArchivePlatforms.js'


const MAX_HISTORY_MESSAGES = 8
const DEWEY_MEDIA_TIMING_KEY = 'DEWEY_MEDIA_TIMING'
const DEWEY_TTS_MAX_SENTENCES = 6
const DEWEY_TTS_MAX_CHARS = 700
const DEWEY_REFERENCE_PHOTO_MAX_BYTES = 6 * 1024 * 1024
const DEWEY_COACH_STATUS_PATH = '/api/local/dewey/coach/status'
const DEFAULT_DEWEY_COACH_STATUS = {
  enabled: false,
  supportLevel: 'unavailable',
  runtimeGame: null,
  coachId: null,
  coachLane: null,
  coachLabel: null,
  reason: 'status_unavailable'
}
const DEWEY_REFERENCE_PHOTO_TEST_HINT = 'Test: Attach any photo of box art, marquee, or cabinet piece and ask Dewey to find the matching one.'
const DEWEY_GREETING_REPLY = "I'm here. Ask me for a cabinet, artwork, trivia, or an arcade-history question and I'll check the archive."
const DEWEY_GREETING_RE = /^(?:hello|hi|hey|howdy|good\s+(?:morning|afternoon|evening))(?:,?\s+dewey)?[.!?]*$/i
const DEWEY_ARCHIVE_DISCUSSION_RE = /\b(?:discussion|conversation|chat)\s+(?:about|on|over)\s+["'`]?[^.!?]{2,}|\b(?:discussing|talking|chatting|discuss|talk|chat)\s+(?:about|on|over)\s+["'`]?[^.!?]{2,}/i
const DEWEY_ARCHIVE_METADATA_RE = /\b(?:what\s+year|when\s+(?:did|was)|release(?:d)?\s+year|came\s+out|come\s+out|who\s+(?:made|developed|published)|developer|publisher|maker|what\s+(?:platform|console|system)|which\s+(?:platform|console|system))\b/i
const ARCADE_GALLERY_PLATFORM_TITLE_RE = /\b(?:arcade|mame|cabinet|machine)\b/i

const fetchDeweyCoachStatus = async () => {
  const response = await fetch(DEWEY_COACH_STATUS_PATH, {
    headers: buildStandardHeaders({
      panel: 'dewey',
      scope: 'state',
      turnMode: 'chat'
    })
  })
  if (!response.ok) {
    throw new Error(`Dewey coach status failed (${response.status})`)
  }
  const payload = await response.json()
  return {
    ...DEFAULT_DEWEY_COACH_STATUS,
    ...(payload && typeof payload === 'object' ? payload : {}),
    enabled: Boolean(payload?.enabled),
    supportLevel: ['coach_ready', 'general_only'].includes(payload?.supportLevel)
      ? payload.supportLevel
      : 'unavailable',
    runtimeGame: payload?.runtimeGame && typeof payload.runtimeGame === 'object'
      ? payload.runtimeGame
      : null,
    coachId: payload?.coachId || null,
    coachLane: payload?.coachLane || null,
    coachLabel: payload?.coachLabel || null,
    reason: String(payload?.reason || 'unknown')
  }
}

const isDeweyGreeting = (value = '') => DEWEY_GREETING_RE.test(String(value || '').trim())
const isDeweyArchiveDiscussionRequest = (value = '') => DEWEY_ARCHIVE_DISCUSSION_RE.test(String(value || '').trim())
const isDeweyArchiveMetadataRequest = (value = '') => {
  const text = String(value || '').trim()
  // WHY(DEWEY-LOCAL-FACT-01): release/platform facts should use local metadata
  // before any visual fallback, even if STT includes words like "console".
  return Boolean(text && DEWEY_ARCHIVE_METADATA_RE.test(text) && !isPlatformGameListRequest(text))
}

const buildDeweyVoiceFailureNotice = (error) => {
  const code = String(error?.code || error?.cause?.code || '').trim()
  if (/TTS_QUOTA_EXCEEDED/.test(code)) {
    return 'Dewey voice is unavailable because the TTS quota is exhausted. The text reply is still shown.'
  }
  if (/NOT_CONFIGURED|TTS_BROWSER_FALLBACK_UNAVAILABLE/.test(code)) {
    return 'Dewey voice is unavailable because TTS is not configured and browser speech could not take over. The text reply is still shown.'
  }
  // WHY(DEWEY-VOICE-FAIL-LOUD-01): a silent TTS miss looks like Dewey ignored the user even when text renders.
  return 'Dewey voice failed to play. The text reply is still shown.'
}

const shouldLogDeweyMediaTiming = () => {
  if (typeof window === 'undefined') return false
  try {
    return window.localStorage?.getItem(DEWEY_MEDIA_TIMING_KEY) === '1'
  } catch {
    return false
  }
}

const logDeweyMediaTiming = (turnId, phase, startedAt = null, details = {}) => {
  if (!shouldLogDeweyMediaTiming()) return
  const elapsed = typeof startedAt === 'number' && typeof performance !== 'undefined'
    ? Math.round(performance.now() - startedAt)
    : null
  console.info('[Dewey media timing]', {
    turnId,
    phase,
    ...(elapsed !== null ? { elapsedMs: elapsed } : {}),
    ...details
  })
}

const normalizeSubjectGuardKey = (value = '') => String(value || '')
  .toLowerCase()
  .replace(/[^a-z0-9\s]/g, ' ')
  .replace(/\s+/g, ' ')
  .trim()

const GARBAGE_SUBJECT_TITLES = new Set([
  'a',
  'an',
  'arcade',
  'arcade cabinet',
  'arcade machine',
  'cabinet',
  'card',
  'control panel',
  'controls',
  'flyer',
  'gameplay',
  'image',
  'logo',
  'machine',
  'marquee',
  'media',
  'photo',
  'picture',
  'screenshot',
  't',
  'title screen',
  'video'
])

const isGarbageSubjectTitle = (value = '') => {
  const normalized = normalizeSubjectGuardKey(value)
  return !normalized || normalized.length < 2 || GARBAGE_SUBJECT_TITLES.has(normalized)
}

const toActiveSubject = (subject = {}, visualIntent = '') => {
  const title = String(
    subject.gameTitle ||
    subject.canonicalTitle ||
    subject.baseTitle ||
    subject.title ||
    ''
  ).trim()
  if (!title || /^dewey archive image$/i.test(title) || /^archive item$/i.test(title)) return null
  // WHY(DEWEY-SUBJECT-GUARD-01): resolver/card labels like "cabinet" or
  // "logo" are media types, not game titles, and must not overwrite a real subject.
  if (isGarbageSubjectTitle(title)) return null
  return {
    title,
    platform: String(subject.platform || '').trim(),
    visual_intent: String(visualIntent || subject.visual_intent || subject.genre || '').trim()
  }
}

const isResolverClosestMatch = (resolveResult = null) => (
  Boolean(resolveResult?.closestMatchUsed) ||
  String(resolveResult?.titleMatchStatus || '').toLowerCase() === 'closest'
)

const buildResolverMismatchReply = (resolveResult = null) => {
  if (!isResolverClosestMatch(resolveResult)) return ''
  const requested = String(resolveResult?.requestedTitle || 'that exact title').trim()
  const resolved = String(resolveResult?.resolvedTitle || resolveResult?.game?.title || '').trim()
  const platform = String(resolveResult?.game?.platform || '').trim()
  const closest = resolved ? `${resolved}${platform ? ` on ${platform}` : ''}` : 'a different local archive entry'
  return `I could not match ${requested} exactly in the local archive. The closest local match was ${closest}, so I am not going to show it as the answer to your request.`
}

const ARCHIVE_AFFIRMATION_FOLLOWUP_RE = /^(?:yes(?:,?\s+(?:please|i do|absolutely|sure))?|yeah|yep|sure|please|absolutely|i do|do it|go ahead|show me(?:\s+(?:that|it|this|that one|the game))?|let'?s see(?:\s+(?:that|it|this|that one|the game))?)[\s.!]*$/i

const isArchiveAffirmationFollowUp = (message = '', activeArchiveSubject = null) => {
  if (!activeArchiveSubject?.title) return false
  return ARCHIVE_AFFIRMATION_FOLLOWUP_RE.test(String(message || '').trim())
}

const isMissingArchiveCardFollowUp = (message = '', activeArchiveSubject = null) => {
  if (!activeArchiveSubject?.title) return false
  // WHY(DEWEY-FOLLOWUP-01): "I don't see the control panel" is still a
  // titleless media follow-up and must reuse the current archive subject.
  return /\b(?:i\s+)?(?:don'?t|do not|didn'?t|did not|can'?t|cannot)\s+see\b.{0,80}\b(?:cabinet|image|picture|photo|card|media|video|art|arcade\s+panel|control\s+panel|controls?\s+panel|control\s+layout|controls?)\b/i.test(String(message || '').trim())
}

const hasAssistantMediaFollowUpQuestion = (cleanReply = '', suggestedVisualIntent = '') => {
  if (!suggestedVisualIntent) return false
  return /\b(?:want|wanna|would you like|should i|can i)\b.{0,90}\b(?:see|show|pull up|bring up|look at)\b/i.test(String(cleanReply || ''))
}

const buildPendingArchiveFollowUpSubject = ({
  cleanReply = '',
  resolvedSubject = null,
  suggestedVisualIntent = ''
} = {}) => {
  if (!hasAssistantMediaFollowUpQuestion(cleanReply, suggestedVisualIntent)) return null
  const hardwareEntity = resolveDeweyHardwareEntity(cleanReply)
  if (hardwareEntity?.title) {
    const normalized = toActiveSubject({
      title: hardwareEntity.title,
      platform: hardwareEntity.platform,
      visual_intent: suggestedVisualIntent
    }, suggestedVisualIntent)
    return normalized ? { ...normalized, resolveMessage: `${hardwareEntity.title} ${suggestedVisualIntent}`.trim() } : null
  }
  // WHY(DEWEY-OFFER-01): a new assistant offer must not silently inherit the previous archive card.
  const normalized = toActiveSubject(resolvedSubject || {}, suggestedVisualIntent)
  const title = String(normalized?.title || '').trim()
  const platform = String(normalized?.platform || '').trim()
  const resolveMessage = title
    ? [title, platform, suggestedVisualIntent].filter(Boolean).join(' ')
    : ''
  return normalized ? { ...normalized, resolveMessage } : null
}

const buildAssistantOfferResolverMessage = (cleanReply = '', suggestedVisualIntent = '') => {
  if (!hasAssistantMediaFollowUpQuestion(cleanReply, suggestedVisualIntent)) return ''
  const replyText = String(cleanReply || '').trim()
  const visualIntent = String(suggestedVisualIntent || '').trim()
  if (!replyText || !visualIntent) return ''
  // WHY(DEWEY-OFFER-01): append the offered media type so "Want to see it?" resolves the
  // subject from Dewey's latest answer while still requesting the exact offered asset.
  return `${replyText} ${visualIntent}`.trim()
}

const isUsableAssistantOfferResolveResult = (resolveResult = null) => (
  Boolean(resolveResult?.found && resolveResult?.game?.title) &&
  !resolveResult?.needsClarification &&
  !isResolverClosestMatch(resolveResult) &&
  String(resolveResult?.source || '').toLowerCase() !== 'web'
)

const ACTIVE_SUBJECT_VISUAL_FOLLOWUP_RE = /^(?:(?:show|display|pull up|let me see|need to see|can i see|could i see|can you show me|what\s+(?:does|did))\s+)?(?:a|an|the|that|this|its|same)?\s*(?:cabinet|machine|upright|console|system|controller|gamepad|control\s+pad|accessor(?:y|ies)|zapper|light\s*gun|lightgun|r\.?\s*o\.?\s*b\.?|power\s+pad|box|packaging|marquee|arcade\s+panel|control\s+panel|controls?\s+panel|control\s+layout|side\s+art|sideart|flyer|logo|title\s+screen|gameplay|screenshots?|video|footage)(?:\s+(?:layout|art|image|picture|photo|look(?:ed)?\s+like|close[-\s]?up|please|it\s+came\s+in))*[\s.!?]*$/i
const ACTIVE_SUBJECT_PRONOUN_VISUAL_RE = /\b(?:it|that|this|the game|same game)\b/i
const POTENTIAL_ARCHIVE_REQUEST_RE = /\b(show(?:\s+me)?|pull\s+up|bring\s+up|let\s+me\s+see|need\s+to\s+see|can\s+i\s+see|tell\s+me\s+about)\b/i

const DEWEY_GAME_TITLE_HINTS = [
  'star wars',
  'pac-man',
  'pacman',
  'ms. pac-man',
  'ms pac-man',
  'donkey kong',
  'galaga',
  'space invaders',
  'street fighter ii',
  'street fighter',
  'mortal kombat',
  'asteroids',
  'centipede',
  'defender',
  'robotron 2084',
  'robotron',
  'tempest',
  'joust',
  'dig dug',
  'frogger',
  'q*bert',
  'qbert',
  'missile command',
  'battlezone',
  "dragon's lair",
  'dragons lair',
  'tron',
  'punch-out',
  'punch out',
  'double dragon',
  'golden axe',
  'out run',
  'outrun',
  'after burner',
  'r-type',
  'r type',
  'metal slug',
  'burger time',
  'spy hunter',
  'galaxian',
  'gauntlet',
  'paperboy',
  'pole position',
  '1942',
  'playchoice-10',
  'playchoice 10',
  'nintendo vs. system',
  'vs. duck hunt',
  'primal rage',
  'crazy taxi',
  'ridge racer',
  'nba jam',
  'killer instinct',
  'zelda',
  'the legend of zelda'
]

const normalizeSubjectTitleKey = (value = '') => String(value || '')
  .toLowerCase()
  // WHY(DEWEY-MSX2PLUS-CONTRACT-01): active-platform matching must preserve
  // MSX2+ as distinct from plain MSX2.
  .replace(/\+/g, ' plus ')
  .replace(/[^a-z0-9\s]/g, ' ')
  .replace(/\s+/g, ' ')
  .trim()

const hasSubjectTitleAlias = (normalizedText = '', alias = '') => {
  const normalizedAlias = normalizeSubjectTitleKey(alias)
  if (!normalizedText || !normalizedAlias) return false
  const pattern = new RegExp(`(?:^|\\b)${normalizedAlias.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\b|$)`)
  return pattern.test(normalizedText)
}

const extractMessageGameTitles = (message = '') => {
  const normalized = normalizeSubjectTitleKey(message)
  if (!normalized) return []

  const matched = []
  const hardwareEntity = resolveDeweyHardwareEntity(message)
  if (hardwareEntity?.title) {
    matched.push(normalizeSubjectTitleKey(hardwareEntity.title))
  }

  const sortedHints = [...DEWEY_GAME_TITLE_HINTS]
    .map(normalizeSubjectTitleKey)
    .filter(Boolean)
    .sort((left, right) => right.length - left.length)

  for (const hint of sortedHints) {
    if (!hasSubjectTitleAlias(normalized, hint)) continue
    if (matched.some(existing => existing.includes(hint) && existing !== hint)) continue
    matched.push(hint)
  }

  return [...new Set(matched)]
}

const messageMentionsDifferentGameThan = (message = '', activeTitle = '') => {
  const current = normalizeSubjectTitleKey(activeTitle)
  if (!current) return false

  const matchedTitles = extractMessageGameTitles(message)
  // WHY(DEWEY-STICKY-SUBJECT-01): titleless follow-ups keep the prior subject; explicit new titles break inheritance.
  return matchedTitles.some(title => title && title !== current)
}

const PLATFORM_SWITCH_FOLLOWUP_RE = /\b(?:console\s+version|home\s+(?:version|release|port)|arcade\s+port|home\s+port|port(?:ed|s)?|conversion|converted|console\s+release|home\s+release)\b/i
const PLATFORM_SWITCH_PLATFORM_RE = /(?:^|[^a-z0-9])(?:nes|nintendo\s+entertainment\s+system|snes|super\s+nintendo|atari\s+2600|2600|atari\s+vcs|atari\s+7800|7800|atari\s+jaguar|jaguar|atari\s+lynx|lynx|atari\s+st|atarist|atari\s+520\s*st|atari\s+1040\s*st|atari\s+ste|atari\s+mega\s+st|apple\s+ii(?:\s*plus|\+|e|c)?|apple\s+2(?:\s*plus|e|c)?|sinclair\s+zx\s+spectrum|zx\s+spectrum(?:\s*(?:48k|128k))?|spectrum(?:\s*(?:48k|128k))?|amstrad\s+cpc(?:\s*(?:464|664|6128))?|cpc\s*(?:464|664|6128)?|sharp\s+x\s*68000|x\s*68000|x68k|microsoft\s+windows\s+3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|windows\s+3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win3x|microsoft\s+msx\s*2\s*(?:\+|plus)|msx\s*2\s*(?:\+|plus)|msx2\s*(?:\+|plus)|microsoft\s+msx\s*2|msx\s*2|msx2|microsoft\s+msx(?:\s*1)?|msx\s*1|msx1|msx|nintendo\s+64\s*(?:dd|disk\s*drive)|n64\s*(?:dd|disk\s*drive)|64\s*dd|nintendo\s+64|n\s*64|nintendo\s+ds|nintendo\s+dual\s+screen|nds|ds|nintendo\s+game\s*cube|game\s*cube|gamecube|gcn|nec\s+turbografx\s*[-]?\s*cd|nec\s+turbo\s*grafx\s*[-]?\s*cd|turbografx\s*[-]?\s*cd|turbografxcd|turbo\s*grafx\s*[-]?\s*cd|turbo\s*cd|turbocd|turbo\s*duo|turboduo|pc\s*-?\s*engine\s+cd(?:\s*[-]?\s*rom\s*2)?|pc\s+engine\s+super\s+cd(?:\s*[-]?\s*rom\s*2)?|pce\s*[-]?\s*cd|pcecd|super\s+cd(?:\s*[-]?\s*rom\s*2)?|nec\s+turbografx\s*[-]?\s*16|turbografx\s*[-]?\s*16|turbo\s*grafx\s*[-]?\s*16|turbografx|turbo\s*grafx|tg\s*[-]?\s*16|pc\s+engine|nintendo\s+game\s+boy\s+advance|game\s+boy\s+advance|gba|game\s+boy\s+color|gbc|nintendo\s+game\s+boy|game\s+boy|gameboy|gb|nintendo\s+wii\s*ware|wii\s*ware|wiiware|genesis|mega\s+drive|dreamcast|dc|sega\s*[-]?\s*cd|segacd|mega\s*[-]?\s*cd|megacd|sega\s+mega\s*[-]?\s*cd|sega\s+megacd|sega\s+game\s+gear|game\s+gear|sega\s+master\s+system|master\s+system|sms|sega\s+mark\s+(?:iii|3)|bandai\s+wonderswan\s+color|bandai\s+wonder\s+swan\s+color|wonderswan\s+color|wonder\s+swan\s+color|wsc|bandai\s+wonderswan|bandai\s+wonder\s+swan|wonderswan|wonder\s+swan|colecovision|coleco\s+vision|saturn|sony\s+playstation\s+3|sony\s+playstation3|playstation\s+3|playstation3|ps3|sony\s+playstation\s+2|sony\s+playstation2|playstation\s+2|playstation2|ps2|sony\s+playstation|playstation|ps1|psx|ps\s+one|psone|commodore\s*64|commodore64|c64|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos|commodore\s+amiga\s+cd\s*32|amiga\s+cd\s*32|commodore\s+cd\s*32|cd\s*[-]?\s*32|commodore\s+amiga|amiga\s+500|a500|amiga\s+600|a600|amiga\s+1200|a1200|amiga|xbox)(?=$|[^a-z0-9])/i
// WHY(DEWEY-WII-U-WARE-CONTRACT-01): keep the new store shelf auditable
// instead of expanding the already-large shared platform regexes in place.
const WII_U_WARE_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:nintendo\s+wii\s*u\s*ware|nintendo\s+wiiu\s+ware|wii\s*u\s*ware|wiiu\s+ware|wiiuware)(?=$|[^a-z0-9])/i
// WHY(DEWEY-WII-U-VC-CONTRACT-01): Wii U VC is intentionally handled as a
// focused context regex so broad Wii/Wii U routing does not absorb it.
const WII_U_VC_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:nintendo\s+wii\s*u\s*(?:vc|virtual\s+console)|nintendo\s+wiiu\s+(?:vc|virtual\s+console)|wii\s*u\s*(?:vc|virtual\s+console)|wiiu\s+(?:vc|virtual\s+console))(?=$|[^a-z0-9])/i
// WHY(DEWEY-WII-U-CONTRACT-01): base Wii U has playable metadata; keep this
// focused so Wii U Ware/VC and base Wii can remain separate route guards.
const WII_U_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:nintendo\s+wii\s*u|nintendo\s+wiiu|wii\s*u|wiiu)(?=$|[^a-z0-9])/i
// WHY(DEWEY-XBOX360-CONTRACT-01): X360/Xbox360 are safe aliases but are kept
// out of the shared regex to avoid broadening base Xbox routing.
const XBOX360_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:microsoft\s+xbox\s*360|xbox\s*360|xbox360|x360)(?=$|[^a-z0-9])/i
// WHY(DEWEY-SWITCH-CONTRACT-01): Switch is a platform alias, but this focused
// regex lets generic platform-switch routing avoid UI action text.
const NINTENDO_SWITCH_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:nintendo\s+switch|switch)(?=$|[^a-z0-9])/i
// WHY(DEWEY-INTELLIVISION-CONTRACT-01): Intellivision is safe only with exact
// console wording; bare Mattel/INTV/M Network remain outside the contract.
const MATTEL_INTELLIVISION_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:mattel\s+intellivision|intellivision)(?=$|[^a-z0-9])/i
// WHY(DEWEY-3DO-CONTRACT-01): 3DO uses a focused context regex so M2/FZ and
// company-history wording do not widen the generic platform switch patterns.
const PANASONIC_3DO_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:panasonic\s+3do|3do\s+interactive\s+multiplayer|3do)(?=$|[^a-z0-9])/i
// WHY(DEWEY-TANDY-COCO-CONTRACT-01): Tandy CoCo uses focused context so bare
// CoCo/TRS-80/Tandy/Dragon wording cannot widen platform-switch routing.
const TANDY_COCO_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:tandy\s+trs[-\s]*80\s+color\s+computer|trs[-\s]*80\s+color\s+computer|tandy\s+color\s+computer|radio\s+shack\s+color\s+computer|tandy\s+coco|trs[-\s]*80\s+coco|tandy\s+color\s+computer\s*[23]|trs[-\s]*80\s+color\s+computer\s*[23]|radio\s+shack\s+color\s+computer\s*[23])(?=$|[^a-z0-9])/i
// WHY(DEWEY-PSP-MINIS-CONTRACT-01): PlayStation Minis uses PSP Minis
// runtime metadata even though Dewey artwork keeps the PlayStation folder.
const SONY_PSP_MINIS_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:sony\s+psp\s+minis?|psp\s+minis?|sony\s+playstation\s+minis?|playstation\s+minis?|sony\s+minis?|ps\s+minis?)(?=$|[^a-z0-9])/i
// WHY(DEWEY-PSP-CONTRACT-01): PSP/PlayStation Portable is a playable
// platform and must not fall through to generic PS1 context copy.
const SONY_PSP_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:sony\s+playstation\s+portable|playstation\s+portable|sony\s+psp|psp)(?=$|[^a-z0-9])/i
const PLATFORM_SWITCH_CONTEXT_RE = /\b(?:version|port|release|conversion|edition|one|home|console)\b/i
const CONSOLE_PLATFORM_CONTRACTS = [
  {
    platform: 'Nintendo Entertainment System',
    aliases: ['nes', 'nintendo entertainment system', 'famicom']
  },
  {
    platform: 'Super Nintendo Entertainment System',
    aliases: ['snes', 'super nintendo', 'super nintendo entertainment system', 'super famicom']
  },
  {
    platform: 'Nintendo 64 DD',
    // WHY(DEWEY-N64DD-CONTRACT-01): active follow-ups should carry the 64DD
    // archive shelf only after explicit 64DD wording, never bare DD.
    aliases: ['nintendo 64 dd', 'nintendo 64dd', 'nintendo 64 disk drive', 'n64dd', 'n64 dd', 'n64 disk drive', '64dd', '64 dd']
  },
  {
    platform: 'Nintendo 64',
    // WHY(DEWEY-N64-CONTRACT-01): active follow-ups should carry the base N64
    // archive shelf only when explicit N64 wording was used, never 64DD/bare Nintendo.
    aliases: ['nintendo 64', 'n64', 'n 64']
  },
  {
    platform: 'Nintendo DS',
    // WHY(DEWEY-DS-CONTRACT-01): active follow-ups should carry DS only after
    // explicit Nintendo DS/NDS/DS wording, never 3DS/DSi/bare Nintendo.
    aliases: ['nintendo ds', 'nds', 'ds', 'nintendo dual screen']
  },
  {
    platform: 'Nintendo Switch',
    // WHY(DEWEY-SWITCH-CONTRACT-01): active follow-ups should carry Switch
    // only after explicit Switch wording, never Switch 2/eShop/Online/UI text.
    aliases: ['nintendo switch', 'switch']
  },
  {
    platform: 'Nintendo WiiWare',
    // WHY(DEWEY-WIIWARE-CONTRACT-01): active follow-ups should carry WiiWare
    // only after explicit service wording, never base Wii or Wii U Ware.
    aliases: ['nintendo wiiware', 'nintendo wii ware', 'wiiware', 'wii ware']
  },
  {
    platform: 'Nintendo Wii U Ware',
    // WHY(DEWEY-WII-U-WARE-CONTRACT-01): active follow-ups should carry
    // Wii U Ware only after explicit store wording, never base Wii U or VC.
    aliases: ['nintendo wii u ware', 'nintendo wiiu ware', 'wii u ware', 'wiiu ware', 'wii uware', 'wiiuware']
  },
  {
    platform: 'Nintendo Wii U VC',
    // WHY(DEWEY-WII-U-VC-CONTRACT-01): active follow-ups should carry VC only
    // after explicit Wii U Virtual Console wording, never base Wii U or Ware.
    aliases: ['nintendo wii u vc', 'nintendo wiiu vc', 'wii u vc', 'wiiu vc', 'nintendo wii u virtual console', 'nintendo wiiu virtual console', 'wii u virtual console', 'wiiu virtual console']
  },
  {
    platform: 'Nintendo Wii U',
    // WHY(DEWEY-WII-U-CONTRACT-01): active follow-ups should carry Wii U only
    // after explicit Wii U wording, never Ware/VC/WiiWare/base Wii.
    aliases: ['nintendo wii u', 'nintendo wiiu', 'wii u', 'wiiu']
  },
  {
    platform: 'Nintendo Wii',
    // WHY(DEWEY-WII-CONTRACT-01): active follow-ups should carry Wii only
    // after explicit Wii wording, never Wii U/WiiWare/bare Nintendo.
    aliases: ['nintendo wii', 'wii']
  },
  {
    platform: 'Nintendo GameCube',
    // WHY(DEWEY-GAMECUBE-CONTRACT-01): do not mirror bare "gc"; GCN is the
    // safe shorthand for active-context carry and explicit hard locks.
    aliases: ['nintendo gamecube', 'gamecube', 'game cube', 'gcn']
  },
  {
    platform: 'NEC TurboGrafx-CD',
    // WHY(DEWEY-TURBOGRAFX-CD-CONTRACT-01): CD/Duo aliases carry archive-only
    // follow-ups without collapsing into plain HuCard TurboGrafx-16.
    aliases: ['nec turbografx cd', 'nec turbo grafx cd', 'turbografx cd', 'turbografxcd', 'turbo grafx cd', 'turbo cd', 'turbocd', 'turboduo', 'turbo duo', 'pc engine cd', 'pc engine cd rom2', 'pc engine super cd rom2', 'pce cd', 'pcecd', 'super cd rom2']
  },
  {
    platform: 'NEC TurboGrafx-16',
    // WHY(DEWEY-TURBOGRAFX-CONTRACT-01): NEC/PCE stay family shorthand; these
    // are explicit names for the local HuCard TurboGrafx-16 contract.
    aliases: ['nec turbografx 16', 'turbografx 16', 'turbo grafx 16', 'turbografx', 'turbo grafx', 'tg16', 'tg 16', 'pc engine']
  },
  {
    platform: 'Sega Genesis',
    aliases: ['sega genesis', 'genesis', 'mega drive', 'megadrive', 'sega mega drive']
  },
  {
    platform: 'Sega Dreamcast',
    aliases: ['sega dreamcast', 'dreamcast', 'dc']
  },
  {
    platform: 'Sega CD',
    // WHY(DEWEY-SEGA-CD-CONTRACT-01): active follow-ups should carry the
    // archive-only CD shelf without claiming Genesis/Mega Drive or bare CD.
    aliases: ['sega cd', 'sega-cd', 'segacd', 'mega cd', 'mega-cd', 'megacd', 'sega mega cd', 'sega mega-cd', 'sega megacd']
  },
  {
    platform: 'Sega Saturn',
    // WHY(DEWEY-SATURN-CONTRACT-01): active follow-ups should carry base
    // Saturn only after explicit Saturn wording, never ST-V/Gun Games/SS.
    aliases: ['sega saturn', 'saturn']
  },
  {
    platform: 'Microsoft Xbox 360',
    // WHY(DEWEY-XBOX360-CONTRACT-01): active follow-ups should carry Xbox 360
    // only after explicit 360 wording, never base Xbox/One/Series/XBLA.
    aliases: ['microsoft xbox 360', 'xbox 360', 'xbox360', 'x360']
  },
  {
    platform: 'Microsoft Xbox',
    // WHY(DEWEY-XBOX-CONTRACT-01): active follow-ups should carry base Xbox
    // only after explicit base-console wording, never 360/One/Series/XBLA.
    aliases: ['microsoft xbox', 'xbox', 'original xbox', 'xbox classic']
  },
  {
    platform: 'Sega Game Gear',
    // WHY(DEWEY-GAME-GEAR-CONTRACT-01): active follow-ups should carry the
    // handheld archive shelf without claiming bare Sega or GG.
    aliases: ['sega game gear', 'game gear']
  },
  {
    platform: 'Sega Master System',
    // WHY(DEWEY-MASTER-SYSTEM-CONTRACT-01): active follow-ups should carry
    // the base SMS archive shelf without claiming bare Sega or bare Mark III.
    aliases: ['sega master system', 'master system', 'sms', 'sega mark iii', 'sega mark 3']
  },
  {
    platform: 'ColecoVision',
    // WHY(DEWEY-COLECOVISION-CONTRACT-01): active follow-ups should carry the
    // archive-only console shelf without claiming bare Coleco/ADAM/Telstar.
    aliases: ['colecovision', 'coleco vision']
  },
  {
    platform: 'Mattel Intellivision',
    // WHY(DEWEY-INTELLIVISION-CONTRACT-01): active follow-ups should carry the
    // archive-only shelf without claiming bare Mattel/INTV/M Network/Amico.
    aliases: ['mattel intellivision', 'intellivision']
  },
  {
    platform: 'WonderSwan Color',
    // WHY(DEWEY-WONDERSWAN-COLOR-CONTRACT-01): active follow-ups should carry
    // Color separately from base WonderSwan when WSC/Color wording was used.
    aliases: ['bandai wonderswan color', 'bandai wonder swan color', 'wonderswan color', 'wonder swan color', 'wsc']
  },
  {
    platform: 'WonderSwan',
    // WHY(DEWEY-WONDERSWAN-CONTRACT-01): active follow-ups should carry the
    // base archive shelf without claiming Color/SwanCrystal/WS/bare Bandai.
    aliases: ['bandai wonderswan', 'bandai wonder swan', 'wonderswan', 'wonder swan']
  },
  {
    platform: 'Sony Playstation 2',
    aliases: ['sony playstation 2', 'sony playstation2', 'playstation 2', 'playstation2', 'ps2']
  },
  {
    platform: 'Sony Playstation 3',
    aliases: ['sony playstation 3', 'sony playstation3', 'playstation 3', 'playstation3', 'ps3']
  },
  {
    platform: 'Sony PSP Minis',
    // WHY(DEWEY-PSP-MINIS-CONTRACT-01): active follow-ups should carry the
    // playable Minis platform while media lookup may use Sony Playstation Minis.
    aliases: ['sony psp minis', 'psp minis', 'sony playstation minis', 'playstation minis', 'sony playstation mini', 'playstation mini', 'sony minis', 'ps minis']
  },
  {
    platform: 'Sony PSP',
    // WHY(DEWEY-PSP-CONTRACT-01): active follow-ups should carry base PSP
    // without absorbing Minis or other PlayStation-family libraries.
    aliases: ['sony psp', 'psp', 'sony playstation portable', 'playstation portable']
  },
  {
    platform: 'Sony Playstation',
    aliases: ['sony playstation', 'playstation', 'playstation 1', 'ps1', 'psx', 'ps one', 'psone']
  },
  {
    platform: 'Atari 2600',
    aliases: ['atari 2600', '2600', 'atari vcs']
  },
  {
    platform: 'Atari 7800',
    aliases: ['atari 7800', '7800']
  },
  {
    platform: 'Atari Jaguar',
    // WHY(DEWEY-JAGUAR-CONTRACT-01): active follow-ups should carry the base
    // cartridge archive shelf without claiming Jaguar CD, Jaguar XJ220, or bare Atari.
    aliases: ['atari jaguar', 'jaguar']
  },
  {
    platform: 'Panasonic 3DO',
    // WHY(DEWEY-3DO-CONTRACT-01): active follow-ups should carry base 3DO
    // only after exact 3DO wording, never M2/FZ/company or bare Panasonic text.
    aliases: ['panasonic 3do', '3do', '3do interactive multiplayer']
  },
  {
    platform: 'Tandy TRS-80 Color Computer',
    // WHY(DEWEY-TANDY-COCO-CONTRACT-01): active follow-ups should carry CoCo
    // only after qualified Color Computer wording, never bare CoCo/TRS-80/Tandy.
    aliases: ['tandy trs 80 color computer', 'tandy trs-80 color computer', 'trs 80 color computer', 'trs-80 color computer', 'tandy color computer', 'radio shack color computer', 'tandy coco', 'trs 80 coco', 'trs-80 coco', 'tandy color computer 2', 'tandy color computer 3', 'trs 80 color computer 2', 'trs 80 color computer 3', 'trs-80 color computer 2', 'trs-80 color computer 3', 'radio shack color computer 2', 'radio shack color computer 3']
  },
  {
    platform: 'Atari Lynx',
    aliases: ['atari lynx', 'lynx']
  },
  {
    platform: 'Atari ST',
    // WHY(DEWEY-ATARI-ST-CONTRACT-01): Atari ST active follow-ups should
    // carry only explicit ST model wording; bare ST and bare Atari are unsafe.
    aliases: ['atari st', 'atarist', 'atari 520st', 'atari 520 st', 'atari 1040st', 'atari 1040 st', 'atari ste', 'atari mega st']
  },
  {
    platform: 'Apple II',
    // WHY(DEWEY-APPLE2-CONTRACT-01): Apple II active follow-ups should carry
    // only explicit family/model wording; bare Apple, II, and IIGS are unsafe.
    aliases: ['apple ii', 'apple 2', 'apple ii plus', 'apple 2 plus', 'apple iie', 'apple 2e', 'apple iic', 'apple 2c']
  },
  {
    platform: 'Sinclair ZX Spectrum',
    // WHY(DEWEY-ZX-SPECTRUM-CONTRACT-01): Spectrum active follow-ups should
    // carry the archive-only shelf while adjacent Sinclair systems stay out.
    aliases: ['sinclair zx spectrum', 'zx spectrum 48k', 'zx spectrum 128k', 'zx spectrum', 'spectrum 48k', 'spectrum 128k', 'spectrum']
  },
  {
    platform: 'Amstrad CPC',
    // WHY(DEWEY-AMSTRAD-CPC-CONTRACT-01): CPC active follow-ups should carry
    // the archive-only shelf without claiming bare Amstrad or GX4000.
    aliases: ['amstrad cpc 464', 'amstrad cpc 664', 'amstrad cpc 6128', 'amstrad cpc', 'cpc 464', 'cpc464', 'cpc 664', 'cpc664', 'cpc 6128', 'cpc6128', 'cpc']
  },
  {
    platform: 'Sharp X68000',
    // WHY(DEWEY-SHARP-X68000-CONTRACT-01): X68000 active follow-ups should
    // carry the archive-only shelf without claiming bare Sharp, X68, or X68030.
    aliases: ['sharp x68000', 'x68000', 'x 68000', 'x68k']
  },
  {
    platform: 'Microsoft Windows 3.x',
    // WHY(DEWEY-WINDOWS3X-CONTRACT-01): Windows 3.x active follow-ups carry
    // the logo-only archive shelf without claiming generic Windows/PC/DOS.
    aliases: [
      'microsoft windows 3.x',
      'microsoft windows 3x',
      'microsoft windows 3 x',
      'windows 3.x',
      'windows 3x',
      'windows 3 x',
      'win 3.x',
      'win 3x',
      'win 3 x',
      'win3x',
      'windows 3.0',
      'windows 3.1',
      'windows 3.11',
      'win 3.0',
      'win 3.1',
      'win 3.11'
    ]
  },
  {
    platform: 'Microsoft MSX2+',
    // WHY(DEWEY-MSX2PLUS-CONTRACT-01): MSX2+ active follow-ups should carry
    // the plus archive shelf; plain MSX2 and Turbo R stay separate.
    aliases: ['microsoft msx2+', 'microsoft msx 2+', 'msx2+', 'msx 2+', 'microsoft msx2 plus', 'microsoft msx 2 plus', 'msx2 plus', 'msx 2 plus']
  },
  {
    platform: 'Microsoft MSX2',
    // WHY(DEWEY-MSX2-CONTRACT-01): MSX2 active follow-ups should carry only
    // the second-generation archive shelf; MSX2+ remains separate.
    aliases: ['microsoft msx2', 'microsoft msx 2', 'msx2', 'msx 2']
  },
  {
    platform: 'Microsoft MSX',
    // WHY(DEWEY-MSX-CONTRACT-01): MSX active follow-ups should carry only the
    // base archive shelf; MSX2/MSX2+/Turbo R need separate contracts.
    aliases: ['microsoft msx', 'msx', 'msx1', 'msx 1']
  },
  {
    platform: 'Nintendo Game Boy Advance',
    aliases: ['nintendo game boy advance', 'game boy advance', 'gameboy advance', 'gba']
  },
  {
    platform: 'Nintendo Game Boy Color',
    // WHY(DEWEY-GBC-CONTRACT-01): active follow-ups should carry GBC only
    // after explicit Color/GBC wording, never original Game Boy or GBA.
    aliases: ['nintendo game boy color', 'game boy color', 'gameboy color', 'gameboycolor', 'gbc']
  },
  {
    platform: 'Nintendo Game Boy',
    aliases: ['nintendo game boy', 'game boy', 'gameboy', 'gb']
  },
  {
    platform: 'Commodore 64',
    // WHY(DEWEY-C64-CONTRACT-01): C64 cards are archive-only, but active
    // follow-up routing must keep bare new-title turns on the C64 shelf.
    aliases: ['commodore 64', 'commodore64', 'c64']
  },
  {
    platform: 'Microsoft MS-DOS',
    // WHY(DEWEY-MSDOS-CONTRACT-01): MS-DOS is archive-only here; safe DOS
    // aliases carry active follow-ups without claiming bare PC wording.
    aliases: ['microsoft ms dos', 'microsoft msdos', 'ms dos', 'msdos', 'dos']
  },
  {
    platform: 'Commodore Amiga CD32',
    // WHY(DEWEY-AMIGA-CD32-CONTRACT-01): CD32 is archive-only and separate
    // from base Amiga, so active follow-ups must carry the console shelf.
    aliases: ['commodore amiga cd32', 'amiga cd32', 'commodore cd32', 'cd32', 'cd 32']
  },
  {
    platform: 'Commodore Amiga',
    // WHY(DEWEY-AMIGA-CONTRACT-01): base Amiga is archive-only, but active
    // follow-up routing must keep bare new-title turns on the Amiga shelf.
    aliases: ['commodore amiga', 'amiga', 'amiga 500', 'a500', 'amiga 600', 'a600', 'amiga 1200', 'a1200']
  },
  // WHY(DEWEY-READY-ARCHIVE-BATCH-01): the remaining clean no-XML shelves use
  // the same active-platform carry contract as the earlier archive-only pilots.
  ...READY_ARCHIVE_PLATFORM_CONTRACTS.map(({ platform, aliases }) => ({ platform, aliases }))
]
const ARCADE_MEDIA_CONTEXT_RE = /\b(?:arcade|mame|cabinet|machine|upright|coin\s*op|coin-op|marquee|control\s*panel|controls?\s*panel|side\s*art|bezel|flyers?)\b/i
const SONY_PSP_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:psp\s*minis?|playstation\s*(?:1|2|3|4|5|vita|mini|minis)|ps\s*(?:1|2|3|4|5|minis?)|psx|vita)(?=\s|$)/i
const SONY_PSP_MINIS_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:playstation\s*(?:1|2|3|4|5|portable|vita)|ps\s*(?:1|2|3|4|5|p)|psx|vita)(?=\s|$)/i
const NINTENDO_DS_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:new\s+nintendo\s*3\s*ds|nintendo\s*3\s*ds|3\s*ds|3ds|nintendo\s*dsi\s*ware|dsi\s*ware|dsiware|dsi|handheld)(?=\s|$)/i
const NINTENDO_SWITCH_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:nintendo(?!\s+switch\b)|nintendo\s+switch\s*2|switch\s*2|nintendo\s+e\s*shop|e\s*shop|eshop|nintendo\s+switch\s+online|switch\s+online|handheld|switch\s+(?:to|between|view|panel|mode|regular|chat)|(?:mode|view)\s+switch(?:er)?)(?=\s|$)/i
const NINTENDO_WII_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:nintendo(?!\s+wii\b)|nintendo\s+wii\s*u|wii\s*u|wiiu|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s+u\s+ware|motion\s+controls?)(?=\s|$)/i
const NINTENDO_WIIWARE_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*ware\b)|nintendo\s+wii\s*u(?:\s+ware|\s+vc)?|wii\s*u(?:\s+ware|\s+vc)?|wiiu(?:\s+ware)?|wii\b(?!\s*ware)|motion\s+controls?)\b/i
const NINTENDO_WII_U_WARE_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\s*ware\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*vc|wii\s*u\s*vc|wiiu\s*vc|wii\b(?!\s*u\s*ware)|wii\s*u(?=\s|$)(?!\s*ware)|wiiu(?=\s|$)(?!\s*ware)|motion\s+controls?)\b/i
const NINTENDO_WII_U_VC_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\s*(?:vc|virtual\s+console)\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*ware|wii\s*u\s*ware|wiiu\s*ware|wii\b(?!\s*u\s*(?:vc|virtual\s+console)\b)|wii\s*u(?=\s|$)(?!\s*(?:vc|virtual\s+console)\b)|wiiu(?=\s|$)(?!\s*(?:vc|virtual\s+console)\b)|vc|virtual\s+console|motion\s+controls?)\b/i
const NINTENDO_WII_U_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:nintendo(?!\s+wii\s*u\b|\s+wiiu\b)|nintendo\s+wii\s*ware|wii\s*ware|wiiware|nintendo\s+wii\s*u\s*(?:ware|vc|virtual\s+console)|nintendo\s+wiiu\s*(?:ware|vc|virtual\s+console)|wii\s*u\s*(?:ware|vc|virtual\s+console)|wiiu\s*(?:ware|vc|virtual\s+console)|wii\b(?!\s*u\b)|motion\s+controls?)\b/i
const NINTENDO_GBC_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:nintendo(?!\s+game\s*boy\s*color)|nintendo\s+game\s*boy\s+advance|game\s*boy\s+advance|gameboy\s+advance|gba|nintendo\s+game\s*boy(?!\s*color)|game\s*boy(?!\s*color)|gameboy(?!\s*color)|gb|handheld|color)(?=\s|$)/i
const FUTURE_PINBALL_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:visual\s+pinball|pinball\s*fx(?:\s*[123])?|zen\s+pinball|pc\s+games|gog(?:\.com)?|dos\s+box|windows\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce)|arcade|mame)(?=\s|$)/i
const GOG_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:gog\s+galaxy|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/i
const WINDOWS_ACTIVE_BREAK_RE = /(?:^|\s)(?:windows\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win3x|win\b|pc\b|pc\s+games|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|gog(?:\s+com)?|gog\s+galaxy|steam|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/i
const SCUMMVM_ACTIVE_BREAK_RE = /(?:^|\s)(?:(?<!scumm\s)vm\b|scumm\b(?!\s*vm)|adventure\s+games?|point\s+(?:and|&)\s+click|lucas\s*arts?|launcher|dos\s+box|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos\b|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\b|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|steam|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame)(?=\s|$)/i
const DOSBOX_ACTIVE_BREAK_RE = /(?:^|\s)(?:dos\b(?!\s*box)|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|pc|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|pc\s+games|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|arcade|mame|store|launcher)(?=\s|$)/i
const PCGAMES_ACTIVE_BREAK_RE = /(?:^|\s)(?:pc|games?|pc\s+gun\s+games|gun\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|teknoparrot|tekno\s+parrot|arcade|mame|store|launcher)(?=\s|$)/i
const TEKNOPARROT_ACTIVE_BREAK_RE = /(?:^|\s)(?:arcade|mame|gun\s+games|pc\s+games|windows(?:\s*(?:3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|95|98|me|xp|vista|7|8|10|11|2000|nt|ce))?|win\s*32|dos\s+box|ms\s*dos|msdos|steam|gog(?:\s+com)?|gog\s+galaxy|scummvm|openbor|big\s+fish\s+games|future\s+pinball|visual\s+pinball|pinball\s*fx(?:\s*[123])?|launcher)(?=\s|$)/i
const SEGA_SATURN_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:sega(?!\s+saturn\b)|ss|sega\s*cd|genesis|mega\s*drive|dreamcast|sega\s*32x|32x|saturn\s*st\s*[- ]?\s*v|st\s*[- ]?\s*v|saturn\s+gun\s+games)(?=\s|$)/i
const ATARI_JAGUAR_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:atari(?!\s+jaguar\b)|atari\s+jaguar\s+cd|jaguar\s+cd|jaguar\s+xj\s*220|xj\s*220|automotive|automobile|vehicle|cars?|animal|big\s+cat)(?=\s|$)/i
const PANASONIC_3DO_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:panasonic(?!\s+3do\b)|3do\s+m2|panasonic\s+m2|m2|fz\s*(?:1|10)|the\s+3do\s+company|3do\s+company|company\s+history|hardware\s+company)(?=\s|$)/i
const TANDY_COCO_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:tandy(?!\s+(?:trs[-\s]*80\s+color\s+computer|color\s+computer|coco)\b)|radio\s+shack(?!\s+color\s+computer\b)|trs[-\s]*80(?!\s+(?:color\s+computer|coco)\b)|(?<!tandy\s)(?<!trs\s80\s)(?<!trs80\s)(?<!trs-80\s)coco\s*[23]?\b|trs[-\s]*80\s+model\s*(?:i|ii|iii|iv|1|2|3|4)|trs[-\s]*80\s+mc\s*10|dragon\s*(?:32|64)?)(?=\s|$)/i
const XBOX360_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\s*360\b)|microsoft\s+xbox(?!\s*360\b)|original\s+xbox|xbox\s+classic|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)(?=\s|$)/i
const XBOX_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:microsoft(?!\s+xbox\b)|microsoft\s+xbox\s*360|xbox\s*360|x360|xbox\s+one|xbox\s+series|xbox\s+live\s+arcade|xbla)(?=\s|$)/i
const MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_RE = /(?:^|\s)(?:mattel(?!\s+intellivision\b)|intv|m\s+network|intellivision\s+(?:amico|flashback|lives)|amico)(?=\s|$)/i
const EXPLICIT_PLATFORM_CONTEXT_RE = /(?:^|[^a-z0-9])(?:nes|nintendo\s+entertainment\s+system|snes|super\s+nintendo|sega\s+genesis|genesis|sega\s+mega\s+drive|mega\s*drive|sega\s+dreamcast|dreamcast|dc|sega\s*[-]?\s*cd|segacd|mega\s*[-]?\s*cd|megacd|sega\s+mega\s*[-]?\s*cd|sega\s+megacd|sega\s+game\s+gear|game\s+gear|sega\s+master\s+system|master\s+system|sms|sega\s+mark\s+(?:iii|3)|bandai\s+wonderswan\s+color|bandai\s+wonder\s+swan\s+color|wonderswan\s+color|wonder\s+swan\s+color|wsc|bandai\s+wonderswan|bandai\s+wonder\s+swan|wonderswan|wonder\s+swan|colecovision|coleco\s+vision|sony\s+playstation\s+3|sony\s+playstation3|playstation\s+3|playstation3|ps3|sony\s+playstation\s+2|sony\s+playstation2|playstation\s+2|playstation2|ps2|sony\s+playstation|playstation|ps1|psx|ps\s+one|psone|atari\s+2600|2600|atari\s+vcs|atari\s+7800|7800|atari\s+jaguar|jaguar|atari\s+lynx|lynx|atari\s+st|atarist|atari\s+520\s*st|atari\s+1040\s*st|atari\s+ste|atari\s+mega\s+st|apple\s+ii(?:\s*plus|\+|e|c)?|apple\s+2(?:\s*plus|e|c)?|sinclair\s+zx\s+spectrum|zx\s+spectrum(?:\s*(?:48k|128k))?|spectrum(?:\s*(?:48k|128k))?|amstrad\s+cpc(?:\s*(?:464|664|6128))?|cpc\s*(?:464|664|6128)?|sharp\s+x\s*68000|x\s*68000|x68k|microsoft\s+windows\s+3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|windows\s+3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win\s*3\s*(?:\.?\s*x|x|\.?\s*0|\.?\s*1|\.?\s*11)|win3x|microsoft\s+msx\s*2\s*(?:\+|plus)|msx\s*2\s*(?:\+|plus)|msx2\s*(?:\+|plus)|microsoft\s+msx\s*2|msx\s*2|msx2|microsoft\s+msx(?:\s*1)?|msx\s*1|msx1|msx|nintendo\s+64\s*(?:dd|disk\s*drive)|n64\s*(?:dd|disk\s*drive)|64\s*dd|nintendo\s+64|n\s*64|nintendo\s+ds|nintendo\s+dual\s+screen|nds|ds|nintendo\s+game\s*cube|game\s*cube|gamecube|gcn|nec\s+turbografx\s*[-]?\s*cd|nec\s+turbo\s*grafx\s*[-]?\s*cd|turbografx\s*[-]?\s*cd|turbografxcd|turbo\s*grafx\s*[-]?\s*cd|turbo\s*cd|turbocd|turbo\s*duo|turboduo|pc\s*-?\s*engine\s+cd(?:\s*[-]?\s*rom\s*2)?|pc\s+engine\s+super\s+cd(?:\s*[-]?\s*rom\s*2)?|pce\s*[-]?\s*cd|pcecd|super\s+cd(?:\s*[-]?\s*rom\s*2)?|nec\s+turbografx\s*[-]?\s*16|turbografx\s*[-]?\s*16|turbo\s*grafx\s*[-]?\s*16|turbografx|turbo\s*grafx|tg\s*[-]?\s*16|pc\s+engine|nintendo\s+game\s+boy\s+advance|game\s+boy\s+advance|gba|game\s+boy\s+color|gbc|nintendo\s+game\s+boy|game\s+boy|gameboy|gb|nintendo\s+wii\s*ware|wii\s*ware|wiiware|commodore\s*64|commodore64|c64|microsoft\s+ms\s*[-]?\s*dos|ms\s*[-]?\s*dos|msdos|dos|commodore\s+amiga\s+cd\s*32|amiga\s+cd\s*32|commodore\s+cd\s*32|cd\s*[-]?\s*32|commodore\s+amiga|amiga\s+500|a500|amiga\s+600|a600|amiga\s+1200|a1200|amiga|saturn|xbox|arcade|mame)(?=$|[^a-z0-9])/i

const consoleContractForPlatform = (platform = '') => {
  const normalized = normalizeSubjectTitleKey(platform)
  if (!normalized) return null
  return CONSOLE_PLATFORM_CONTRACTS.find(contract =>
    normalizeSubjectTitleKey(contract.platform) === normalized ||
    contract.aliases.some(alias => normalizeSubjectTitleKey(alias) === normalized)
  ) || null
}

const isConsoleContractArchiveSubject = (subject = null) => Boolean(consoleContractForPlatform(subject?.platform || ''))

const detectPlatformSwitchFollowUp = (message = '', activeSubject = null) => {
  if (!activeSubject?.title) return false
  const text = String(message || '').trim()
  if (!text) return false
  if (messageMentionsDifferentGameThan(text, activeSubject.title)) return false
  // WHY(DEWEY-WRIGHT-ROUTE-01): "what about the SNES/home version" asks for
  // external version history of the active game, not another local arcade card.
  return PLATFORM_SWITCH_FOLLOWUP_RE.test(text) ||
    ((PLATFORM_SWITCH_PLATFORM_RE.test(text) || readyArchivePlatformContractForText(text) || WII_U_WARE_PLATFORM_CONTEXT_RE.test(text) || WII_U_VC_PLATFORM_CONTEXT_RE.test(text) || WII_U_PLATFORM_CONTEXT_RE.test(text) || XBOX360_PLATFORM_CONTEXT_RE.test(text) || NINTENDO_SWITCH_PLATFORM_CONTEXT_RE.test(text) || MATTEL_INTELLIVISION_PLATFORM_CONTEXT_RE.test(text) || PANASONIC_3DO_PLATFORM_CONTEXT_RE.test(text) || TANDY_COCO_PLATFORM_CONTEXT_RE.test(text) || SONY_PSP_MINIS_PLATFORM_CONTEXT_RE.test(text) || SONY_PSP_PLATFORM_CONTEXT_RE.test(text)) && PLATFORM_SWITCH_CONTEXT_RE.test(text))
}

const buildPlatformSwitchWrightQuery = (message = '', activeSubject = null) => {
  const text = String(message || '').trim()
  const title = String(activeSubject?.title || '').trim()
  if (!text || !title) return text
  const normalizedText = normalizeSubjectTitleKey(text)
  return hasSubjectTitleAlias(normalizedText, title) ? text : `${title} ${text}`.trim()
}

const shouldCarryActiveConsolePlatformForResolver = ({
  activeSubject = null,
  message = ''
} = {}) => {
  const text = String(message || '').trim()
  if (!text || !isConsoleContractArchiveSubject(activeSubject)) return false
  if (EXPLICIT_PLATFORM_CONTEXT_RE.test(text) || readyArchivePlatformContractForText(text) || WII_U_WARE_PLATFORM_CONTEXT_RE.test(text) || WII_U_VC_PLATFORM_CONTEXT_RE.test(text) || WII_U_PLATFORM_CONTEXT_RE.test(text) || XBOX360_PLATFORM_CONTEXT_RE.test(text) || NINTENDO_SWITCH_PLATFORM_CONTEXT_RE.test(text) || MATTEL_INTELLIVISION_PLATFORM_CONTEXT_RE.test(text) || PANASONIC_3DO_PLATFORM_CONTEXT_RE.test(text) || TANDY_COCO_PLATFORM_CONTEXT_RE.test(text) || SONY_PSP_MINIS_PLATFORM_CONTEXT_RE.test(text) || SONY_PSP_PLATFORM_CONTEXT_RE.test(text)) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'sony psp' && SONY_PSP_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'sony psp minis' && SONY_PSP_MINIS_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'nintendo ds' && NINTENDO_DS_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'nintendo switch' && NINTENDO_SWITCH_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'nintendo wii' && NINTENDO_WII_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'nintendo wiiware' && NINTENDO_WIIWARE_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'nintendo wii u ware' && NINTENDO_WII_U_WARE_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'nintendo wii u vc' && NINTENDO_WII_U_VC_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'nintendo wii u' && NINTENDO_WII_U_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'nintendo game boy color' && NINTENDO_GBC_EXCLUDED_PLATFORM_RE.test(text)) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'future pinball' && FUTURE_PINBALL_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'gog com' && GOG_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'windows' && WINDOWS_ACTIVE_BREAK_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'scummvm' && SCUMMVM_ACTIVE_BREAK_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'dos box' && DOSBOX_ACTIVE_BREAK_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'pc games' && PCGAMES_ACTIVE_BREAK_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'teknoparrot' && TEKNOPARROT_ACTIVE_BREAK_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'sega saturn' && SEGA_SATURN_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'atari jaguar' && ATARI_JAGUAR_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'panasonic 3do' && PANASONIC_3DO_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'tandy trs 80 color computer' && TANDY_COCO_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'microsoft xbox 360' && XBOX360_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'microsoft xbox' && XBOX_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  if (normalizeSubjectTitleKey(activeSubject.platform) === 'mattel intellivision' && MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_RE.test(normalizeSubjectTitleKey(text))) return false
  // WHY(DEWEY-CONSOLE-CONTRACT-07): after a contracted console card, bare
  // new-title turns like "NBA Jam" should keep platform without reusing title.
  return !ARCADE_MEDIA_CONTEXT_RE.test(text)
}

const buildNoMediaFallbackEvidence = ({
  attemptedTitle = '',
  activeSubject = null,
  fallbackAction = 'wright_search'
} = {}) => {
  const title = String(attemptedTitle || activeSubject?.title || '').trim()
  const platform = String(activeSubject?.platform || '').trim()
  return {
    found: false,
    status: 'not_found',
    media_status: 'not_found',
    attempted_title: title,
    fallback_action: fallbackAction,
    game: title ? { title, platform } : null
  }
}

const buildWrightGroundedReply = (searchResult = null) => {
  const diagnostic = searchResult?.diagnostic || {}
  if (diagnostic.persona !== 'wright') return ''
  const firstItem = Array.isArray(searchResult?.items) ? searchResult.items[0] : null
  return String(
    searchResult?.answer ||
    searchResult?.summary ||
    firstItem?.description ||
    ''
  ).trim()
}

const shouldReuseActiveSubjectForResolver = ({
  activeSubject = null,
  archiveAffirmationFollowUp = false,
  isMediaIntent = false,
  message = '',
  requestedVisualIntent = ''
} = {}) => {
  if (!activeSubject?.title) return false
  // WHY(DEWEY-STICKY-SUBJECT-01): a new game name in the turn must not resurrect the previous resolver subject.
  if (messageMentionsDifferentGameThan(message, activeSubject.title)) return false
  if (archiveAffirmationFollowUp || isMediaIntent) return true
  if (!requestedVisualIntent) return false

  const normalized = String(message || '').trim()
  // WHY(DEWEY-WIRE-03): broad lore turns can change answer subjects; only titleless visual follow-ups may inherit old media context.
  return ACTIVE_SUBJECT_VISUAL_FOLLOWUP_RE.test(normalized) ||
    ACTIVE_SUBJECT_PRONOUN_VISUAL_RE.test(normalized)
}

const shouldReconcileAnswerSubjectFromReply = ({
  cleanReply = '',
  archiveAffirmationFollowUp = false,
  isMediaIntent = false,
  mediaResolveResult = null,
  shouldUseGallery = false
} = {}) => {
  if (!shouldUseGallery || archiveAffirmationFollowUp) return false
  if (!String(cleanReply || '').trim()) return false
  const originalResolverNeedsCorrection = !mediaResolveResult?.found || isResolverClosestMatch(mediaResolveResult)
  if (isMediaIntent) {
    // WHY(DEWEY-WIRE-03c): STT can garble a media ask while Dewey's prose names the corrected title.
    return originalResolverNeedsCorrection
  }
  return originalResolverNeedsCorrection
}
const DEFAULT_PROFILE_OPTIONS = [
  { userId: 'guest', displayName: 'Guest', initials: 'GU' },
  { userId: 'dad', displayName: 'Dad', initials: 'DA' },
  { userId: 'mom', displayName: 'Mom', initials: 'MO' },
  { userId: 'tim', displayName: 'Tim', initials: 'TI' },
  { userId: 'sarah', displayName: 'Sarah', initials: 'SA' }
]

// AA_HANDOFF_TRUTH — 2026-04-13
// Semantic routing: chips are driven by the backend target_gem field,
// not frontend keyword heuristics. PANEL_TARGET_MAP normalizes emitted
// specialist IDs to agent values that Assistants.jsx already recognizes.
const PANEL_TARGET_MAP = {
  controller_chuck: { id: 'controller_chuck', label: 'Controller Chuck' },
  console_wizard: { id: 'console_wizard', label: 'Control-a-Wizard (Controllers)' },
  gunner: { id: 'gunner', label: 'Gunner (Light Guns)' },
  led_blinky: { id: 'led-blinky', label: 'LED Blinky (Lighting)' },
  led: { id: 'led', label: 'LED Blinky (Lighting)' },
  'led-blinky': { id: 'led-blinky', label: 'LED Blinky (Lighting)' },
  launchbox: { id: 'launchbox', label: 'LaunchBox LoRa' },
  voice: { id: 'voice', label: 'Vicky Voice' },
  // Doc (system health). Maps the backend-emitted specialist IDs to the
  // 'doc' agent that Assistants.jsx already recognizes. The chip path is
  // wired here; the Dewey prompt still suppresses Doc routing in V1, so this
  // fires only once the backend emits a [ROUTE: doc] / [ROUTE: system_health] tag.
  doc: { id: 'doc', label: 'Doc (System Health)' },
  system_health: { id: 'doc', label: 'Doc (System Health)' },
  'system-health': { id: 'doc', label: 'Doc (System Health)' },
  // WHY(DEWEY-9 R3): Sam was the May-audit holdout; Scorekeeper is a live Assistants route now.
  sam: { id: 'scorekeeper', label: 'Scorekeeper Sam' },
  scorekeeper: { id: 'scorekeeper', label: 'Scorekeeper Sam' },
}

const ASSISTANTS_AGENT_ALLOWLIST = new Set([
  'controller_chuck',
  'console_wizard',
  'gunner',
  'led',
  'led-blinky',
  'launchbox',
  'voice',
  'doc',
  'scorekeeper'
])

const buildSemanticChips = (targetGem) => {
  if (!targetGem) return []
  const normalized = PANEL_TARGET_MAP[String(targetGem).trim()]
  if (!normalized || !ASSISTANTS_AGENT_ALLOWLIST.has(normalized.id)) return []
  return [{ id: normalized.id, label: normalized.label, sourceId: targetGem }]
}

const WAITING_LINES = [
  'Let me check the archive...',
  'Digging through the cabinet records...',
  'Pulling that thread from the arcade shelves...'
]

const buildWaitingCopy = (message = '') => {
  const lower = message.toLowerCase()
  if (/\b(news|headline|latest|recent)\b/.test(lower)) return 'Checking the news wire...'
  if (/\b(light|lights|led|button|joystick|control|controller|gun|launch|rom|voice|mic)\b/.test(lower)) {
    return 'Finding the right specialist bench...'
  }
  if (/\b(cabinet|arcade|history|pac-man|pacman|donkey kong|galaga|space invaders)\b/.test(lower)) {
    return 'Digging through the cabinet records...'
  }

  const index = Math.abs(Array.from(message).reduce((sum, char) => sum + char.charCodeAt(0), 0)) % WAITING_LINES.length
  return WAITING_LINES[index]
}

const htmlToPlainText = (value = '') => {
  if (!value) return ''
  return value
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<\/?[^>]+(>|$)/g, '')
    .replace(/&nbsp;/gi, ' ')
    .replace(/\r/g, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

const stripMachineTags = (value = '') => String(value || '')
  .replace(/\[ROUTE:\s*[^\]]+\]/gi, '')
  .replace(/\[MEDIA:\s*\{[^]*?\}\s*\]/gi, '')
  .trim()

const splitSpeechSentences = (value = '') => (
  String(value || '')
    .match(/[^.!?]+[.!?]+(?:\s|$)|[^.!?]+$/g) || []
).map(part => part.trim()).filter(Boolean)

const trimSpeechToLength = (value = '', maxChars = DEWEY_TTS_MAX_CHARS) => {
  const text = String(value || '').trim()
  if (text.length <= maxChars) return text

  const slice = text.slice(0, maxChars)
  const lastSpace = slice.lastIndexOf(' ')
  const trimmed = (lastSpace > 80 ? slice.slice(0, lastSpace) : slice).trim()
  return /[.!?]$/.test(trimmed) ? trimmed : `${trimmed}.`
}

const buildDeweySpeechText = (value = '') => {
  const text = stripMachineTags(htmlToPlainText(value)).replace(/\s+/g, ' ').trim()
  if (!text) return ''

  const sentences = splitSpeechSentences(text)
  const shortSpeech = sentences.length
    ? sentences.slice(0, DEWEY_TTS_MAX_SENTENCES).join(' ')
    : text

  return trimSpeechToLength(shortSpeech)
}

// WHY(DEWEY-VOICE-TEXT-01): chat must render the same stripped plain text the speech chunker sees when voice is off.
const buildDeweyDisplayText = (value = '') => buildDeweySpeechText(value)

const formatAssistantResponse = (value = '') => {
  if (!value) return ''
  return value.trim().replace(/\n/g, '<br>')
}

const escapeHtml = (value = '') => String(value)
  .replace(/&/g, '&amp;')
  .replace(/</g, '&lt;')
  .replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;')
  .replace(/'/g, '&#39;')

const formatUserMessage = (value = '') => escapeHtml(value).trim().replace(/\n/g, '<br>')

const hashArchiveIdentity = (value = '') => {
  let hash = 0
  for (const char of String(value || '')) {
    hash = ((hash << 5) - hash) + char.charCodeAt(0)
    hash |= 0
  }
  return Math.abs(hash).toString(36)
}

const getArchiveIdentityParts = (itemOrTitle = {}) => {
  if (itemOrTitle && typeof itemOrTitle === 'object') {
    const kind = itemOrTitle.kind || itemOrTitle.mediaKind || (itemOrTitle.videoUrl ? 'video' : 'image')
    return [
      itemOrTitle.title || itemOrTitle.gameTitle || 'archive-card',
      itemOrTitle.platform || '',
      kind,
      itemOrTitle.mediaFolder || itemOrTitle.folder || '',
      itemOrTitle.manualUrl || itemOrTitle.videoUrl || itemOrTitle.image || itemOrTitle.imageUrl || itemOrTitle.url || itemOrTitle.poster || ''
    ]
  }
  return [String(itemOrTitle || 'archive-card')]
}

const makeArchiveId = (source, itemOrTitle, index = 0) => {
  const identityParts = getArchiveIdentityParts(itemOrTitle)
  const slug = String(identityParts[0] || 'archive-card')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
  const identityHash = hashArchiveIdentity([source, ...identityParts].join('|'))
  // WHY(DEWEY-MEDIA-TRUTH-01): title-only keys reused stale card state when the same game showed different media.
  return `${source || 'archive'}-${slug || 'card'}-${identityHash}-${index}`
}

const normalizeGalleryItem = (item = {}) => {
  const kind = String(item.kind || item.mediaKind || (item.videoUrl ? 'video' : 'image')).toLowerCase()
  const isManual = kind === 'manual' || /\.pdf(?:$|\?)/i.test(String(item.manualUrl || item.url || ''))
  const mediaKind = isManual ? 'manual' : (kind === 'video' ? 'video' : 'image')
  const videoUrl = mediaKind === 'video' ? (item.videoUrl || item.url || '') : ''
  const manualUrl = mediaKind === 'manual' ? (item.manualUrl || item.url || '') : ''
  const poster = item.poster || item.thumbnail || item.image || item.imageUrl || ''

  return {
    title: item.title || 'Archive item',
    gameTitle: item.gameTitle || item.canonicalTitle || item.baseTitle || '',
    publisher: item.publisher || item.developer || '',
    year: String(item.year || ''),
    genre: item.genre || '',
    platform: item.platform || '',
    cpu: item.cpu || '',
    resolution: item.resolution || '',
    description: item.description || '',
    tags: Array.isArray(item.tags) ? item.tags : [],
    kind: mediaKind,
    videoUrl,
    manualUrl,
    url: item.url || manualUrl || videoUrl || '',
    poster,
    image: mediaKind === 'manual' ? '' : (item.image || item.imageUrl || poster || ''),
    era: item.era || '',
    eraDescription: item.eraDescription || item.era_description || '',
    source: item.source || '',
    sourceProvider: item.sourceProvider || item.provider || '',
    sourceLabel: item.sourceLabel || (isWebMediaSource(item) ? 'from the web' : ''),
    sourceUrl: item.sourceUrl || item.source_url || '',
    mediaFolder: item.mediaFolder || item.folder || ''
  }
}

const buildArchiveCardsFromItems = (items = [], source = 'lore_search') => {
  const normalizedItems = (items || [])
    .map(normalizeGalleryItem)
    .filter(item => item.title || item.image || item.videoUrl || item.manualUrl || item.description)
    .map((item, index) => ({ item, index }))
    .sort((left, right) =>
      Number(isWebMediaSource(left.item)) - Number(isWebMediaSource(right.item)) ||
      left.index - right.index
    )
    .map(entry => entry.item)
  if (!normalizedItems.length) return []

  const primary = normalizedItems[0]
  const supportVideo = normalizedItems.find(item => item.kind === 'video' && item.videoUrl)
  const supportManual = normalizedItems.find(item => item.kind === 'manual' && item.manualUrl)
  const subtitle = [primary.year, primary.publisher, primary.genre].filter(Boolean).join(' | ')
  return [{
    id: makeArchiveId(source, primary, 0),
    title: primary.title,
    subtitle,
    // WHY(DEWEY-CARD-LENGTH-01): LaunchBox notes can be thousands of
    // characters; inline chat cards must stay scannable on the cabinet.
    description: truncateArchiveText(primary.description || primary.eraDescription || '', 220),
    imageUrl: primary.image || '',
    poster: primary.poster || primary.image || '',
    videoUrl: primary.videoUrl || '',
    supportVideoUrl: primary.videoUrl ? '' : supportVideo?.videoUrl || '',
    supportVideoPoster: supportVideo?.poster || supportVideo?.image || primary.image || '',
    manualUrl: supportManual?.manualUrl || '',
    manualLabel: supportManual?.genre || supportManual?.mediaFolder || 'Manual',
    mediaKind: primary.kind || (primary.videoUrl ? 'video' : 'image'),
    mediaType: primary.genre || 'Archive image',
    source: primary.source || source,
    collectionSource: source,
    sourceProvider: primary.sourceProvider || '',
    sourceLabel: primary.sourceLabel || (isWebMediaSource(primary) ? 'from the web' : ''),
    expandedItems: normalizedItems
  }]
}

const getArchiveText = (value = '') => htmlToPlainText(String(value || '')).replace(/\s+/g, ' ').trim()

const truncateArchiveText = (value = '', maxLength = 240) => {
  const text = getArchiveText(value)
  if (text.length <= maxLength) return text
  const slice = text.slice(0, maxLength)
  const lastSpace = slice.lastIndexOf(' ')
  return `${lastSpace > 80 ? slice.slice(0, lastSpace) : slice}...`
}

const getArchiveYear = (game = {}) => getArchiveText(game.year || (game.releaseDate ? String(game.releaseDate).slice(0, 4) : ''))

const hasResolverMedia = (resolveResult = {}) => Boolean(
  resolveResult?.primaryMedia ||
  resolveResult?.primaryImage ||
  resolveResult?.primaryVideo ||
  (Array.isArray(resolveResult?.images) && resolveResult.images.length > 0) ||
  (Array.isArray(resolveResult?.videos) && resolveResult.videos.length > 0)
)

const hasResolverMetadata = (game = {}) => (
  Boolean(getArchiveYear(game)) ||
  ['platform', 'developer', 'publisher', 'genre', 'series', 'maxPlayers']
    .some(field => Boolean(getArchiveText(game[field])))
)

const canAnswerFromLocalResolver = (resolveResult = null) => {
  const game = resolveResult?.game || {}
  return resolveResult?.found === true &&
    Boolean(getArchiveText(game.title)) &&
    (
      Boolean(getArchiveText(game.notes)) ||
      hasResolverMetadata(game) ||
      hasResolverMedia(resolveResult)
    )
}

const joinArchiveFailureLabels = (labels = []) => {
  if (labels.length <= 1) return labels[0] || 'live Dewey services'
  if (labels.length === 2) return `${labels[0]} and ${labels[1]}`
  return `${labels.slice(0, -1).join(', ')}, and ${labels[labels.length - 1]}`
}

const buildLocalArchiveDegradedNote = ({ chatFailed = false, searchFailed = false, mediaFailed = false } = {}) => {
  const failedServices = [
    chatFailed ? 'live Dewey chat' : '',
    searchFailed ? 'archive search' : '',
    mediaFailed ? 'media lookup' : ''
  ].filter(Boolean)

  if (!failedServices.length) return ''
  return `${joinArchiveFailureLabels(failedServices)} is unavailable; this answer uses local LaunchBox archive evidence only.`
}

const buildLiveChatUnavailableReply = (resolveResult = null) => {
  const requestedTitle = getArchiveText(resolveResult?.requestedTitleText || resolveResult?.requestedTitle)
  if (requestedTitle && resolveResult?.catalogStatus === 'platform_mismatch') {
    return `Live Dewey chat is unavailable right now, and I could not find ${requestedTitle} on the requested platform in the local LaunchBox archive.`
  }
  if (requestedTitle && resolveResult?.catalogStatus === 'miss') {
    // WHY(DEWEY-DISCUSSION-01): discussion turns name a subject; if chat is down, report the local miss instead of blaming context.
    return `Live Dewey chat is unavailable right now, and I could not find ${requestedTitle} in the local LaunchBox archive.`
  }

  return 'Live Dewey chat is unavailable right now. I can still check local LaunchBox media if you give me a game and artwork type.'
}

const buildLocalArchiveSummary = (notes = '') => {
  const cleaned = getArchiveText(notes)
  if (!cleaned) return ''

  const firstSentence = cleaned.match(/^.{24,220}?[.!?](?:\s|$)/)?.[0]?.trim()
  // WHY(DEWEY-SPEECH-03): when live chat is down, LaunchBox notes can be
  // hundreds of words long; Dewey needs a spoken fallback, not a database dump.
  return truncateArchiveText(firstSentence || cleaned, 220)
}

const getLocalArchivePrimaryMediaLabel = (resolveResult = null) => getArchiveText(
  resolveResult?.primaryMedia?.type ||
  resolveResult?.primaryImage?.type ||
  resolveResult?.primaryVideo?.type ||
  resolveResult?.images?.[0]?.type ||
  resolveResult?.videos?.[0]?.type ||
  ''
)

const buildLocalArchiveMediaTruthLine = (resolveResult = null) => {
  if (resolveResult?.requestedMediaFound !== false) return ''

  const localAlternateNote = getArchiveText(resolveResult?.localAlternateNote)
  if (localAlternateNote) return localAlternateNote

  const requestedMediaType = getArchiveText(resolveResult?.requestedMediaType).replace(/^Arcade\s+-\s*/i, '')
  if (!requestedMediaType) return ''

  const primaryMediaLabel = getLocalArchivePrimaryMediaLabel(resolveResult)
  // WHY(DEWEY-MEDIA-TRUTH-01): exact cabinet/marquee misses must not be described as if the requested asset was found.
  return primaryMediaLabel
    ? `I do not have local ${requestedMediaType} media for that request yet, so I used local ${primaryMediaLabel} instead.`
    : `I do not have local ${requestedMediaType} media for that request yet.`
}

const appendLocalArchiveDegradedNote = (lines = [], failureState = {}) => {
  const degradedNote = buildLocalArchiveDegradedNote(failureState)
  if (degradedNote) {
    // WHY(DEWEY-WIRE-01): when chat/search is degraded, the UI must say which local source is carrying the answer.
    lines.push(degradedNote)
  }
  return lines
}

const buildLocalArchiveMetadataReply = (message = '', resolveResult = null, failureState = {}) => {
  if (!isDeweyArchiveMetadataRequest(message) || !canAnswerFromLocalResolver(resolveResult)) return ''

  const game = resolveResult.game || {}
  const title = getArchiveText(game.title)
  const year = getArchiveYear(game)
  const platform = getArchiveText(game.platform)
  const developer = getArchiveText(game.developer)
  const publisher = getArchiveText(game.publisher)
  const lower = String(message || '').toLowerCase()
  const makerParts = [
    developer ? `developed by ${developer}` : '',
    publisher ? `published by ${publisher}` : ''
  ].filter(Boolean)
  const lines = []

  if (year && /\b(?:what\s+year|when\s+(?:did|was)|release(?:d)?\s+year|came\s+out|come\s+out)\b/i.test(lower)) {
    lines.push(platform ? `${title} came out in ${year} on ${platform}.` : `${title} came out in ${year}.`)
  } else if (makerParts.length && /\b(?:who\s+(?:made|developed)|developer|maker)\b/i.test(lower)) {
    lines.push(`${title} was ${makerParts.join(' and ')}.`)
  } else if (publisher && /\b(?:who\s+published|publisher)\b/i.test(lower)) {
    lines.push(`${title} was published by ${publisher}.`)
  } else if (platform && /\b(?:what|which)\s+(?:platform|console|system)\b/i.test(lower)) {
    lines.push(`${title} is listed in the local LaunchBox archive for ${platform}.`)
  }

  if (!lines.length) return ''
  appendLocalArchiveDegradedNote(lines, failureState)
  return lines.join('\n\n')
}

const buildLocalArchiveReply = (resolveResult = null, failureState = {}, options = {}) => {
  if (!canAnswerFromLocalResolver(resolveResult)) return ''

  const metadataReply = buildLocalArchiveMetadataReply(options.message, resolveResult, failureState)
  if (metadataReply) return metadataReply

  const game = resolveResult.game || {}
  const title = getArchiveText(game.title)
  const mediaTruthLine = buildLocalArchiveMediaTruthLine(resolveResult)
  const notes = buildLocalArchiveSummary(game.notes)
  const year = getArchiveYear(game)
  const platform = getArchiveText(game.platform)
  const developer = getArchiveText(game.developer || game.publisher)
  const metadata = [
    platform ? `Platform: ${platform}` : '',
    year ? `Year: ${year}` : '',
    developer ? `Maker: ${developer}` : ''
  ].filter(Boolean)

  const lines = [`I found ${title} in the local LaunchBox archive.`]
  if (mediaTruthLine) lines.push(mediaTruthLine)
  if (metadata.length) lines.push(metadata.join(' | '))
  if (notes) lines.push(notes)

  appendLocalArchiveDegradedNote(lines, failureState)

  return lines.join('\n\n')
}

const buildArchiveCardsFromImages = (images = [], fallbackTitle = 'Archive image') => (
  (images || [])
    .filter(Boolean)
    .slice(0, 1)
    .map((imageUrl, index) => ({
      id: makeArchiveId('dewey_chat_gallery_images', { title: fallbackTitle, image: imageUrl }, index),
      title: fallbackTitle,
      subtitle: 'Dewey archive media',
      description: '',
      imageUrl,
      mediaType: 'Image',
      source: 'dewey_chat_gallery_images',
      expandedItems: []
    }))
)

const InlineArchiveCard = ({ card, onOpenArchive, onPreviewImage }) => {
  const [imageFailed, setImageFailed] = useState(false)
  if (!card) return null

  const mediaKind = card.mediaKind || (card.videoUrl ? 'video' : 'image')
  const hasVideo = mediaKind === 'video' && Boolean(card.videoUrl)
  const hasSupportVideo = !hasVideo && Boolean(card.supportVideoUrl)
  const hasManual = Boolean(card.manualUrl)
  const hasImage = Boolean(card.imageUrl) && !imageFailed
  const canOpenArchive = Array.isArray(card.expandedItems) && card.expandedItems.length > 0
  const canPreviewImage = !hasVideo && hasImage && typeof onPreviewImage === 'function'
  const canPreviewSupportVideo = hasSupportVideo && typeof onPreviewImage === 'function'
  const mediaLabel = card.mediaType || (hasVideo ? 'Gameplay Video' : 'Archive image')
  const sourceLabel = card.sourceLabel || (isWebMediaSource(card) ? 'from the web' : '')
  const handleOpenArchive = () => {
    if (canOpenArchive) onOpenArchive?.(card)
  }
  const handleSupportVideoPreview = () => {
    if (!canPreviewSupportVideo) return
    const expandedItems = Array.isArray(card.expandedItems) ? card.expandedItems : []
    const supportVideo = expandedItems.find(item => item.kind === 'video' && item.videoUrl === card.supportVideoUrl) || {
      title: `${card.title || 'Archive'} Gameplay Video`,
      gameTitle: card.title || '',
      genre: 'Gameplay Video',
      kind: 'video',
      videoUrl: card.supportVideoUrl,
      poster: card.supportVideoPoster || card.imageUrl || '',
      image: card.supportVideoPoster || card.imageUrl || '',
      source: card.source || '',
      sourceLabel
    }
    // WHY(DEWEY-CONSOLE-BUNDLE-01): console cards should keep box art as the face while still exposing the local video snap.
    onPreviewImage(supportVideo, expandedItems.length ? expandedItems : [supportVideo])
  }
  const handlePreviewImage = () => {
    if (!canPreviewImage) return
    const expandedItems = Array.isArray(card.expandedItems) && card.expandedItems.length > 0
      ? card.expandedItems
      : [{
          title: card.title || mediaLabel,
          image: card.imageUrl,
          imageUrl: card.imageUrl,
          poster: card.poster || card.imageUrl,
          description: card.description || '',
          genre: mediaLabel,
          kind: mediaKind,
          videoUrl: card.videoUrl || '',
          source: card.source || '',
          sourceProvider: card.sourceProvider || '',
          sourceLabel
        }]
    onPreviewImage({
      title: card.title || mediaLabel,
      image: card.imageUrl,
      imageUrl: card.imageUrl,
      poster: card.poster || card.imageUrl,
      description: card.description || '',
      genre: mediaLabel,
      kind: mediaKind,
      videoUrl: card.videoUrl || '',
      source: card.source || '',
      sourceProvider: card.sourceProvider || '',
      sourceLabel
    }, expandedItems)
  }

  return (
    <article className="dh-inline-archive-card">
      {hasVideo ? (
        <div className="dh-inline-archive-media dh-inline-archive-media-video">
          <video
            src={card.videoUrl}
            poster={card.poster || card.imageUrl || undefined}
            controls
            playsInline
            preload="metadata"
            aria-label={`${card.title || 'Gameplay'} video snap`}
          />
        </div>
      ) : canPreviewImage ? (
        <button
          type="button"
          className="dh-inline-archive-media dh-inline-archive-media-button"
          onClick={handlePreviewImage}
          aria-label={`Open ${card.title || 'archive image'} image`}
        >
          {hasImage ? (
            <img src={card.imageUrl} alt={card.title || mediaLabel} onError={() => setImageFailed(true)} />
          ) : (
            <div className="dh-inline-archive-fallback" aria-hidden="true">
              <span className="material-symbols-outlined">image</span>
            </div>
          )}
        </button>
      ) : (
        <div className="dh-inline-archive-media">
          {hasImage ? (
            <img src={card.imageUrl} alt={card.title || mediaLabel} onError={() => setImageFailed(true)} />
          ) : (
            <div className="dh-inline-archive-fallback" aria-hidden="true">
              <span className="material-symbols-outlined">image</span>
            </div>
          )}
        </div>
      )}
      <div className="dh-inline-archive-copy">
        <div className="dh-inline-archive-kicker-row">
          <div className="dh-inline-archive-kicker">{mediaLabel}</div>
          {sourceLabel && <span className="dh-inline-archive-source-tag">{sourceLabel}</span>}
        </div>
        <h4>{card.title || 'Archive card'}</h4>
        {card.subtitle && <p className="dh-inline-archive-subtitle">{card.subtitle}</p>}
        {card.description && <p className="dh-inline-archive-description">{card.description}</p>}
        {(hasSupportVideo || hasManual || canOpenArchive) && (
          <div className="dh-inline-archive-actions">
            {hasSupportVideo && (
              <button type="button" className="dh-inline-archive-action" onClick={handleSupportVideoPreview}>
                Video
              </button>
            )}
            {hasManual && (
              <a className="dh-inline-archive-action" href={card.manualUrl} target="_blank" rel="noreferrer">
                Manual
              </a>
            )}
            {canOpenArchive && (
              <button type="button" className="dh-inline-archive-action" onClick={handleOpenArchive}>
                View Archive
              </button>
            )}
          </div>
        )}
      </div>
    </article>
  )
}

// Build a concise handoff summary using the last two sentences
// and cap to a reasonable length for clean chips/URLs.
const buildHandoffSummary = (text = '', opts = {}) => {
  const { maxChars = 200, maxSentences = 2 } = opts || {}
  const t = (text || '').trim()
  if (!t) return ''

  // Split into sentence-like chunks, preserving end punctuation.
  const chunks = t.match(/[^.!?]+[.!?]*/g) || [t]
  const selected = chunks.slice(Math.max(0, chunks.length - maxSentences))
  let summary = (selected.join(' ') || t).trim()

  if (summary.length > maxChars) {
    const slice = summary.slice(0, maxChars)
    const lastSpace = slice.lastIndexOf(' ')
    summary = (lastSpace > 0 ? slice.slice(0, lastSpace) : slice) + '...'
  }
  return summary
}

// Parse structured ```json blocks from AI response, returning { text, media }
const parseMediaPayload = (raw = '') => {
  const jsonBlockRe = /```json\s*([\s\S]*?)```/g
  let media = null
  let text = raw

  const match = jsonBlockRe.exec(raw)
  if (match) {
    try {
      media = JSON.parse(match[1].trim())
    } catch (e) {
      console.warn('[Dewey] Failed to parse media JSON block:', e)
    }
    // Strip the JSON block from the visible text
    text = raw.replace(match[0], '').trim()
  }
  return { text, media }
}

// Default gallery items shown before any game query
const DEFAULT_GALLERY = [
  { title: 'Donkey Kong', publisher: 'Nintendo', year: '1981', genre: 'Platform', image: '/dewey-trivia.png', description: 'Shigeru Miyamoto\'s debut masterpiece introduced Jumpman and the princess-rescue formula.' },
  { title: 'PAC-MAN', publisher: 'Namco', year: '1980', genre: 'Maze Chase', image: '/dewey-arcade.png', description: 'The yellow pie-chart that ate the world. Toru Iwatani\'s masterpiece shifted arcades from shooters to mass appeal.', tags: ['Iconic'] },
  { title: 'Galaga', publisher: 'Namco', year: '1981', genre: 'Fixed Shooter', image: '/dewey-recommend.png', description: 'The sequel to Galaxian perfected the fixed-shooter formula with its dual-ship capture mechanic.' }
]

const DEFAULT_LORE = 'The Golden Age of Arcade Games was a peak era of arcade video game popularity, innovation, and earnings. From space shooters to maze chases, these cabinets defined a generation\'s culture.'
const DEFAULT_ERA = 'Era Analysis: 1978-1983'

const buildConversationHistory = (history = []) => (
  (history || [])
    .filter(msg => msg.role === 'user' || msg.role === 'dewey')
    .slice(-MAX_HISTORY_MESSAGES)
    .map(msg => ({
      role: msg.role === 'user' ? 'user' : 'dewey',
      content: htmlToPlainText(msg.text)
    }))
)

const buildPreferenceSummary = (preferences = {}) => {
  const parts = []
  const genres = Array.isArray(preferences?.genres) ? preferences.genres.filter(Boolean) : []
  const franchises = Array.isArray(preferences?.franchises) ? preferences.franchises.filter(Boolean) : []
  const keywords = Array.isArray(preferences?.keywords) ? preferences.keywords.filter(Boolean) : []

  if (genres.length) parts.push(`Favorite genres: ${genres.join(', ')}`)
  if (franchises.length) parts.push(`Favorite franchises: ${franchises.join(', ')}`)
  if (keywords.length) parts.push(`Keywords: ${keywords.join(', ')}`)

  return parts.join('. ') || 'No saved preferences yet - ask quick follow-ups to learn their tastes.'
}

const readReferencePhotoAsDataUrl = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader()
  reader.onload = () => {
    if (typeof reader.result === 'string' && reader.result) {
      resolve(reader.result)
      return
    }
    reject(new Error('Reference photo reader returned no image data.'))
  }
  reader.onerror = () => reject(reader.error || new Error('Reference photo reader failed.'))
  reader.readAsDataURL(file)
})

const streamDeweyChat = async ({
  message,
  userName,
  preferenceSummary,
  conversationHistory,
  activeSubject,
  mediaEvidence,
  referenceImageBase64,
  onTimingEvent,
  onReplyDelta
}) => {
  const response = await fetch(`${getGatewayUrl()}/api/local/dewey/chat`, {
    method: 'POST',
    headers: buildStandardHeaders({
      panel: 'dewey',
      scope: 'state',
      extraHeaders: { 'Content-Type': 'application/json' }
    }),
    body: JSON.stringify({
      message,
      user_name: userName,
      preference_summary: preferenceSummary,
      conversation_history: conversationHistory,
      active_subject: activeSubject || null,
      media_evidence: mediaEvidence || null,
      reference_image_base64: referenceImageBase64 || null
    })
  })

  if (!response.ok) {
    const errorText = await response.text().catch(() => '')
    let detail = response.statusText
    if (errorText) {
      try {
        const parsed = JSON.parse(errorText)
        detail = parsed?.detail || detail
      } catch {
        detail = errorText
      }
    }
    throw new Error(detail || 'Dewey chat request failed')
  }

  if (!response.body) {
    return { reply: await response.text(), targetGem: null, galleryImages: [], galleryMedia: [], llmMediaRequest: null }
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let reply = ''
  let targetGem = null
  let galleryImages = []
  let galleryMedia = []
  let llmMediaRequest = null
  let buffer = ''
  let sawFirstDelta = false

  const processLine = (line) => {
    const payload = line.slice(6)
    try {
      const parsed = JSON.parse(payload)
      if (parsed?.delta) {
        if (!sawFirstDelta) {
          sawFirstDelta = true
          onTimingEvent?.('first_response_delta')
        }
        const delta = String(parsed.delta)
        reply += delta
        onReplyDelta?.(delta)
      }
      if (parsed?.done && parsed.target_gem) {
        targetGem = parsed.target_gem
      }
      if (parsed?.done && Array.isArray(parsed.gallery_images)) {
        galleryImages = parsed.gallery_images.filter(Boolean)
      }
      if (parsed?.done && Array.isArray(parsed.gallery_media)) {
        galleryMedia = parsed.gallery_media.filter(Boolean)
      }
      if (parsed?.done && parsed.llm_media_request && typeof parsed.llm_media_request === 'object') {
        llmMediaRequest = parsed.llm_media_request
      }
      if (parsed?.done) {
        onTimingEvent?.('stream_done', {
          galleryImages: galleryImages.length,
          galleryMedia: galleryMedia.length,
          llmMediaStatus: llmMediaRequest?.status || ''
        })
      }
    } catch {
      if (!sawFirstDelta) {
        sawFirstDelta = true
        onTimingEvent?.('first_response_delta')
      }
      reply += payload
      onReplyDelta?.(payload)
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    const events = buffer.split('\n\n')
    buffer = events.pop() || ''

    for (const event of events) {
      const lines = event.split('\n').filter(line => line.startsWith('data: '))
      for (const line of lines) processLine(line)
    }
  }

  buffer += decoder.decode()
  if (buffer.trim()) {
    const lines = buffer.split('\n').filter(line => line.startsWith('data: '))
    for (const line of lines) processLine(line)
  }

  return { reply, targetGem, galleryImages, galleryMedia, llmMediaRequest }
}

export default function DeweyPanel() {
  // Get shared profile from context (reactive tenancy)
  const { profile: sharedProfile, setProfileSnapshot, refreshProfile } = useProfileContext()
  const navigate = useNavigate()
  const location = useLocation()
  const isOverlayMode = useMemo(() => {
    const params = new URLSearchParams(location.search)
    return params.get('mode') === 'overlay'
  }, [location.search])

  // State management
  const [triviaMode, setTriviaMode] = useState(false)
  const [newsMode, setNewsMode] = useState(false)
  const [isDeweyResponding, setIsDeweyResponding] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [voiceEnabled, setVoiceEnabled] = useState(true)
  const [isDeweySpeaking, setIsDeweySpeaking] = useState(false)
  const [messages, setMessages] = useState([
    {
      role: 'dewey',
      text: "Archive lights are on. I'm Dewey, your arcade historian.<br><br>Ask me about a cabinet classic, trivia, news, or what kind of help you need, and I'll point you to the right specialist.",
      timestamp: new Date()
    }
  ])
  const [input, setInput] = useState('')
  const [voiceInputState, setVoiceInputState] = useState('idle')
  const [showTypingIndicator, setShowTypingIndicator] = useState(false)
  const [waitingCopy, setWaitingCopy] = useState('')
  const [recommendedPanels, setRecommendedPanels] = useState([])
  const [handoffText, setHandoffText] = useState('')
  const [galleryItems, setGalleryItems] = useState(DEFAULT_GALLERY)
  const [loreText, setLoreText] = useState(DEFAULT_LORE)
  const [eraTitle, setEraTitle] = useState(DEFAULT_ERA)
  const [showGallery, setShowGallery] = useState(false)
  const [activeCardIndex, setActiveCardIndex] = useState(0)
  const [techBriefing, setTechBriefing] = useState(null)
  const [techBriefingLoading, setTechBriefingLoading] = useState(false)
  const [isExpanded, setIsExpanded] = useState(false)
  const [imageViewer, setImageViewer] = useState(null)
  const [overlayBootFrameVisible, setOverlayBootFrameVisible] = useState(isOverlayMode)
  const [pendingReferencePhoto, setPendingReferencePhoto] = useState(null)
  const [coachStatus, setCoachStatus] = useState(DEFAULT_DEWEY_COACH_STATUS)
  const isFetchingMore = useRef(false)


  // Refs
  const isMounted = useRef(true)
  const messagesContainerRef = useRef(null)
  const inputRef = useRef(null)
  const referencePhotoInputRef = useRef(null)
  const messagesRef = useRef(messages)
  const voiceDraftMessageIdRef = useRef(null)
  const voiceDraftCounterRef = useRef(0)
  const activeSubjectRef = useRef(null)
  const archiveSubjectRef = useRef(null)
  const pendingArchiveClarificationRef = useRef(null)
  const pendingArchiveMediaFollowUpRef = useRef(null)
  const overlayVoiceAutoArmActiveRef = useRef(false)

  // ProfileContext-driven identity (no hardcoded user map)
  const currentUser = useMemo(() => ({
    id: sharedProfile?.userId || 'guest',
    name: sharedProfile?.displayName || 'Guest',
    preferences: {
      genres: sharedProfile?.preferences?.genres || [],
      franchises: sharedProfile?.preferences?.franchises || [],
      keywords: sharedProfile?.preferences?.keywords || []
    }
  }), [sharedProfile])

  const profileOptions = useMemo(() => {
    const merged = new Map()

    for (const option of DEFAULT_PROFILE_OPTIONS) {
      merged.set(option.userId, option)
    }

    const activeUserId = (sharedProfile?.userId || '').trim().toLowerCase()
    const activeName = (sharedProfile?.displayName || '').trim()
    if (activeUserId || activeName) {
      const fallbackId = activeName.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '')
      const userId = activeUserId || fallbackId || 'guest'
      const displayName = activeName || userId || 'Guest'
      const initials = (sharedProfile?.initials || displayName.slice(0, 2)).toUpperCase()
      merged.set(userId, { userId, displayName, initials })
    }

    return Array.from(merged.values())
  }, [sharedProfile])

  const [selectedProfileId, setSelectedProfileId] = useState(currentUser.id)

  useEffect(() => {
    setSelectedProfileId(currentUser.id)
  }, [currentUser.id])

  useEffect(() => {
    let active = true
    const refreshCoachStatus = async () => {
      try {
        const nextStatus = await fetchDeweyCoachStatus()
        if (active) setCoachStatus(nextStatus)
      } catch {
        if (active) setCoachStatus(DEFAULT_DEWEY_COACH_STATUS)
      }
    }
    refreshCoachStatus()
    const intervalId = setInterval(refreshCoachStatus, 15000)
    return () => {
      active = false
      clearInterval(intervalId)
    }
  }, [])

  const coachBadgeMeta = useMemo(() => {
    if (coachStatus?.supportLevel === 'coach_ready') {
      return { label: 'Coach Ready', className: 'coach-ready' }
    }
    if (coachStatus?.supportLevel === 'general_only') {
      return { label: 'General Coach', className: 'general-only' }
    }
    return { label: 'Coach Unavailable', className: 'unavailable' }
  }, [coachStatus?.supportLevel])
  const coachBadgeLabel = coachStatus?.coachLabel || coachBadgeMeta.label

  useEffect(() => {
    if (!isOverlayMode || typeof window === 'undefined') {
      setOverlayBootFrameVisible(false)
      return undefined
    }

    let firstFrameId = 0
    let secondFrameId = 0

    const hideAfterFirstPaint = (event = {}) => {
      const revealStartedAt = Number(event?.detail?.revealStartedAt || 0)
      firstFrameId = window.requestAnimationFrame(() => {
        secondFrameId = window.requestAnimationFrame(() => {
          setOverlayBootFrameVisible(false)
          if (revealStartedAt > 0) {
            console.log(`[Dewey] Overlay first paint after ${Date.now() - revealStartedAt}ms`)
          }
        })
      })
    }

    // WHY(DEWEY-9 R1): Greg asked for an instant summon expectation frame while the overlay hydrates.
    setOverlayBootFrameVisible(true)
    hideAfterFirstPaint()

    const handleOverlayRevealed = (event) => {
      setOverlayBootFrameVisible(true)
      hideAfterFirstPaint(event)
    }
    window.addEventListener('aa:overlay-revealed', handleOverlayRevealed)

    return () => {
      window.removeEventListener('aa:overlay-revealed', handleOverlayRevealed)
      window.cancelAnimationFrame(firstFrameId)
      window.cancelAnimationFrame(secondFrameId)
    }
  }, [isOverlayMode])

  const handleProfileSelect = useCallback(async (event) => {
    const nextId = event.target.value
    setSelectedProfileId(nextId)

    const selected = profileOptions.find(option => option.userId === nextId)
    if (!selected) return

    const initials = (selected.initials || selected.displayName.slice(0, 2)).toUpperCase()

    setProfileSnapshot({
      ...(sharedProfile || {}),
      userId: selected.userId,
      displayName: selected.displayName,
      initials,
      preferences: sharedProfile?.preferences || {}
    })

    console.info('[Dewey] Identity selection is local only; Vicky owns active actor persistence.')
  }, [profileOptions, setProfileSnapshot, sharedProfile])

  const interruptSpeech = useCallback(() => {
    ensureQuietBeforeListen({ stopSpeaking }, null, 'Dewey speech interrupt')
    setIsDeweySpeaking(false)
  }, [])

  useEffect(() => {
    const syncSpeaking = () => {
      const speakingNow = isSpeaking()
      setIsDeweySpeaking(prev => (prev === speakingNow ? prev : speakingNow))
    }

    syncSpeaking()
    const speakingInterval = window.setInterval(syncSpeaking, 200)
    return () => window.clearInterval(speakingInterval)
  }, [])

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    if (messagesContainerRef.current) {
      messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight
    }
  }, [messages, showTypingIndicator])

  // Auto-focus input on load
  useEffect(() => {
    if (inputRef.current) {
      inputRef.current.focus()
    }
  }, [])

  // Stop TTS when panel unmounts (prevents audio echo after exit)
  useEffect(() => {
    return () => {
      stopSpeaking()
    }
  }, [])

  // Add System Message (for notifications)
  const pushMessage = useCallback((message) => {
    setMessages(prev => {
      const next = [...prev, message]
      messagesRef.current = next
      return next
    })
  }, [])

  useEffect(() => {
    messagesRef.current = messages
  }, [messages])

  const addSystemMessage = useCallback((text) => {
    pushMessage({
      role: 'system',
      text,
      timestamp: new Date()
    })
  }, [pushMessage])

  const speakDeweyFallback = useCallback((text = '', reason = 'fallback') => {
    if (!voiceEnabled || !isMounted.current) return
    const speechText = trimSpeechToLength(text)
    if (!speechText) {
      console.warn('[Dewey] Skipped fallback speech with empty text', { reason })
      return
    }

    // WHY(DEWEY-VOICE-FALLBACK-01): resolver/gallery replies can render without
    // SSE deltas, so the streamed TTS path never receives text to speak.
    void speak(speechText, {
      voice_profile: 'dewey',
      maxDurationMs: null,
      allowRapidRepeat: true
    }).catch(err => {
      console.warn('[Dewey] Fallback speech failed', {
        reason,
        error: err?.message || String(err)
      })
      if (isMounted.current) {
        addSystemMessage(buildDeweyVoiceFailureNotice(err))
      }
    })
  }, [addSystemMessage, voiceEnabled])

  // Add Message to Chat
  const addMessage = useCallback((text, role, extra = {}) => {
    const id = extra.id || `${role}-${Date.now()}-${Math.random().toString(36).slice(2)}`
    pushMessage({
      ...extra,
      id,
      role,
      text: role === 'user' ? formatUserMessage(text) : text,
      timestamp: new Date()
    })
    return id
  }, [pushMessage])

  const appendArchiveCardsToMessage = useCallback((messageId, archiveCards = []) => {
    if (!messageId || !archiveCards.length) return
    setMessages(prev => {
      const next = prev.map(message => {
        if (message.id !== messageId) return message
        const existingCards = Array.isArray(message.archiveCards) ? message.archiveCards.filter(Boolean) : []
        return {
          ...message,
          archiveCards: [...existingCards, ...archiveCards]
        }
      })
      messagesRef.current = next
      return next
    })
  }, [])

  const appendRelatedArcadeGalleries = useCallback(async ({
    messageId,
    narrationText,
    primaryTitle
  }) => {
    if (!messageId || !narrationText || !primaryTitle) return

    const scanResult = await scanForRelatedArcadeTitles(narrationText, primaryTitle, 2)
    if (scanResult?.status === 'unavailable') {
      console.warn('[Dewey] Related arcade title scan unavailable:', scanResult.error || scanResult.diagnostic?.reason || 'unknown')
      return
    }

    const relatedTitles = Array.isArray(scanResult?.relatedTitles)
      ? scanResult.relatedTitles.filter(Boolean).slice(0, 2)
      : []
    if (!relatedTitles.length) return

    const relatedCards = []
    for (const [index, title] of relatedTitles.entries()) {
      try {
        const result = await searchArcadeLore(title)
        if (!isVerifiedLocalArcadeGalleryResult(result)) continue

        const cards = buildArchiveCardsFromItems(result.items, 'related_arcade_gallery')
        const primary = cards[0]?.expandedItems?.[0] || result.items?.[0] || {}
        const relatedTitle = primary.title || primary.gameTitle || title
        for (const card of cards) {
          relatedCards.push({
            ...card,
            id: `${card.id || makeArchiveId('related_arcade_gallery', primary, index)}-related-${index}`,
            title: `Related: ${relatedTitle}`,
            collectionSource: 'related_arcade_gallery',
            source: 'related_arcade_gallery'
          })
        }
      } catch (error) {
        // WHY(DEWEY-RELATED-02): related galleries are optional, but failures
        // must remain debuggable without disturbing the already-rendered answer.
        console.warn('[Dewey] Related arcade gallery lookup failed:', {
          title,
          error: error?.message || String(error)
        })
      }
    }

    if (isMounted.current && relatedCards.length > 0) {
      appendArchiveCardsToMessage(messageId, relatedCards)
    }
  }, [appendArchiveCardsToMessage])

  const clearPendingReferencePhoto = useCallback(() => {
    setPendingReferencePhoto(null)
    if (referencePhotoInputRef.current) {
      referencePhotoInputRef.current.value = ''
    }
  }, [])

  const chooseReferencePhoto = useCallback(() => {
    referencePhotoInputRef.current?.click()
  }, [])

  const handleReferencePhotoChange = useCallback(async (event) => {
    const file = event.target.files?.[0]
    if (!file) return

    if (!String(file.type || '').startsWith('image/')) {
      addSystemMessage('Reference photo must be an image file.')
      event.target.value = ''
      return
    }

    if (file.size > DEWEY_REFERENCE_PHOTO_MAX_BYTES) {
      addSystemMessage('Reference photo is too large. Choose an image under 6 MB.')
      event.target.value = ''
      return
    }

    try {
      const dataUrl = await readReferencePhotoAsDataUrl(file)
      setPendingReferencePhoto({
        fileName: file.name || 'reference photo',
        imageBase64: dataUrl
      })
      addSystemMessage(`Attached ${file.name || 'reference photo'} for Dewey's next artwork lookup.`)
    } catch (error) {
      console.warn('[Dewey] Reference photo attach failed:', error)
      addSystemMessage('I could not attach that photo. Try a smaller JPEG or PNG image.')
    } finally {
      event.target.value = ''
    }
  }, [addSystemMessage])

  const rememberActiveSubject = useCallback((subject, visualIntent = '') => {
    const normalized = toActiveSubject(subject, visualIntent)
    if (!normalized) return null
    // WHY(DEWEY-10 R1): pronoun follow-ups inherit deterministic media subjects, not model inference.
    activeSubjectRef.current = normalized
    return normalized
  }, [])

  const rememberArchiveSubject = useCallback((subject, visualIntent = '') => {
    const normalized = rememberActiveSubject(subject, visualIntent)
    if (!normalized) return null
    // WHY(DEWEY-WIRE-02): inline archive cards can disappear while the next "yes/show that" still refers to them.
    archiveSubjectRef.current = normalized
    return normalized
  }, [rememberActiveSubject])

  const clearActiveSubject = useCallback(() => {
    activeSubjectRef.current = null
    // WHY(DEWEY-STICKY-SUBJECT-01): archive and active subjects must clear together or gallery cards keep the old game.
    archiveSubjectRef.current = null
    pendingArchiveClarificationRef.current = null
    pendingArchiveMediaFollowUpRef.current = null
  }, [])

  useEffect(() => () => {
    clearActiveSubject()
  }, [clearActiveSubject])

  const loadOverlayRuntimeState = useCallback(async () => {
    return fetchOverlayRuntimeState(fetch, buildStandardHeaders({
      panel: 'dewey',
      scope: 'state'
    }))
  }, [])

  const seedOverlayRuntimeSubject = useCallback(() => seedOverlaySubjectFromRuntimeState({
    loadRuntimeState: loadOverlayRuntimeState,
    rememberActiveSubject
  }), [loadOverlayRuntimeState, rememberActiveSubject])

  useEffect(() => {
    if (!isOverlayMode || typeof window === 'undefined') return undefined

    seedOverlayRuntimeSubject()
    const handleOverlayRevealed = () => {
      seedOverlayRuntimeSubject()
    }
    window.addEventListener('aa:overlay-revealed', handleOverlayRevealed)

    return () => {
      window.removeEventListener('aa:overlay-revealed', handleOverlayRevealed)
    }
  }, [isOverlayMode, seedOverlayRuntimeSubject])

  const updateMessageById = useCallback((id, patch) => {
    if (!id) return
    setMessages(prev => {
      let changed = false
      const next = prev.map(message => {
        if (message.id !== id) return message
        changed = true
        const patchValue = typeof patch === 'function' ? patch(message) : patch
        return { ...message, ...patchValue }
      })
      if (!changed) return prev
      messagesRef.current = next
      return next
    })
  }, [])

  const removeMessageById = useCallback((id) => {
    if (!id) return
    setMessages(prev => {
      const next = prev.filter(message => message.id !== id)
      if (next.length === prev.length) return prev
      messagesRef.current = next
      return next
    })
  }, [])

  // ========================================
  // useGemSpeech - Gem Architecture STT
  // ========================================
  const handleGemRecordingStart = useCallback(() => {
    if (!isMounted.current) return
    interruptSpeech()

    const existingDraftId = voiceDraftMessageIdRef.current
    if (existingDraftId) {
      updateMessageById(existingDraftId, {
        text: 'Listening...',
        isVoiceDraft: true
      })
      setVoiceInputState('listening')
      return
    }

    voiceDraftCounterRef.current += 1
    const draftId = `dewey-voice-${Date.now()}-${voiceDraftCounterRef.current}`
    voiceDraftMessageIdRef.current = draftId
    addMessage('Listening...', 'user', { id: draftId, isVoiceDraft: true })
    setInput('')
    setVoiceInputState('listening')
  }, [addMessage, interruptSpeech, updateMessageById])

  const handleGemRecordingStop = useCallback(() => {
    if (!isMounted.current) return
    overlayVoiceAutoArmActiveRef.current = false
    const draftId = voiceDraftMessageIdRef.current
    if (!draftId) return
    updateMessageById(draftId, {
      text: 'Transcribing...',
      isVoiceDraft: true
    })
    setVoiceInputState('transcribing')
  }, [updateMessageById])

  const handleGemTranscript = useCallback((text) => {
    const transcript = String(text || '').trim()
    if (!transcript) return

    const draftId = voiceDraftMessageIdRef.current
    voiceDraftMessageIdRef.current = null

    if (draftId) {
      updateMessageById(draftId, {
        text: formatUserMessage(transcript),
        isVoiceDraft: false
      })
    }

    setVoiceInputState('idle')

    if (!isDeweyResponding) {
      interruptSpeech()
      if (!draftId) addMessage(transcript, 'user')
      setInput('')
      deweyRespond(transcript)
    }
  }, [addMessage, isDeweyResponding, interruptSpeech, updateMessageById])

  const handleGemNoAudio = useCallback(() => {
    if (!isMounted.current) return
    const draftId = voiceDraftMessageIdRef.current
    voiceDraftMessageIdRef.current = null
    if (draftId) removeMessageById(draftId)
    addSystemMessage('No speech detected. Try again closer to the mic.')
    setVoiceInputState('idle')
  }, [addSystemMessage, removeMessageById])

  const handleGemError = useCallback((message) => {
    if (!isMounted.current) return
    if (overlayVoiceAutoArmActiveRef.current) {
      console.warn('[Dewey] SUMMON-2 R4 overlay voice auto-arm failed:', message)
      overlayVoiceAutoArmActiveRef.current = false
    }
    const draftId = voiceDraftMessageIdRef.current
    voiceDraftMessageIdRef.current = null
    if (draftId) removeMessageById(draftId)
    addSystemMessage(`Voice input is not ready: ${message}`)
    setVoiceInputState('idle')
  }, [addSystemMessage, removeMessageById])

  const {
    isRecording, wsConnected, warning: speechWarning,
    startRecording, stopRecording
  } = useGemSpeech({
    panelName: 'dewey',
    autoStopEnabled: true,
    silenceDurationMs: 1500,
    minSpeechMs: 500,
    chunkIntervalMs: 250,
    onRecordingStart: handleGemRecordingStart,
    onRecordingStop: handleGemRecordingStop,
    onNoAudio: handleGemNoAudio,
    onError: handleGemError,
    onTranscript: handleGemTranscript
  })

  // ========================================
  // HANDOFF LISTENERS (Inbound Events)
  // ========================================
  useEffect(() => {
    const handleTranscriptForward = (e) => {
      const { transcript, source } = e.detail || {}
      if (transcript) {
        addSystemMessage(`[${source || 'Panel'}] forwarded: "${transcript}"`)
        deweyRespond(transcript, { forwarded_by: source })
      }
    }

    const handleSessionBriefing = (e) => {
      const { summary, source } = e.detail || {}
      if (summary) {
        addSystemMessage(`Session briefing from ${source || 'system'}: ${summary}`)
      }
    }

    window.addEventListener('transcript_forward', handleTranscriptForward)
    window.addEventListener('session_briefing', handleSessionBriefing)

    return () => {
      window.removeEventListener('transcript_forward', handleTranscriptForward)
      window.removeEventListener('session_briefing', handleSessionBriefing)
    }
  }, [])

  // Speech warnings are handled by useGemSpeech onError callback
  // No legacy browser SpeechRecognition warnings needed

  // Send Message Function
  const sendMessage = () => {
    const message = input.trim()

    if (message && !isDeweyResponding) {
      interruptSpeech()
      addMessage(message, 'user')
      setInput('')

      // Dewey starts responding
      deweyRespond(message)
    }
  }

  // Dewey Response Handler
  const deweyRespond = async (userMessage, metadata = {}) => {
    const trimmed = typeof userMessage === 'string' ? userMessage.trim() : ''
    if (!trimmed) return

    const referencePhotoForTurn = pendingReferencePhoto
    const referenceImageBase64 = referencePhotoForTurn?.imageBase64 || ''
    const hasReferencePhotoForTurn = Boolean(referenceImageBase64)
    const turnStartedAt = typeof performance !== 'undefined' ? performance.now() : Date.now()
    const turnId = `dewey-media-${Date.now()}`
    const lower = trimmed.toLowerCase()
    if (!hasReferencePhotoForTurn && isDeweyGreeting(trimmed)) {
      setIsDeweyResponding(true)
      setIsLoading(true)
      setWaitingCopy('')
      setRecommendedPanels([])
      setHandoffText('')
      try {
        // WHY(DEWEY-GREETING-01): if live chat is down, a greeting must not fall through to the underspecified-archive fallback.
        speakDeweyFallback(DEWEY_GREETING_REPLY, 'greeting_fallback')
        addMessage(formatAssistantResponse(DEWEY_GREETING_REPLY), 'dewey')
        return DEWEY_GREETING_REPLY
      } finally {
        setIsLoading(false)
        setIsDeweyResponding(false)
      }
    }
    const archiveClarificationChoice = resolveArchiveClarificationChoice(trimmed, pendingArchiveClarificationRef.current)
    if (archiveClarificationChoice) {
      pendingArchiveClarificationRef.current = null
    }
    const priorSubjectForPlatformCarry = toActiveSubject(
      activeSubjectRef.current || archiveSubjectRef.current || {},
      ''
    )
    if (!archiveClarificationChoice) {
      const stickySubjectTitle = String(
        activeSubjectRef.current?.title || archiveSubjectRef.current?.title || ''
      ).trim()
      if (messageMentionsDifferentGameThan(trimmed, stickySubjectTitle)) {
        // WHY(DEWEY-STICKY-SUBJECT-01): clear stale refs before resolver seeding so Tron cannot inherit Star Wars media.
        activeSubjectRef.current = null
        archiveSubjectRef.current = null
        pendingArchiveMediaFollowUpRef.current = null
        pendingArchiveClarificationRef.current = null
      }
    }
    const pendingArchiveMediaFollowUp = pendingArchiveMediaFollowUpRef.current
    const archiveFollowUpSubject = pendingArchiveMediaFollowUp || archiveSubjectRef.current
    const archiveAffirmationFollowUp = isArchiveAffirmationFollowUp(trimmed, archiveFollowUpSubject)
    const missingArchiveCardFollowUp = isMissingArchiveCardFollowUp(trimmed, archiveFollowUpSubject)
    const archiveFollowUpNeedsResolver = archiveAffirmationFollowUp || missingArchiveCardFollowUp
    const acceptedArchiveMediaOffer = Boolean(
      archiveAffirmationFollowUp &&
      pendingArchiveMediaFollowUp?.resolveMessage
    )
    if (archiveFollowUpNeedsResolver || pendingArchiveMediaFollowUp) {
      pendingArchiveMediaFollowUpRef.current = null
    }
    const resolverMessage = archiveClarificationChoice?.resolveMessage ||
      (acceptedArchiveMediaOffer && pendingArchiveMediaFollowUp?.resolveMessage) ||
      trimmed
    const chatMessage = archiveClarificationChoice?.resolveMessage ||
      (acceptedArchiveMediaOffer && pendingArchiveMediaFollowUp?.resolveMessage) ||
      trimmed
    setIsDeweyResponding(true)
    setIsLoading(true)
    setWaitingCopy(hasReferencePhotoForTurn ? 'Checking the reference photo...' : buildWaitingCopy(trimmed))
    setRecommendedPanels([])
    setHandoffText('')
    let speechStream = null
    let speechChunker = null
    let speechStreamFinished = false
    const spokenTextParts = []

    try {
      // Detect if this is a lore/game query -> trigger parallel search
      const loreKeywords = [
        'history of', 'who made',
        'when was', 'how did', 'cabinet', 'arcade game', 'arcade machine',
        'pac-man', 'pacman', 'donkey kong', 'galaga', 'space invaders',
        'street fighter', 'mortal kombat', 'asteroids', 'centipede',
        'defender', 'robotron', 'tempest', 'joust', 'dig dug',
        'frogger', 'q*bert', 'qbert', 'missile command', 'battlezone',
        'dragon\'s lair', 'tron', 'punch-out', 'double dragon',
        'golden axe', 'out run', 'after burner', 'r-type',
        'metal slug', 'neo geo', 'cps', 'mvs', 'jamma',
        'specs', 'cpu', 'hardware', 'pcb', 'release year', 'developer',
        'cabinet art', 'cabinet artwork', 'marquee', 'flyer', 'screenshot',
        'control layout', 'control layouts', 'arcade culture', 'golden age',
        '1980s', '80s arcades', 'arcades look', 'what did arcades look'
      ]
      const isArchiveDiscussionRequest = isDeweyArchiveDiscussionRequest(trimmed)
      const isLoreQuery = isArchiveDiscussionRequest || loreKeywords.some(kw => lower.includes(kw))
      const isMediaIntent = isDeweyMediaIntent(trimmed)
      const isNewsQuery = /\b(news|headline|headlines|latest|recent)\b/.test(lower)
      const isRoutingOrHelpQuery = /\b(fix|broken|stuck|acting weird|not working|help|calibrate|calibration|launch|import|rom|lights?|led|button|buttons|joystick|controls?|controller|gamepad|gun|voice|mic|microphone|wiring|pin|mapping)\b/.test(lower)
      const isArchiveClarificationAnswer = Boolean(archiveClarificationChoice)
      const isPlatformListRequest = isPlatformGameListRequest(trimmed)
      const isArchiveMetadataRequest = isDeweyArchiveMetadataRequest(trimmed)
      const isPlatformTitleRequest = isExplicitPlatformTitleRequest(trimmed)
      const isUnsafeTextArtworkRequest = isUnsafeDeweyTextArtworkRequest(trimmed)
      const isPotentialArchiveRequest = POTENTIAL_ARCHIVE_REQUEST_RE.test(trimmed) && !isRoutingOrHelpQuery && !isPlatformListRequest && !isUnsafeTextArtworkRequest
      const stickyGalleryItem = showGallery && galleryItems[0]?.title ? galleryItems[0] : null
      const activeGalleryItem = stickyGalleryItem && messageMentionsDifferentGameThan(trimmed, stickyGalleryItem.title)
        ? null
        : stickyGalleryItem
      const requestedVisualIntent = archiveClarificationChoice?.visualIntent || archiveFollowUpSubject?.visual_intent || inferDeweyVisualIntent(trimmed)
      // WHY(DEWEY-STICKY-SUBJECT-01): never seed resolver/chat context from a prior turn once the user names a new title.
      const activeSubject = toActiveSubject(activeGalleryItem || archiveFollowUpSubject || archiveSubjectRef.current || activeSubjectRef.current || {}, requestedVisualIntent)
      const activePlatformSubject = activeSubject || priorSubjectForPlatformCarry
      const platformSwitchFollowUp = detectPlatformSwitchFollowUp(trimmed, activeSubject)
      const wrightSearchQuery = platformSwitchFollowUp ? buildPlatformSwitchWrightQuery(trimmed, activeSubject) : ''
      // WHY(REFERENCE-PHOTO-UI-01): reference-photo turns must use backend visual verification, not the text-only resolver.
      // WHY(DEWEY-LIST-INTENT-01): platform browse/list wording is answered by
      // Dewey chat, not the pre-chat artwork resolver.
      // WHY(DEWEY-ARTWORK-HARD-GATE-01): fuzzy/noisy artwork turns must wait for
      // backend verification or quarantine before the UI renders any archive card.
      // WHY(DEWEY-PLATFORM-TITLE-01): platform+title turns like "Sega Genesis
      // Sonic the Hedgehog" are concrete library requests even without a show verb.
      // WHY(DEWEY-WRIGHT-ROUTE-01): platform-version follow-ups use grounded Wright search and must not reuse the active arcade carousel.
      const shouldUseGallery = !hasReferencePhotoForTurn && !isPlatformListRequest && !isUnsafeTextArtworkRequest && !platformSwitchFollowUp && (isArchiveClarificationAnswer || isLoreQuery || isMediaIntent || archiveFollowUpNeedsResolver || isPotentialArchiveRequest || isPlatformTitleRequest || isArchiveDiscussionRequest || isArchiveMetadataRequest) && !isNewsQuery && (!isRoutingOrHelpQuery || isMediaIntent || archiveFollowUpNeedsResolver || isPlatformTitleRequest || isArchiveDiscussionRequest || isArchiveMetadataRequest)
      const shouldSearchLore = !hasReferencePhotoForTurn && !isPlatformListRequest && !isUnsafeTextArtworkRequest && shouldUseGallery && isLoreQuery && !isMediaIntent && !archiveFollowUpNeedsResolver && !isArchiveClarificationAnswer
      // WHY(DEWEY-CONSOLE-GALLERY-01): explicit console platform-title visual
      // turns are already covered by /api/dewey/resolve; sending them through
      // arcade-gallery verification can hang the UI on non-arcade shelves.
      const shouldBypassArcadeGalleryForConsolePlatformTitle = isPlatformTitleRequest && !ARCADE_GALLERY_PLATFORM_TITLE_RE.test(trimmed)
      const shouldSearchVerifiedArcadeGallery = shouldUseGallery && !archiveFollowUpNeedsResolver && !isArchiveClarificationAnswer && !shouldBypassArcadeGalleryForConsolePlatformTitle && (isMediaIntent || shouldSearchLore)
      const shouldReuseActiveSubject = shouldReuseActiveSubjectForResolver({
        activeSubject,
        archiveAffirmationFollowUp: archiveFollowUpNeedsResolver,
        isMediaIntent,
        message: trimmed,
        requestedVisualIntent
      })
      const resolverActiveSubject = shouldReuseActiveSubject ? activeSubject : null
      const shouldCarryActiveConsolePlatform = shouldCarryActiveConsolePlatformForResolver({
        activeSubject: activePlatformSubject,
        message: trimmed
      })
      const resolverActivePlatform = resolverActiveSubject?.platform || (shouldCarryActiveConsolePlatform ? activePlatformSubject?.platform || '' : '')

      logDeweyMediaTiming(turnId, 'user_message_received', turnStartedAt, {
        mediaIntent: isMediaIntent,
        referencePhoto: hasReferencePhotoForTurn,
        shouldUseGallery,
        platformSwitchFollowUp,
        activeTitle: activeSubject?.title || '',
        resolverActiveTitle: resolverActiveSubject?.title || '',
        resolverActivePlatform
      })
      if (isMediaIntent) {
        logDeweyMediaTiming(turnId, 'intent_detected', turnStartedAt, {
          visualIntent: requestedVisualIntent,
          activeTitle: activeSubject?.title || '',
          resolverActiveTitle: resolverActiveSubject?.title || ''
        })
      }

      if (!shouldUseGallery) {
        setShowGallery(false)
        setIsExpanded(false)
        setTechBriefing(null)
        setActiveCardIndex(0)
      }
      if (platformSwitchFollowUp) {
        // WHY(DEWEY-WRIGHT-ROUTE-01): the active arcade card is context for
        // the query only; it must not remain as visual evidence for a console/home-version answer.
        clearActiveSubject()
      }

      setShowGallery(false)
      setIsExpanded(false)
      setTechBriefing(null)

      // Start local game resolution before chat so resolver-confirmed ambiguity can ask before a card renders.
      let mediaResolvePromise = null
      if (shouldUseGallery) {
        const resolverStartedAt = typeof performance !== 'undefined' ? performance.now() : Date.now()
        logDeweyMediaTiming(turnId, 'local_resolver_start', resolverStartedAt, {
          activeTitle: resolverActiveSubject?.title || '',
          activePlatform: resolverActivePlatform,
          visualIntent: requestedVisualIntent
        })
        mediaResolvePromise = resolveGameMedia({
          message: resolverMessage,
          active_title: resolverActiveSubject?.title || '',
          active_platform: resolverActivePlatform,
          // WHY(DEWEY-WIRE-02): "show the control panel" must override the previous "cabinet" visual intent.
          active_visual_intent: requestedVisualIntent || resolverActiveSubject?.visual_intent || ''
        }).then(result => {
          logDeweyMediaTiming(turnId, 'local_resolver_end', resolverStartedAt, {
            found: Boolean(result?.found),
            imageCount: Array.isArray(result?.images) ? result.images.length : 0,
            videoCount: Array.isArray(result?.videos) ? result.videos.length : 0,
            source: result?.source || '',
            webFallbackAttempted: Boolean(result?.webFallbackAttempted)
          })
          return result
        }).catch(err => {
          console.warn('[Dewey] Local resolver failed:', err)
          logDeweyMediaTiming(turnId, 'local_resolver_end', resolverStartedAt, {
            error: err?.message || String(err)
          })
          // WHY: outage must not masquerade as a miss - CODE_STANDARD Rule 1.
          return { status: 'unavailable', found: false, game: null, images: [], source: 'unavailable' }
        })
      }

      let searchPromise = null
      if (platformSwitchFollowUp && wrightSearchQuery) {
        console.log('[Dewey] Platform-version follow-up detected, routing Wright grounded search:', wrightSearchQuery)
        searchPromise = searchWrightGrounded(wrightSearchQuery).catch(err => {
          console.warn('[Dewey] Wright search failed:', err)
          // WHY: outage must not masquerade as a miss - CODE_STANDARD Rule 1.
          return { status: 'unavailable', items: [], error: { type: 'network', message: err?.message || String(err) } }
        })
      } else if (shouldSearchVerifiedArcadeGallery) {
        console.log('[Dewey] Arcade gallery candidate detected, verifying local gallery:', trimmed)
        searchPromise = searchArcadeLore(trimmed).catch(err => {
          console.warn('[Dewey] Search failed:', err)
          // WHY: outage must not masquerade as a miss - CODE_STANDARD Rule 1.
          return { status: 'unavailable', items: [], error: { type: 'network', message: err?.message || String(err) } }
        })
      }

      let earlyMediaResolveResult = null
      if (mediaResolvePromise) {
        earlyMediaResolveResult = await mediaResolvePromise
        if (earlyMediaResolveResult?.needsClarification) {
          const clarificationReply = buildArchiveClarificationReply(earlyMediaResolveResult)
          if (clarificationReply) {
            // WHY(DEWEY-ARTWORK-VERIFY-01): only resolver-confirmed ambiguity
            // should stop a card before backend visual verification runs.
            pendingArchiveClarificationRef.current = {
              ...earlyMediaResolveResult,
              visualIntent: requestedVisualIntent,
              originalMessage: trimmed
            }
            speakDeweyFallback(clarificationReply, 'resolver_clarification')
            addMessage(formatAssistantResponse(clarificationReply), 'dewey')
            logDeweyMediaTiming(turnId, 'clarification_requested', turnStartedAt, {
              requestedTitle: earlyMediaResolveResult.requestedTitle || '',
              candidates: earlyMediaResolveResult.ambiguityCandidates?.length || 0
            })
            return ''
          }
        }
      }

      let searchResult = null
      let searchItems = []
      if (searchPromise) {
        searchResult = await searchPromise
        // WHY(DEWEY-VERIFIED-GALLERY-01): only the explicit local gallery diagnostic is authoritative; every miss/Wright/unavailable result falls back to resolver/chat.
        searchItems = isVerifiedLocalArcadeGalleryResult(searchResult) && Array.isArray(searchResult.items)
          ? searchResult.items
          : []
      }
      const verifiedArcadeGalleryAvailable = isVerifiedLocalArcadeGalleryResult(searchResult)
      const verifiedGalleryMediaEvidence = verifiedArcadeGalleryAvailable
        ? buildVerifiedGalleryMediaEvidence(searchResult)
        : null
      const wrightGroundedReply = buildWrightGroundedReply(searchResult)
      const noMediaFallbackEvidence = platformSwitchFollowUp
        ? buildNoMediaFallbackEvidence({
            attemptedTitle: activeSubject?.title || '',
            activeSubject,
            fallbackAction: 'wright_search'
          })
        : (!verifiedGalleryMediaEvidence && shouldSearchVerifiedArcadeGallery && !earlyMediaResolveResult?.found)
            ? buildNoMediaFallbackEvidence({
                attemptedTitle: earlyMediaResolveResult?.requestedTitle || activeSubject?.title || trimmed,
                activeSubject,
                fallbackAction: 'chat_media_fallback'
              })
            : null
      if (verifiedArcadeGalleryAvailable && searchItems.length > 0) {
        const verifiedArchiveCards = buildArchiveCardsFromItems(searchItems, 'arcade_media_gallery')
        const verifiedCarouselItems = Array.isArray(verifiedArchiveCards[0]?.expandedItems)
          ? verifiedArchiveCards[0].expandedItems
          : []
        if (verifiedCarouselItems.length > 0) {
          const primary = verifiedCarouselItems[0]
          rememberArchiveSubject(primary, requestedVisualIntent)
          setGalleryItems(verifiedCarouselItems.map(normalizeGalleryItem))
          setLoreText(primary.eraDescription || primary.description || DEFAULT_LORE)
          setEraTitle(primary.era || (primary.year ? `${primary.title} - ${primary.year}` : primary.title || DEFAULT_ERA))
          setActiveCardIndex(0)
          setTechBriefing(null)
          setIsExpanded(false)
          setShowGallery(true)
          logDeweyMediaTiming(turnId, 'verified_arcade_gallery_rendered', turnStartedAt, {
            items: verifiedCarouselItems.length,
            title: primary.gameTitle || primary.title || ''
          })
        }
      }

      // WHY(DEWEY-GALLERY-EVIDENCE-01): verified gallery inventory must guide narration; chat is not the media discovery authority for this turn.
      const displayedMediaEvidence = hasReferencePhotoForTurn
        ? null
        : (verifiedGalleryMediaEvidence || buildDisplayedMediaEvidence(earlyMediaResolveResult) || noMediaFallbackEvidence)
      const shouldDeferSpeechForResolverGallery = Boolean(
        (verifiedArcadeGalleryAvailable && searchItems.length > 0) ||
        (platformSwitchFollowUp && wrightSearchQuery) ||
        (
          shouldUseGallery &&
          earlyMediaResolveResult?.found &&
          !isResolverClosestMatch(earlyMediaResolveResult) &&
          !earlyMediaResolveResult?.needsClarification &&
          (isMediaIntent || archiveFollowUpNeedsResolver || isPotentialArchiveRequest || isPlatformTitleRequest || isArchiveMetadataRequest)
        )
      )

      const conversationHistory = buildConversationHistory(messagesRef.current)

      const chatStartedAt = typeof performance !== 'undefined' ? performance.now() : Date.now()
      const enqueueDeweySpeechDelta = (delta) => {
        if (!voiceEnabled || !isMounted.current) return
        if (shouldDeferSpeechForResolverGallery) return
        if (!speechStream) {
          // WHY(DEWEY-11 R2): Dewey owns the first rollout of pipelined TTS so
          // other panels keep their one-shot speech contracts unchanged.
          speechStream = createSpeechStream({ voice_profile: 'dewey', turnId })
          speechChunker = createDeweySpeechChunker({
            maxSentences: DEWEY_TTS_MAX_SENTENCES,
            maxChars: DEWEY_TTS_MAX_CHARS
          })
        }

        const chunks = speechChunker.push(delta)
        chunks.forEach(chunk => {
          speechStream.enqueue(chunk)
          // WHY(DEWEY-VOICE-TEXT-01): keep the exact TTS chunks so chat can mirror what Dewey already spoke.
          spokenTextParts.push(chunk)
        })
      }
      logDeweyMediaTiming(turnId, 'llm_request_start', chatStartedAt, {
        historyCount: conversationHistory.length
      })
      let rawReply = ''
      let targetGem = null
      let galleryImages = []
      let galleryMedia = []
      let llmMediaRequest = null
      let chatError = null
      try {
        const chatResult = await streamDeweyChat({
          message: chatMessage,
          userName: currentUser.name,
          preferenceSummary: buildPreferenceSummary(currentUser.preferences),
          conversationHistory,
          activeSubject,
          mediaEvidence: displayedMediaEvidence,
          referenceImageBase64,
          onTimingEvent: (phase, details = {}) => {
            logDeweyMediaTiming(turnId, phase, chatStartedAt, details)
          },
          onReplyDelta: enqueueDeweySpeechDelta
        })
        rawReply = chatResult?.reply || ''
        targetGem = chatResult?.targetGem || null
        galleryImages = Array.isArray(chatResult?.galleryImages) ? chatResult.galleryImages : []
        galleryMedia = Array.isArray(chatResult?.galleryMedia) ? chatResult.galleryMedia : []
        llmMediaRequest = chatResult?.llmMediaRequest || null
        if (hasReferencePhotoForTurn) {
          clearPendingReferencePhoto()
        }
        if (speechStream && speechChunker) {
          speechChunker.finish().forEach(chunk => {
            speechStream.enqueue(chunk)
            spokenTextParts.push(chunk)
          })
          void speechStream.finish().then(() => {
            if (!isMounted.current) return
            const diagnostics = getTtsDiagnostics()?.speechStream
            if (
              diagnostics?.turnId === turnId &&
              diagnostics.chunksEnqueued >= 1 &&
              diagnostics.firstPlaybackAtMs === null
            ) {
              addSystemMessage(buildDeweyVoiceFailureNotice({ code: 'TTS_STREAM_NO_PLAYBACK' }))
            }
          })
          speechStreamFinished = true
        }
        logDeweyMediaTiming(turnId, 'llm_request_end', chatStartedAt, {
          replyChars: rawReply.length,
          galleryImages: galleryImages.length,
          galleryMedia: galleryMedia.length,
          llmMediaStatus: llmMediaRequest?.status || ''
        })
      } catch (error) {
        chatError = error
        if (speechStream && !speechStreamFinished) {
          try {
            speechStream.cancel()
            speechStreamFinished = true
          } catch (cancelError) {
            console.warn('[Dewey] TTS stream cancel failed after chat error:', cancelError)
          }
        }
        console.error('[Dewey] Chat stream failed:', {
          endpoint: `${getGatewayUrl()}/api/local/dewey/chat`,
          activeTitle: activeSubject?.title || '',
          messageLength: trimmed.length,
          error: error?.message || String(error)
        })
        logDeweyMediaTiming(turnId, 'llm_request_end', chatStartedAt, {
          error: error?.message || String(error)
        })
      }

      // Parse media payload: strip ```json blocks and populate gallery
      const { text: cleanReply, media } = parseMediaPayload(rawReply)
      const suggestedFollowUpVisualIntent = inferDeweyVisualIntent(cleanReply)

      let mediaResolveResult = null
      if (earlyMediaResolveResult) {
        mediaResolveResult = earlyMediaResolveResult
      } else if (mediaResolvePromise) {
        mediaResolveResult = await mediaResolvePromise
      }
      let answerSubjectReconciled = false
      let suppressArchiveCardsForTurn = false
      let resolverGalleryRequest = trimmed
      const shouldReconcileAnswerSubject = shouldReconcileAnswerSubjectFromReply({
        cleanReply,
        archiveAffirmationFollowUp: archiveFollowUpNeedsResolver,
        isMediaIntent,
        mediaResolveResult,
        shouldUseGallery
      })
      if (shouldReconcileAnswerSubject) {
        const answerResolverStartedAt = typeof performance !== 'undefined' ? performance.now() : Date.now()
        logDeweyMediaTiming(turnId, 'answer_subject_resolver_start', answerResolverStartedAt, {
          replyChars: cleanReply.length
        })
        // WHY(DEWEY-WIRE-03c): a corrected reply may only name "Dragon's Lair"; keep the user's cabinet/video intent.
        const answerResolverMessage = isMediaIntent && requestedVisualIntent
          ? `${cleanReply} ${requestedVisualIntent}`
          : cleanReply
        const answerResolveResult = await resolveGameMedia({ message: answerResolverMessage }).then(result => {
          logDeweyMediaTiming(turnId, 'answer_subject_resolver_end', answerResolverStartedAt, {
            found: Boolean(result?.found),
            titleMatchStatus: result?.titleMatchStatus || '',
            resolvedTitle: result?.resolvedTitle || result?.game?.title || ''
          })
          return result
        }).catch(err => {
          console.warn('[Dewey] Answer-subject resolver failed:', err)
          logDeweyMediaTiming(turnId, 'answer_subject_resolver_end', answerResolverStartedAt, {
            error: err?.message || String(err)
          })
          // WHY(DEWEY-WIRE-03): a resolver outage must not silently attach the previous turn's card.
          return { status: 'unavailable', found: false, game: null, images: [], source: 'unavailable' }
        })

        if (answerResolveResult?.found && !isResolverClosestMatch(answerResolveResult)) {
          mediaResolveResult = answerResolveResult
          answerSubjectReconciled = true
          resolverGalleryRequest = cleanReply
        } else {
          mediaResolveResult = null
          suppressArchiveCardsForTurn = true
          clearActiveSubject()
        }
      }
      let offeredFollowUpSubject = isUsableAssistantOfferResolveResult(mediaResolveResult)
        ? mediaResolveResult.game
        : null
      const offerResolverMessage = buildAssistantOfferResolverMessage(cleanReply, suggestedFollowUpVisualIntent)
      if (!hasReferencePhotoForTurn && !offeredFollowUpSubject && !suppressArchiveCardsForTurn && offerResolverMessage) {
        const offerResolverStartedAt = typeof performance !== 'undefined' ? performance.now() : Date.now()
        logDeweyMediaTiming(turnId, 'assistant_offer_resolver_start', offerResolverStartedAt, {
          visualIntent: suggestedFollowUpVisualIntent
        })
        const offeredResolveResult = await resolveGameMedia({ message: offerResolverMessage }).then(result => {
          logDeweyMediaTiming(turnId, 'assistant_offer_resolver_end', offerResolverStartedAt, {
            found: Boolean(result?.found),
            titleMatchStatus: result?.titleMatchStatus || '',
            resolvedTitle: result?.resolvedTitle || result?.game?.title || '',
            source: result?.source || ''
          })
          return result
        }).catch(err => {
          console.warn('[Dewey] Assistant-offer resolver failed:', err)
          logDeweyMediaTiming(turnId, 'assistant_offer_resolver_end', offerResolverStartedAt, {
            error: err?.message || String(err)
          })
          // WHY(DEWEY-OFFER-01): unresolved offers must not fall back to stale archive cards.
          return null
        })
        if (isUsableAssistantOfferResolveResult(offeredResolveResult)) {
          offeredFollowUpSubject = offeredResolveResult.game
        }
      }
      if (mediaResolveResult?.found && mediaResolveResult?.game?.title) {
        rememberArchiveSubject(mediaResolveResult.game, suggestedFollowUpVisualIntent || requestedVisualIntent)
      } else if (!suppressArchiveCardsForTurn && verifiedArcadeGalleryAvailable && searchItems[0]?.title) {
        rememberArchiveSubject(searchItems[0], suggestedFollowUpVisualIntent || requestedVisualIntent)
      } else if (!suppressArchiveCardsForTurn && searchItems[0]?.title) {
        rememberActiveSubject(searchItems[0], requestedVisualIntent)
      }
      const pendingArchivePromptSubject = buildPendingArchiveFollowUpSubject({
        cleanReply,
        resolvedSubject: offeredFollowUpSubject,
        suggestedVisualIntent: suggestedFollowUpVisualIntent
      })
      if (!suppressArchiveCardsForTurn && pendingArchivePromptSubject?.title) {
        pendingArchiveMediaFollowUpRef.current = pendingArchivePromptSubject
      }

      const resolverClosestMatch = isResolverClosestMatch(mediaResolveResult)
      const resolverBackedConsoleContractBundle = Boolean(
        mediaResolveResult?.found &&
        !resolverClosestMatch &&
        !suppressArchiveCardsForTurn &&
        consoleContractForPlatform(mediaResolveResult?.game?.platform || '')
      )
      const llmMediaStatus = String(llmMediaRequest?.status || '').toLowerCase()
      const llmMediaHasGallery = galleryMedia.length > 0 || galleryImages.length > 0
      // WHY(DEWEY-LLM-MEDIA-01): a backend exact-media hit should outrank the
      // pre-chat resolver, but an LLM media miss must not hide a deterministic
      // local cabinet/card that the resolver already found.
      const llmFirstMediaAuthoritative = Boolean(llmMediaRequest && llmMediaHasGallery)
      const llmMediaMissed = Boolean(llmMediaRequest && !llmMediaHasGallery)
      const llmFirstGalleryAvailable = Boolean(llmFirstMediaAuthoritative && !resolverBackedConsoleContractBundle)
      const resolvedGalleryItems = (!resolverBackedConsoleContractBundle && (llmFirstMediaAuthoritative || resolverClosestMatch || suppressArchiveCardsForTurn)) ? [] : buildGalleryItemsFromResolveResult(mediaResolveResult, resolverGalleryRequest)
      const sseGallerySubject = galleryMedia.find(item => item?.title || item?.gameTitle) || null
      const sseGalleryItems = buildGalleryItemsFromImageUrls(
        [...galleryMedia, ...galleryImages],
        sseGallerySubject?.gameTitle ||
        sseGallerySubject?.title ||
        resolvedGalleryItems[0]?.gameTitle ||
        resolvedGalleryItems[0]?.title ||
        mediaResolveResult?.game?.title ||
        'Dewey archive image'
      )
      if (!mediaResolveResult?.found && !suppressArchiveCardsForTurn && sseGallerySubject) {
        rememberActiveSubject(sseGallerySubject, requestedVisualIntent)
      }

      // Populate gallery: prefer verified local arcade galleries, then deterministic local media, then SSE media payload.
      const gallerySource = searchItems.length > 0 ? searchItems : (media ? (Array.isArray(media) ? media : [media]) : [])
      let archiveCards = []
      if (!resolverBackedConsoleContractBundle && verifiedArcadeGalleryAvailable && gallerySource.length > 0) {
        archiveCards = buildArchiveCardsFromItems(gallerySource, 'arcade_media_gallery')
      } else if (llmFirstGalleryAvailable && sseGalleryItems.length > 0) {
        archiveCards = buildArchiveCardsFromItems(sseGalleryItems, 'dewey_chat_llm_media')
      } else if (resolvedGalleryItems.length > 0) {
        archiveCards = buildArchiveCardsFromItems(resolvedGalleryItems, 'dewey_media_resolver')
      } else if (!suppressArchiveCardsForTurn && shouldUseGallery && gallerySource.length > 0 && gallerySource[0].title) {
        console.log('[Dewey] Inline archive card populated:', gallerySource.map(g => g.title))
        archiveCards = buildArchiveCardsFromItems(gallerySource, searchItems.length > 0 ? 'lore_search' : 'inline_media_payload')
      } else if (!suppressArchiveCardsForTurn && shouldUseGallery && sseGalleryItems.length > 0) {
        archiveCards = buildArchiveCardsFromItems(sseGalleryItems, 'dewey_chat_gallery_images')
      }

      const mediaUnavailable = isMediaIntent && (
        llmMediaStatus === 'miss' ||
        mediaResolveResult?.status === 'unavailable' ||
        mediaResolveResult?.webFallbackStatus === 'unavailable'
      )
      const searchUnavailable = (shouldSearchLore || platformSwitchFollowUp) && searchResult?.status === 'unavailable'
      const resolverMismatchReply = buildResolverMismatchReply(mediaResolveResult)
      const localArchiveReply = llmFirstMediaAuthoritative || resolverClosestMatch ? '' : buildLocalArchiveReply(mediaResolveResult, {
        chatFailed: Boolean(chatError),
        searchFailed: Boolean(searchUnavailable),
        mediaFailed: Boolean(mediaUnavailable)
      }, { message: trimmed })
      const useLocalArchiveReply = Boolean(localArchiveReply) && (Boolean(chatError) || (!cleanReply && archiveCards.length === 0))
      const galleryUnavailable = !suppressArchiveCardsForTurn && archiveCards.length === 0 && !localArchiveReply && !resolverMismatchReply && (mediaUnavailable || searchUnavailable)
      const localResolverCatalogMiss = Boolean(
        mediaResolveResult?.catalogStatus === 'platform_mismatch' ||
        mediaResolveResult?.catalogStatus === 'miss'
      )

      const archiveCardCarouselItems = Array.isArray(archiveCards[0]?.expandedItems)
        ? archiveCards[0].expandedItems
        : []
      const carouselItems = suppressArchiveCardsForTurn ? [] : (
        verifiedArcadeGalleryAvailable && archiveCardCarouselItems.length > 0
          ? archiveCardCarouselItems
          : (llmFirstGalleryAvailable && sseGalleryItems.length > 0 ? sseGalleryItems : (resolvedGalleryItems.length > 0 ? resolvedGalleryItems : sseGalleryItems))
      )
      if (carouselItems.length > 0) {
        const primary = carouselItems[0]
        rememberArchiveSubject(primary, suggestedFollowUpVisualIntent || requestedVisualIntent)
        setGalleryItems(carouselItems.map(normalizeGalleryItem))
        setLoreText(primary.eraDescription || primary.description || DEFAULT_LORE)
        setEraTitle(primary.era || (primary.year ? `${primary.title} - ${primary.year}` : primary.title || DEFAULT_ERA))
        setActiveCardIndex(0)
        setTechBriefing(null)
        setIsExpanded(false)
        setShowGallery(true)
      }

      // Semantic routing: build chips from backend target_gem
      const semanticChips = buildSemanticChips(targetGem)
      if (semanticChips.length > 0) {
        setRecommendedPanels(semanticChips)
        const summary = buildHandoffSummary(trimmed, { maxChars: 200, maxSentences: 2 })
        if (summary) setHandoffText(summary)
      } else {
        setRecommendedPanels([])
        setHandoffText('')
      }

      const fallbackReply = useLocalArchiveReply
        ? localArchiveReply
        : resolverMismatchReply
          ? resolverMismatchReply
          : archiveCards.length > 0
            ? "I found this piece in the archive."
            : galleryUnavailable
              ? buildDeweyUnavailableReply(searchUnavailable ? 'search' : 'media')
              : chatError && localResolverCatalogMiss
                ? buildLiveChatUnavailableReply(mediaResolveResult)
                : acceptedArchiveMediaOffer
                  ? buildMediaFallbackReply(resolverMessage, mediaResolveResult)
                  : isMediaIntent && !isArchiveMetadataRequest
                    ? buildMediaFallbackReply(trimmed, mediaResolveResult)
                    : chatError
                      ? buildLiveChatUnavailableReply(mediaResolveResult)
                      : "I need a little more arcade context to answer that cleanly. Give me the cabinet, game, platform, or era you want to focus on."
      const spokenDisplayText = spokenTextParts.join(' ').trim()
      const displayFromChat = spokenDisplayText || buildDeweyDisplayText(
        (platformSwitchFollowUp && wrightGroundedReply) || cleanReply || rawReply
      )
      const preferResolverGalleryReply = Boolean(
        llmMediaMissed &&
        resolvedGalleryItems.length > 0 &&
        archiveCards.length > 0 &&
        mediaResolveResult?.requestedMediaFound !== false
      )
      // WHY(DEWEY-VOICE-TEXT-01): when streamed TTS is allowed, chat text must
      // mirror what Dewey already spoke. Resolver-confirmed gallery turns defer
      // streaming so a later LLM miss cannot say artwork is unavailable while a
      // local card is on screen.
      const responseText = useLocalArchiveReply
        ? localArchiveReply
        : platformSwitchFollowUp && wrightGroundedReply
        ? wrightGroundedReply
        : preferResolverGalleryReply
        ? fallbackReply
        : acceptedArchiveMediaOffer
        ? fallbackReply
        : (displayFromChat || fallbackReply)
      if (!spokenDisplayText) {
        speakDeweyFallback(
          responseText,
          useLocalArchiveReply
            ? 'local_archive_reply'
            : archiveCards.length > 0
              ? 'resolver_gallery_reply'
              : 'final_response_without_streamed_tts'
        )
      }
      const formatted = formatAssistantResponse(responseText)
      const messageOptions = archiveCards.length > 0
        ? { archiveCards }
        : galleryUnavailable || resolverMismatchReply
          ? { isError: true }
          : {}
      const assistantMessageId = addMessage(formatted, 'dewey', messageOptions)
      const relatedPrimaryTitle = verifiedGalleryMediaEvidence?.game?.title ||
        carouselItems[0]?.title ||
        archiveCards[0]?.title ||
        ''
      if (verifiedArcadeGalleryAvailable && archiveCards.length > 0 && relatedPrimaryTitle) {
        // WHY(DEWEY-RELATED-02): related galleries are a post-narration delight
        // layer; primary media, final text, and TTS must already be on screen.
        void appendRelatedArcadeGalleries({
          messageId: assistantMessageId,
          narrationText: responseText,
          primaryTitle: relatedPrimaryTitle
        })
      }
      logDeweyMediaTiming(turnId, 'response_render_update', turnStartedAt, {
        archiveCards: archiveCards.length,
        galleryItems: carouselItems.length,
        answerSubjectReconciled,
        suppressArchiveCardsForTurn
      })

      return rawReply
    } catch (error) {
      if (speechStream && !speechStreamFinished) {
        speechStream.cancel()
      }
      console.error('Dewey chat error', error)
      setRecommendedPanels([])
      setHandoffText('')
      const fallback = (() => {
        const messageText = typeof error?.message === 'string' ? error.message : ''
        if (error?.code === 'NOT_CONFIGURED' || /not configured/i.test(messageText)) {
          return 'AI service not configured. Please add API keys in settings.'
        }
        if (messageText) return messageText
        return 'I ran into a glitch while phoning the other agents.'
      })()
      addMessage(`I'm having trouble connecting right now. ${fallback}`, 'dewey', { isError: true })
      return null
    } finally {
      setIsLoading(false)
      setIsDeweyResponding(false)
      setWaitingCopy('')
    }
  }


  // Cleanup speech and recording on unmount
  useEffect(() => {
    isMounted.current = true
    return () => {
      isMounted.current = false
      try { stopRecording() } catch (err) { console.warn('[Dewey] Failed to stop voice recording during cleanup', err) }
      interruptSpeech()
    }
  }, [stopRecording, interruptSpeech])

  // Handle Enter Key
  const handleKeyPress = (event) => {
    if (event.key === 'Enter' && !isDeweyResponding) {
      sendMessage()
    }
  }

  const handleInputChange = (event) => {
    if (isDeweySpeaking) interruptSpeech()
    setInput(event.target.value)
  }

  const handleInputFocus = () => {
    if (isDeweySpeaking) interruptSpeech()
  }

  const speechSupported = typeof navigator !== 'undefined' && !!navigator.mediaDevices

  // Voice Input with Recording State
  const startVoice = useCallback(() => {
    if (voiceInputState === 'transcribing' || (isDeweyResponding && !isRecording)) return
    if (!isRecording) {
      interruptSpeech()
      startRecording()
    } else {
      stopRecording()
    }
  }, [interruptSpeech, isDeweyResponding, isRecording, startRecording, stopRecording, voiceInputState])

  useEffect(() => {
    if (!isOverlayMode || typeof window === 'undefined') return undefined

    const handleOverlayRevealed = () => {
      const shouldArm = shouldArmOverlayVoiceOnReveal({
        isOverlayMode,
        voiceEnabled,
        speechSupported,
        wsConnected,
        isRecording,
        voiceInputState,
        isDeweyResponding,
      })
      if (!shouldArm) return

      // WHY(SUMMON-2 R4): the ratified cabinet summon UX is press-and-speak; PAUSE wave supplies clean game audio later.
      overlayVoiceAutoArmActiveRef.current = true
      interruptSpeech()
      try {
        Promise.resolve(startRecording()).catch((error) => {
          overlayVoiceAutoArmActiveRef.current = false
          console.warn('[Dewey] SUMMON-2 R4 overlay voice auto-arm failed:', error)
        })
      } catch (error) {
        overlayVoiceAutoArmActiveRef.current = false
        console.warn('[Dewey] SUMMON-2 R4 overlay voice auto-arm failed:', error)
      }
    }

    const handleOverlayHidden = () => {
      const shouldDisarm = shouldDisarmOverlayVoiceOnHide({
        isOverlayMode,
        isRecording,
        voiceInputState,
        autoArmActive: overlayVoiceAutoArmActiveRef.current,
      })
      if (!shouldDisarm) return

      overlayVoiceAutoArmActiveRef.current = false
      try {
        stopRecording()
      } catch (error) {
        console.warn('[Dewey] SUMMON-2 R4 overlay voice disarm failed:', error)
      }
    }

    window.addEventListener('aa:overlay-revealed', handleOverlayRevealed)
    window.addEventListener('aa:overlay-hidden', handleOverlayHidden)

    return () => {
      window.removeEventListener('aa:overlay-revealed', handleOverlayRevealed)
      window.removeEventListener('aa:overlay-hidden', handleOverlayHidden)
    }
  }, [
    interruptSpeech,
    isDeweyResponding,
    isOverlayMode,
    isRecording,
    speechSupported,
    startRecording,
    stopRecording,
    voiceEnabled,
    voiceInputState,
    wsConnected,
  ])

  // Vicky Handoff Listener: listen for transcript_forward and session_briefing on /ws/session
  useEffect(() => {
    if (typeof window === 'undefined') return

    let alive = true
    let ws = null
    let backoff = 2000

    const connectVicky = () => {
      if (!alive) return
      try {
        const wsUrl = buildGatewayWsIdentityUrl('/ws/session', {
          panel: 'dewey',
          corrId: generateCorrelationId('dewey-session')
        })
        ws = new WebSocket(wsUrl)
        ws.onopen = () => {
          console.log('[Dewey] Vicky handoff listener connected')
          backoff = 2000
        }
        ws.onmessage = (event) => {
          try {
            const msg = JSON.parse(event.data || '{}')
            if (msg.type === 'transcript_forward' && msg.text) {
              console.log('[Dewey] Vicky transcript forwarded:', msg.text)
              addMessage(msg.text, 'user', { source: 'vicky' })
              deweyRespond(msg.text, { source: 'vicky_handoff' })
            } else if (msg.type === 'session_briefing' && msg.summary) {
              console.log('[Dewey] Vicky session briefing:', msg.summary)
              addSystemMessage(`Vicky briefing: ${msg.summary}`)
            }
          } catch (err) {
            console.warn('[Dewey] Ignored malformed Vicky session message', {
              reason: err?.message || String(err)
            })
          }
        }
        ws.onclose = () => {
          if (!alive) return
          setTimeout(connectVicky, backoff)
          backoff = Math.min(backoff * 2, 30000)
        }
        ws.onerror = () => { try { ws.close() } catch (err) { console.warn('[Dewey] Failed to close errored Vicky session socket', err) } }
      } catch (err) {
        console.warn('[Dewey] Failed to connect Vicky session listener; retrying', err)
        setTimeout(connectVicky, backoff)
        backoff = Math.min(backoff * 2, 30000)
      }
    }

    connectVicky()

    return () => {
      alive = false
      if (ws) try { ws.close() } catch (err) { console.warn('[Dewey] Failed to close Vicky session listener during cleanup', err) }
    }
  }, [])

  // Quick Action Functions
  const triggerQuickAction = (promptText, metadata) => {
    if (isDeweyResponding) return

    interruptSpeech()
    addMessage(promptText, 'user')
    deweyRespond(promptText, metadata)
  }

  const getNewsHeadlines = () => {
    interruptSpeech()
    setNewsMode(true)
  }

  const getRecommendations = () => {
    triggerQuickAction(
      'Can you recommend some games for me?',
      { action: 'recommendations' }
    )
  }

  const aboutArcade = () => {
    triggerQuickAction(
      'Tell me about G&G Arcade and what is happening there right now.',
      { action: 'arcade-overview' }
    )
  }

  const getGameTrivia = () => {
    interruptSpeech()
    setTriviaMode(true)
  }

  // Carousel Rotation: click a side card to rotate it to center
  const rotateCarousel = useCallback((clickedIndex) => {
    if (clickedIndex === activeCardIndex || galleryItems.length < 2) return
    const item = galleryItems[clickedIndex]
    if (!item) return

    // Reorder: clicked item becomes index 0 (center)
    const reordered = [item, ...galleryItems.filter((_, i) => i !== clickedIndex)]
    setGalleryItems(reordered)
    setActiveCardIndex(0)
    setTechBriefing(null)

    // Update lore text to match the new center card
    if (item.eraDescription) setLoreText(item.eraDescription)
    if (item.era) setEraTitle(item.era)
    else setEraTitle(`${item.title} - ${item.year}`)

    console.log('[Dewey] Carousel rotated to:', item.title)
  }, [galleryItems, activeCardIndex])

  // Stat Expansion: click a data point on the active card for deeper lore
  const fetchTechBriefing = useCallback(async (statType, game) => {
    if (techBriefingLoading || !game?.title) return
    setTechBriefingLoading(true)
    setTechBriefing(null)

    const queryMap = {
      year: `Tell me about the arcade industry in ${game.year} when ${game.title} was released. What else came out that year?`,
      publisher: `Tell me about ${game.publisher} as an arcade game developer. What were their most important contributions?`,
      cpu: `Explain the ${game.cpu || 'hardware'} used in the ${game.title} arcade cabinet. What made this hardware special for its time?`,
      genre: `Deep dive into the ${game.genre} genre in arcade gaming. How did ${game.title} define or evolve it?`
    }
    const query = queryMap[statType] || `Tell me more about ${game.title} ${statType}`

    console.log('[Dewey] Tech briefing requested:', statType, game.title)

    try {
      const result = await searchArcadeLore(query)
      const briefingItem = result?.items?.[0]
      if (briefingItem) {
        setTechBriefing({
          statType,
          title: `Technical Briefing: ${statType === 'cpu' ? game.cpu : statType === 'year' ? game.year : statType === 'publisher' ? game.publisher : game.genre}`,
          content: briefingItem.description || briefingItem.eraDescription || '',
          game: game.title
        })
        if (briefingItem.eraDescription) setLoreText(briefingItem.eraDescription)
        if (briefingItem.era) setEraTitle(briefingItem.era)
      }

      // AA_HANDOFF_TRUTH: system-health is quarantined — do not inject Doc chip.
      // When SystemHealthPanel actively consumes ?context, remove this comment
      // and reinstate the chip injection here.
    } catch (err) {
      console.warn('[Dewey] Tech briefing failed:', err)
      setTechBriefing({ statType, title: 'Briefing Unavailable', content: 'Could not fetch deeper lore at this time.', game: game.title })
    } finally {
      setTechBriefingLoading(false)
    }
  }, [techBriefingLoading])

  // Hero Card Expansion: toggle expanded view of the active card
  const toggleExpand = useCallback(() => {
    setIsExpanded(prev => !prev)
  }, [])

  // Category Navigation: click a badge to search for related games
  const categorySearch = useCallback(async (category, value, currentGame) => {
    if (!value || isDeweyResponding) return

    const queryMap = {
      year: `Show me other iconic arcade games from ${value}`,
      publisher: `Show me the best arcade games made by ${value}`,
      genre: `Show me classic ${value} arcade games`
    }
    const query = queryMap[category] || `Show me arcade games related to ${value}`

    console.log('[Dewey] Category search:', category, value)
    setIsLoading(true)
    setIsExpanded(false)
    setTechBriefing(null)

    try {
      const result = await searchArcadeLore(query)
      if (result?.items?.length > 0) {
        setGalleryItems(result.items.map(g => ({
          title: g.title || 'Unknown',
          publisher: g.publisher || '',
          year: String(g.year || ''),
          genre: g.genre || '',
          cpu: g.cpu || '',
          resolution: g.resolution || '',
          description: g.description || '',
          tags: Array.isArray(g.tags) ? g.tags : [],
          image: g.image || ''
        })))
        if (result.items[0].eraDescription) setLoreText(result.items[0].eraDescription)
        if (result.items[0].era) setEraTitle(result.items[0].era)
        setActiveCardIndex(0)
        setShowGallery(true)
        addSystemMessage(`Showing ${category}: ${value}`)
      }
    } catch (err) {
      console.warn('[Dewey] Category search failed:', err)
    } finally {
      setIsLoading(false)
    }
  }, [isDeweyResponding])

  // Infinite Carousel: fetch more items when reaching the last card
  const fetchMoreCarouselItems = useCallback(async () => {
    if (isFetchingMore.current || galleryItems.length === 0) return
    isFetchingMore.current = true

    const lastItem = galleryItems[galleryItems.length - 1]
    const query = `Show me 3 arcade games related to ${lastItem.title} from the ${lastItem.era || 'same era'}`

    console.log('[Dewey] Infinite carousel: fetching more items related to', lastItem.title)

    try {
      const result = await searchArcadeLore(query)
      if (result?.items?.length > 0) {
        const newItems = result.items
          .filter(g => !galleryItems.some(existing => existing.title.toLowerCase() === (g.title || '').toLowerCase()))
          .map(g => ({
            title: g.title || 'Unknown',
            publisher: g.publisher || '',
            year: String(g.year || ''),
            genre: g.genre || '',
            cpu: g.cpu || '',
            resolution: g.resolution || '',
            description: g.description || '',
            tags: Array.isArray(g.tags) ? g.tags : [],
            image: g.image || ''
          }))

        if (newItems.length > 0) {
          setGalleryItems(prev => [...prev, ...newItems])
          console.log('[Dewey] Infinite carousel: added', newItems.length, 'items:', newItems.map(g => g.title))
        }
      }
    } catch (err) {
      console.warn('[Dewey] Infinite carousel fetch failed:', err)
    } finally {
      isFetchingMore.current = false
    }
  }, [galleryItems])

  const openArchiveCard = useCallback((card) => {
    const expandedItems = Array.isArray(card?.expandedItems)
      ? card.expandedItems.map(normalizeGalleryItem).filter(item => item.title || item.image || item.videoUrl || item.description)
      : []
    if (!expandedItems.length) return

    const primary = expandedItems[0]
    setGalleryItems(expandedItems)
    setLoreText(primary.eraDescription || primary.description || DEFAULT_LORE)
    setEraTitle(primary.era || (primary.year ? `${primary.title} - ${primary.year}` : primary.title || DEFAULT_ERA))
    setActiveCardIndex(0)
    setTechBriefing(null)
    setIsExpanded(false)
    setShowGallery(true)
  }, [])

  const openImageViewer = useCallback((item, items = []) => {
    const normalizedItem = normalizeGalleryItem(item || {})
    const sourceItems = Array.isArray(items) && items.length > 0 ? items : [normalizedItem]
    const viewerItems = sourceItems
      .map(normalizeGalleryItem)
      .filter(entry => entry.image || entry.videoUrl)

    if (!viewerItems.length) return

    const targetIndex = normalizedItem.videoUrl
      ? viewerItems.findIndex(entry => entry.videoUrl === normalizedItem.videoUrl)
      : normalizedItem.image
      ? viewerItems.findIndex(entry => entry.image === normalizedItem.image)
      : -1

    setImageViewer({
      items: viewerItems,
      index: targetIndex >= 0 ? targetIndex : 0
    })
  }, [])

  const closeImageViewer = useCallback(() => {
    setImageViewer(null)
  }, [])

  const stepImageViewer = useCallback((direction, event) => {
    // WHY(DEWEY-GALLERY-01): stop the backdrop close handler so the first nav tap always advances the gallery.
    event?.stopPropagation?.()
    event?.preventDefault?.()
    setImageViewer(prev => {
      if (!prev?.items?.length) return prev
      const currentIndex = Number.isInteger(prev.index) ? prev.index : 0
      const nextIndex = (currentIndex + direction + prev.items.length) % prev.items.length
      return { ...prev, index: nextIndex }
    })
  }, [])

  useEffect(() => {
    if (!imageViewer) return undefined

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        closeImageViewer()
      } else if (event.key === 'ArrowLeft') {
        stepImageViewer(-1)
      } else if (event.key === 'ArrowRight') {
        stepImageViewer(1)
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [imageViewer, closeImageViewer, stepImageViewer])

  // Trigger infinite fetch when rotating to the last card
  useEffect(() => {
    if (showGallery && galleryItems.length > 0) {
      // If the current center card is the last or second-to-last, prefetch more
      const isNearEnd = galleryItems.length <= 3
      if (isNearEnd && !isFetchingMore.current) {
        fetchMoreCarouselItems()
      }
    }
  }, [galleryItems.length, showGallery, fetchMoreCarouselItems])

  // HES Drill Down: generate persistent LoRa chip when gallery is active.
  useEffect(() => {
    if (!showGallery || galleryItems.length === 0) return
    const primary = galleryItems[0]
    if (!primary?.title) return

    if (!recommendedPanels.some(p => p.id === 'launchbox')) {
      setRecommendedPanels(prev => {
        if (prev.some(p => p.id === 'launchbox')) return prev
        return [...prev, { id: 'launchbox', label: `LoRa: Find "${primary.title}" in Library` }]
      })
      setHandoffText(`Exploring ${primary.title} (${primary.year}) - ${primary.publisher}`)
    }
  }, [showGallery, galleryItems, recommendedPanels])

  const showPreferences = () => {
    if (isDeweyResponding) return

    if (currentUser.id === 'guest') {
      addSystemMessage('Select a user profile to view preferences, or create a new profile.')
      return
    }

    // Display current user preferences
    const prefs = currentUser.preferences
    let prefsText = `?? ${currentUser.name}'s Gaming Preferences:<br><br>`
    prefsText += `Favorite Genres: ${prefs.genres.length > 0 ? prefs.genres.join(', ') : '[Not set]'}<br>`
    prefsText += `Favorite Franchises: ${prefs.franchises.length > 0 ? prefs.franchises.join(', ') : '[Not set]'}<br>`
    prefsText += `Interests: ${prefs.keywords.length > 0 ? prefs.keywords.join(', ') : '[Not set]'}<br><br>`
    prefsText += `Tell me about games you like and I'll remember them for next time!`

    addMessage("Show me my preferences", 'user')
    setShowTypingIndicator(true)

    setTimeout(() => {
      setShowTypingIndicator(false)
      addMessage(prefsText, 'dewey')
    }, 800)
  }

  function buildPanelHandoff(targetPanelId, fallbackText = '') {
    const gallerySubject = showGallery && galleryItems[0]?.title ? galleryItems[0] : null
    const activeSubject = activeSubjectRef.current || toActiveSubject(gallerySubject || {}, gallerySubject?.visual_intent || gallerySubject?.genre || '')
    const title = String(activeSubject?.title || gallerySubject?.gameTitle || gallerySubject?.title || '').trim()
    const topic = String(fallbackText || (title ? `Exploring ${title}` : '')).trim()
    const platform = String(activeSubject?.platform || gallerySubject?.platform || '').trim()

    return {
      source: 'dewey',
      target: targetPanelId,
      topic,
      summary: topic,
      title,
      platform,
      active_subject: activeSubject || (title ? { title, platform } : null),
      visual_intent: activeSubject?.visual_intent || gallerySubject?.visual_intent || gallerySubject?.genre || ''
    }
  }

  async function sendHandoffToServer(targetPanelId, handoffText, handoffPayload = null) {
    console.log('[Dewey] Sending handoff to server:', { target: targetPanelId, summary: handoffText, handoff: handoffPayload })
    const response = await fetch('/api/local/dewey/handoff', {
      method: 'POST',
      headers: buildStandardHeaders({
        panel: 'dewey',
        scope: 'state',
        extraHeaders: { 'Content-Type': 'application/json' }
      }),
      body: JSON.stringify({
        target: targetPanelId,
        summary: handoffText,
        timestamp: new Date().toISOString(),
        topic: handoffPayload?.topic || handoffText,
        active_subject: handoffPayload?.active_subject || null,
        handoff: handoffPayload || null
      })
    })
    console.log('[Dewey] Handoff response:', response.status, response.ok)
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload?.detail || `Dewey handoff failed (${response.status}).`)
    }
    return response
  }

  const handleOpenPanel = useCallback(async (panel) => {
    if (!panel?.id) return
    interruptSpeech()
    console.log('[Dewey] Opening panel:', panel.label, 'ID:', panel.id, 'with context:', handoffText)
    const handoffPayload = buildPanelHandoff(panel.id, handoffText)
    try {
      await sendHandoffToServer(panel.id, handoffPayload.summary || handoffText, handoffPayload)
    } catch (error) {
      console.error('[Dewey] Handoff send failed:', error)
      addMessage(`I couldn't open ${panel.label || 'that panel'} because the handoff was not saved: ${error?.message || 'unknown error'}`, 'dewey')
      return
    }

    const params = new URLSearchParams({ agent: panel.id })
    if (handoffPayload.topic) params.set('context', handoffPayload.topic)
    if (handoffPayload.title) params.set('title', handoffPayload.title)
    if (handoffPayload.platform) params.set('platform', handoffPayload.platform)
    if (handoffPayload.title || handoffPayload.topic) params.set('handoff', JSON.stringify(handoffPayload))
    const targetUrl = `/assistants?${params.toString()}`

    // In compact overlay mode, chip handoff should expand to full-size panel.
    if (isOverlayMode && typeof window !== 'undefined') {
      try {
        const cmd = new URL(window.location.href)
        cmd.searchParams.set('__overlay_cmd', 'expand')
        cmd.searchParams.set('target', targetUrl)
        cmd.searchParams.set('_', String(Date.now()))
        window.location.assign(cmd.toString())
        return
      } catch (error) {
        console.warn('[Dewey] Overlay expand command failed, using in-place navigation', error)
      }
    }

    console.log('[Dewey] Navigating to URL:', targetUrl)
    console.log('[Dewey] Agent parameter will be:', panel.id)
    navigate(targetUrl)
  }, [addMessage, navigate, handoffText, interruptSpeech, isOverlayMode, showGallery, galleryItems])

  // Format timestamp
  const formatTime = (date) => {
    return date.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit'
    })
  }

  const defaultInputHint = 'Press Enter to send - use quick buttons for common requests'
  const micStatusMessage = !speechSupported
    ? 'Voice input is not supported in this browser.'
    : (!wsConnected && !isRecording)
      ? 'Voice input is connecting.'
      : voiceInputState === 'transcribing'
        ? 'Transcribing...'
        : ''
  const micDisabled = !speechSupported ||
    (!wsConnected && !isRecording) ||
    voiceInputState === 'transcribing' ||
    (isDeweyResponding && !isRecording)
  const micButtonCopy = getMicButtonCopy(isRecording)
  const stopSpeechTitle = isDeweySpeaking ? 'Stop Dewey voice' : 'Dewey voice is idle'
  const statusLabel = isDeweySpeaking
    ? 'Speaking'
    : isRecording
      ? 'Listening'
      : voiceInputState === 'transcribing'
        ? 'Transcribing'
        : wsConnected
          ? 'Active'
          : 'Connecting'
  const inputHintText = speechWarning || micStatusMessage || defaultInputHint
  const shouldShowHandoff = recommendedPanels.length > 0 && Boolean(handoffText)
  const imageViewerItems = imageViewer?.items || []
  const imageViewerItem = imageViewerItems[imageViewer?.index || 0] || null
  const imageViewerHasMultiple = imageViewerItems.length > 1
  const imageViewerIsVideo = imageViewerItem?.kind === 'video' && Boolean(imageViewerItem?.videoUrl)
  const imageViewerMediaLabel = imageViewerIsVideo ? 'video' : 'image'

  return (
    <div className="dewey-historian">
      {isOverlayMode && overlayBootFrameVisible && (
        <div className="dh-overlay-boot-frame" aria-live="polite">
          <div className="dh-overlay-boot-frame-inner">
            <span className="dh-overlay-boot-kicker">DEWEY HUD</span>
            <strong>ARCHIVE SPINNING UP...</strong>
          </div>
        </div>
      )}
      {triviaMode ? (
        <TriviaExperience
          currentUser={currentUser}
          onExit={() => {
            interruptSpeech()
            setTriviaMode(false)
          }}
        />
      ) : newsMode ? (
        <GamingNews
          onExit={() => {
            interruptSpeech()
            setNewsMode(false)
          }}
        />
      ) : (
        <>
          {/* Ambient background blobs */}
          <div className="dh-ambient">
            <div className="dh-ambient-cyan"></div>
            <div className="dh-ambient-lime"></div>
          </div>

          {/* Floating header pill */}
          <header className="dh-header">
            <div className="glass-pill dh-header-inner">
              <div className="dh-header-identity">
                <div className="dh-header-avatar">
                  <img src="/dewey-avatar.jpeg" alt="Dewey" />
                </div>
                <div className="dh-profile-select-wrap">
                  <span className="dh-profile-select-tag">Identity</span>
                  <select
                    className="dh-profile-select"
                    aria-label="Select profile"
                    value={selectedProfileId}
                    onChange={handleProfileSelect}
                  >
                    {profileOptions.map((option) => (
                      <option key={option.userId} value={option.userId}>
                        {option.displayName}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="dh-header-session">
                <div className="dh-header-session-info">
                  <span className="dh-header-session-tag">Historian Session</span>
                  <span className="dh-header-session-user">{currentUser.name || 'Guest Archeologist'}</span>
                </div>
                <span
                  className={`dh-coach-status ${coachBadgeMeta.className}`}
                  role="status"
                  aria-label={`Dewey coaching status: ${coachBadgeLabel}`}
                  title={coachStatus?.reason || coachBadgeLabel}
                >
                  {coachBadgeLabel}
                </span>
              </div>
            </div>
          </header>

          {/* Main scrollable content */}
          <main className="dh-main">
            <div className="dh-scroll-area" ref={messagesContainerRef}>

              {/* WHY(DEWEY-UX-01): Gallery carousel DISABLED — images now appear only inline
                 within chat messages (archiveCards). The carousel forced users to scroll to
                 the top of the panel, losing their place in the conversation. The inline cards
                 at each chat message provide better context retention.
                 To re-enable: change `false` back to `showGallery` below. */}
              {false && showGallery && galleryItems.length > 0 && (() => {
                const primary = galleryItems[0]
                const showLeft = galleryItems.length >= 2 ? galleryItems[1] : null
                const showRight = galleryItems.length >= 3 ? galleryItems[2] : null

                return (
                  <>
                    {/* Dim overlay when expanded */}
                    {isExpanded && <div className="dh-expand-overlay" onClick={toggleExpand}></div>}

                    <div className={`dh-gallery ${isExpanded ? 'dh-gallery-expanded' : ''}`}>
                      {showLeft && !isExpanded && (
                        <div className="dh-card-side" onClick={() => rotateCarousel(1)} role="button" tabIndex={0} aria-label={`View ${showLeft.title}`}>
                          <div className="dh-card-year-badge">{showLeft.year}</div>
                          <div className="dh-card-img-wrap">
                            <div className="dh-card-gradient-up"></div>
                            {showLeft.image && <img src={showLeft.image} alt={showLeft.title} />}
                            <div className="dh-card-side-info">
                              <h3>{showLeft.title}</h3>
                              <p>{showLeft.publisher}</p>
                            </div>
                          </div>
                        </div>
                      )}
                      {primary && (
                        <div className={`dh-card-active ${isExpanded ? 'dh-card-hero-expanded' : ''}`}>
                          <div className="dh-card-active-tags">
                            {primary.tags?.map((tag, i) => (
                              <div key={i} className={`${i === 0 ? 'dh-tag-cyan' : 'dh-tag-lime'} dh-stat-click`}
                                onClick={(event) => {
                                  event.stopPropagation()
                                  categorySearch(i === 0 ? 'genre' : 'year', i === 0 ? primary.genre : primary.year, primary)
                                }}
                                title={`Browse more ${i === 0 ? primary.genre : primary.year} games`}>
                                {tag}
                              </div>
                            ))}
                            {primary.year && (
                              <div className="dh-tag-lime dh-stat-click"
                                onClick={(event) => {
                                  event.stopPropagation()
                                  categorySearch('year', primary.year, primary)
                                }}
                                title={`Browse more games from ${primary.year}`}>
                                {primary.year}
                              </div>
                            )}
                          </div>
                          <div className="dh-card-img-wrap">
                            <div className="dh-card-gradient-down"></div>
                            {primary.image && (
                              <button
                                type="button"
                                className="dh-card-image-button"
                                onClick={(event) => {
                                  event.stopPropagation()
                                  openImageViewer(primary, galleryItems)
                                }}
                                aria-label={`Open ${primary.title || 'archive media'} ${primary.kind === 'video' ? 'video' : 'image'}`}
                              >
                                <img src={primary.image} alt={primary.title} />
                              </button>
                            )}
                            <div
                              className="dh-card-active-overlay"
                              onClick={() => {
                                if (primary.image) openImageViewer(primary, galleryItems)
                              }}
                            >
                              <h2>{primary.title}</h2>
                              <div className="dh-card-active-meta">
                                <span className="dh-publisher dh-stat-click"
                                  onClick={(event) => {
                                    event.stopPropagation()
                                    categorySearch('publisher', primary.publisher, primary)
                                  }}
                                  title={`Browse more games by ${primary.publisher}`}>
                                  {primary.publisher}
                                </span>
                                <span className="dh-dot"></span>
                                <span className="dh-genre dh-stat-click"
                                  onClick={(event) => {
                                    event.stopPropagation()
                                    categorySearch('genre', primary.genre, primary)
                                  }}
                                  title={`Browse more ${primary.genre} games`}>
                                  {primary.genre}
                                </span>
                                {primary.cpu && (
                                  <>
                                    <span className="dh-dot"></span>
                                    <span className="dh-genre dh-stat-click dh-cpu-stat"
                                      onClick={(event) => {
                                        event.stopPropagation()
                                        fetchTechBriefing('cpu', primary)
                                      }}
                                      title="Click for hardware deep-dive">
                                      {primary.cpu}
                                    </span>
                                  </>
                                )}
                              </div>
                              <p className="dh-card-active-desc">{primary.description}</p>
                              {/* Expanded tech specs */}
                              {isExpanded && (
                                <div className="dh-expanded-specs">
                                  {primary.resolution && (
                                    <div className="dh-spec-row">
                                      <span className="material-symbols-outlined" style={{ fontSize: 14 }}>monitor</span>
                                      <span>Resolution: {primary.resolution}</span>
                                    </div>
                                  )}
                                  {primary.cpu && (
                                    <div className="dh-spec-row">
                                      <span className="material-symbols-outlined" style={{ fontSize: 14 }}>memory</span>
                                      <span>CPU: {primary.cpu}</span>
                                    </div>
                                  )}
                                  <div className="dh-spec-row">
                                    <span className="material-symbols-outlined" style={{ fontSize: 14 }}>business</span>
                                    <span>Developer: {primary.publisher}</span>
                                  </div>
                                  <div className="dh-spec-row">
                                    <span className="material-symbols-outlined" style={{ fontSize: 14 }}>calendar_month</span>
                                    <span>Released: {primary.year}</span>
                                  </div>
                                </div>
                              )}
                              {/* Inspect / Collapse button */}
                              <div className="dh-card-active-actions">
                                <button
                                  className="dh-btn-inspect"
                                  onClick={(event) => {
                                    event.stopPropagation()
                                    toggleExpand()
                                  }}
                                >
                                  {isExpanded ? 'Collapse' : 'Inspect'}
                                </button>
                              </div>
                            </div>
                          </div>
                          <div className="dh-card-active-border"></div>
                        </div>
                      )}
                      {showRight && (
                        <div className="dh-card-side" onClick={() => rotateCarousel(2)} role="button" tabIndex={0} aria-label={`View ${showRight.title}`}>
                          <div className="dh-card-year-badge">{showRight.year}</div>
                          <div className="dh-card-img-wrap">
                            <div className="dh-card-gradient-up"></div>
                            {showRight.image && <img src={showRight.image} alt={showRight.title} />}
                            <div className="dh-card-side-info">
                              <h3>{showRight.title}</h3>
                              <p>{showRight.publisher}</p>
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                    <div className="dh-era-analysis">
                      <h3>{eraTitle}</h3>
                      <p>{loreText}</p>
                    </div>
                    {/* Technical Briefing - expanded stat deep-dive */}
                    {techBriefingLoading && (
                      <div className="dh-tech-briefing dh-tech-loading">
                        <span className="material-symbols-outlined dh-tech-icon">science</span>
                        <span>Researching deeper lore...</span>
                      </div>
                    )}
                    {techBriefing && !techBriefingLoading && (
                      <div className="dh-tech-briefing">
                        <div className="dh-tech-header">
                          <span className="material-symbols-outlined dh-tech-icon">science</span>
                          <h4>{techBriefing.title}</h4>
                          <button className="dh-tech-close" onClick={() => setTechBriefing(null)} aria-label="Close briefing">
                            <span className="material-symbols-outlined">close</span>
                          </button>
                        </div>
                        <p className="dh-tech-content">{techBriefing.content}</p>
                      </div>
                    )}
                  </>
                )
              })()}

              {/* Chat messages */}
              <div className="dh-chat-messages">
                {messages.map((msg, idx) => {
                  if (msg.role === 'system') {
                    return (
                      <div key={idx} className="dh-system-msg">
                        {msg.text}
                      </div>
                    )
                  }

                  const cls = ['dh-message', msg.role]
                  if (msg.isError) cls.push('error')
                  if (msg.isVoiceDraft) cls.push('voice-draft')
                  const archiveCards = Array.isArray(msg.archiveCards) ? msg.archiveCards.filter(Boolean) : []
                  if (archiveCards.length > 0) cls.push('has-archive-card')

                  return (
                    <div key={msg.id || idx} className={cls.join(' ')} aria-live="polite">
                      {msg.role === 'dewey' && (
                        <div className="dh-msg-avatar">
                          <img src="/dewey-avatar.jpeg" alt="Dewey" />
                        </div>
                      )}
                      <div className="dh-msg-body">
                        <span dangerouslySetInnerHTML={{ __html: msg.text }}></span>
                        {msg.role === 'dewey' && archiveCards.length > 0 && (
                          <div className="dh-inline-archive-cards">
                            {archiveCards.map(card => (
                              <InlineArchiveCard
                                key={card.id || `${card.title}-${card.videoUrl || card.imageUrl}`}
                                card={card}
                                onOpenArchive={openArchiveCard}
                                onPreviewImage={openImageViewer}
                              />
                            ))}
                          </div>
                        )}
                        <div className="dh-message-time">{formatTime(msg.timestamp)}</div>
                      </div>
                    </div>
                  )
                })}

                {isLoading && (
                  <div className="dh-typing">
                    <div className="dh-msg-avatar">
                      <img src="/dewey-avatar.jpeg" alt="Dewey" />
                    </div>
                    <span>{waitingCopy || 'Let me check the archive...'}</span>
                  </div>
                )}
              </div>

              {/* Handoff chips */}
              {shouldShowHandoff && (
                <div className="dh-handoff">
                  <div className="dh-handoff-title">Dewey suggests these helpers:</div>
                  <div className="dh-handoff-subtitle">When you open one, you can tell them:</div>
                  <div className="dh-handoff-quote">{handoffText}</div>
                  <div className="dh-handoff-chips" role="list">
                    {recommendedPanels.map(panel => (
                      <button
                        key={panel.id}
                        type="button"
                        className="dh-handoff-chip"
                        onClick={() => handleOpenPanel(panel)}
                      >
                        {panel.label}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Bottom dock: avatar + input + pills */}
              <div className="dh-dock">
                <div className="dh-dock-inner">
                  {/* Dewey title block */}
                  <div className="dh-avatar-block">
                    <div style={{ textAlign: 'center' }}>
                      <p className="dh-archive-tag">Archive System Online</p>
                      <h2>Dewey: The Arcade Historian</h2>
                    </div>
                  </div>

                  {/* Input bar */}
                  <div className="dh-input-wrap">
                    <div className="dh-input-glow">
                      <div className="glass-pill dh-input-bar">
                        <div className="dh-input-left">
                          <button
                            className={`dh-eq-btn ${isRecording ? 'recording' : ''}`}
                            onClick={startVoice}
                            title={micButtonCopy.title}
                            aria-label={micButtonCopy.ariaLabel}
                            aria-pressed={isRecording}
                            type="button"
                            disabled={micDisabled}
                          >
                            <span className="material-symbols-outlined dh-eq-icon">graphic_eq</span>
                          </button>
                          <input
                            ref={inputRef}
                            type="text"
                            value={input}
                            onChange={handleInputChange}
                            onFocus={handleInputFocus}
                            onKeyPress={handleKeyPress}
                            placeholder="Tell me about the first arcade hit."
                            autoComplete="off"
                            disabled={false}
                          />
                        </div>
                        <div className="dh-input-right">
                          <div className={`dh-status-pill ${isDeweySpeaking ? 'speaking' : ''}`}>
                            <div className={`dh-status-dot ${isDeweySpeaking ? 'speaking' : ''}`}></div>
                            <span className={`dh-status-label ${isDeweySpeaking ? 'speaking' : ''}`}>{statusLabel}</span>
                          </div>
                          <button
                            className={`dh-stop-btn ${isDeweySpeaking ? 'visible' : ''}`}
                            onClick={interruptSpeech}
                            title={stopSpeechTitle}
                            aria-label={stopSpeechTitle}
                            type="button"
                            disabled={!isDeweySpeaking}
                          >
                            <span className="material-symbols-outlined" style={{ fontSize: 22 }}>stop_circle</span>
                          </button>
                          <button
                            className="dh-send-btn"
                            onClick={sendMessage}
                            title="Send Message"
                            disabled={isDeweyResponding || !input.trim()}
                          >
                            <span className="material-symbols-outlined" style={{ fontWeight: 700 }}>send</span>
                          </button>
                        </div>
                      </div>
                    </div>
                    {/* Quick-action pills */}
                    <div className="dh-pills">
                      <input
                        ref={referencePhotoInputRef}
                        type="file"
                        accept="image/*"
                        className="dh-reference-photo-input"
                        onChange={handleReferencePhotoChange}
                        aria-label="Choose a reference photo for Dewey"
                      />
                      <button
                        type="button"
                        className={`dh-pill dh-reference-photo-pill ${pendingReferencePhoto ? 'attached' : ''}`}
                        onClick={chooseReferencePhoto}
                        disabled={isDeweyResponding}
                      >
                        <span className="material-symbols-outlined" style={{ fontSize: 14, color: 'var(--dh-primary)' }}>image_search</span>
                        <span className="dh-pill-label">Send photo to Dewey</span>
                      </button>
                      <button className="dh-pill" onClick={getNewsHeadlines}>
                        <span className="material-symbols-outlined" style={{ fontSize: 14, color: 'var(--dh-primary)' }}>newspaper</span>
                        <span className="dh-pill-label">Gaming News</span>
                      </button>
                      <button className="dh-pill" onClick={getRecommendations}>
                        <span className="material-symbols-outlined" style={{ fontSize: 14, color: 'var(--dh-secondary)' }}>auto_awesome</span>
                        <span className="dh-pill-label">Recommended</span>
                      </button>
                      <button className="dh-pill" onClick={aboutArcade}>
                        <span className="material-symbols-outlined" style={{ fontSize: 14, color: 'var(--dh-primary)' }}>sports_esports</span>
                        <span className="dh-pill-label">G&G Arcade</span>
                      </button>
                      <button className="dh-pill" onClick={getGameTrivia}>
                        <span className="material-symbols-outlined" style={{ fontSize: 14, color: 'var(--dh-secondary)' }}>psychology</span>
                        <span className="dh-pill-label">Trivia</span>
                      </button>
                    </div>
                    <div className="dh-reference-photo-hint">
                      <span>{DEWEY_REFERENCE_PHOTO_TEST_HINT}</span>
                      {pendingReferencePhoto && (
                        <button type="button" onClick={clearPendingReferencePhoto}>
                          Attached: {pendingReferencePhoto.fileName}. Clear
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </main>

          {/* Footer */}
          <footer className="dh-footer">
            <div className="dh-footer-inner">
              <div className="dh-footer-left">
                <div className="dh-footer-item">
                  <span className="dh-footer-dot-cyan"></span>
                  <span>Sub-Space Link Active</span>
                </div>
                <div className="dh-footer-item">
                  <span className="dh-footer-dot-lime"></span>
                  <span>TFLOPS: 12.4 Normal</span>
                </div>
              </div>
              <div className="dh-footer-right">
                <span>Protocol 9.04.1</span>
              </div>
            </div>
          </footer>
          {imageViewerItem && (
            <div
              className="dh-image-preview"
              role="dialog"
              aria-modal="true"
              aria-label={`Media preview for ${imageViewerItem.title || 'archive media'}`}
              onClick={closeImageViewer}
            >
              <div className="dh-image-preview-panel" onClick={(event) => event.stopPropagation()}>
                <div className="dh-image-preview-toolbar">
                  <div className="dh-image-preview-title">
                    <span className="dh-image-preview-kicker">{imageViewerItem.genre || imageViewerItem.mediaFolder || (imageViewerIsVideo ? 'Gameplay video' : 'Archive image')}</span>
                    <h3>{imageViewerItem.title || 'Archive media'}</h3>
                  </div>
                  <button
                    type="button"
                    className="dh-image-preview-close"
                    onClick={closeImageViewer}
                    aria-label="Close image preview"
                  >
                    <span className="material-symbols-outlined">close</span>
                  </button>
                </div>
                <div className="dh-image-preview-stage">
                  {imageViewerHasMultiple && (
                    <button
                      type="button"
                      className="dh-image-preview-nav dh-image-preview-prev"
                      onClick={(event) => stepImageViewer(-1, event)}
                      aria-label={`Previous ${imageViewerMediaLabel}`}
                    >
                      <span className="dh-image-preview-nav-glyph" aria-hidden="true">&#9664;</span>
                    </button>
                  )}
                  <div className="dh-image-preview-media">
                    {imageViewerIsVideo ? (
                      <video
                        key={imageViewerItem.videoUrl || imageViewerItem.image}
                        src={imageViewerItem.videoUrl}
                        poster={imageViewerItem.poster || imageViewerItem.image || undefined}
                        controls
                        playsInline
                        preload="metadata"
                        aria-label={`${imageViewerItem.title || 'Gameplay'} video snap`}
                      />
                    ) : (
                      <img
                        key={imageViewerItem.image}
                        src={imageViewerItem.image}
                        alt={imageViewerItem.title || 'Archive image'}
                      />
                    )}
                  </div>
                  {imageViewerHasMultiple && (
                    <button
                      type="button"
                      className="dh-image-preview-nav dh-image-preview-next"
                      onClick={(event) => stepImageViewer(1, event)}
                      aria-label={`Next ${imageViewerMediaLabel}`}
                    >
                      <span className="dh-image-preview-nav-glyph" aria-hidden="true">&#9654;</span>
                    </button>
                  )}
                </div>
                {(imageViewerItem.description || imageViewerHasMultiple) && (
                  <div className="dh-image-preview-caption">
                    {imageViewerItem.description && <p>{imageViewerItem.description}</p>}
                    {imageViewerHasMultiple && (
                      <span>{(imageViewer?.index ?? 0) + 1} / {imageViewerItems.length}</span>
                    )}
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
