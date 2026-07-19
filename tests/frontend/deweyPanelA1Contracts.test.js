import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from '@jest/globals';

const __filename = fileURLToPath(import.meta.url);
const repoRoot = path.resolve(path.dirname(__filename), '..', '..');
const deweyPanelSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'dewey', 'DeweyPanel.jsx'),
  'utf8',
);
const deweyPanelCss = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'dewey', 'DeweyPanel.css'),
  'utf8',
);
const deweyMediaUtilsSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'panels', 'dewey', 'deweyMediaUtils.js'),
  'utf8',
);
const deweySearchClientSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'src', 'services', 'deweySearchClient.js'),
  'utf8',
);
const deweyElectronMainSource = fs.readFileSync(
  path.join(repoRoot, 'frontend', 'electron', 'main.cjs'),
  'utf8',
);

describe('Dewey panel A1 contracts', () => {
  it('uses the balanced voice capture cadence', () => {
    expect(deweyPanelSource).toContain('silenceDurationMs: 1500');
    expect(deweyPanelSource).toContain('minSpeechMs: 500');
    expect(deweyPanelSource).toContain('chunkIntervalMs: 250');
  });

  it('renders local video snaps as inline click-to-play media', () => {
    expect(deweyPanelSource).toContain('dh-inline-archive-media-video');
    expect(deweyPanelSource).toContain('<video');
    expect(deweyPanelSource).toContain('controls');
    expect(deweyPanelSource).toContain('playsInline');
    expect(deweyPanelSource).toContain('preload="metadata"');
    expect(deweyPanelSource).not.toContain('autoPlay');
  });

  it('keys archive cards by concrete media identity instead of title alone', () => {
    expect(deweyPanelSource).toContain('hashArchiveIdentity');
    expect(deweyPanelSource).toContain('getArchiveIdentityParts');
    expect(deweyPanelSource).toContain('itemOrTitle.platform');
    expect(deweyPanelSource).toContain('itemOrTitle.mediaFolder || itemOrTitle.folder');
    expect(deweyPanelSource).toContain('itemOrTitle.videoUrl || itemOrTitle.image || itemOrTitle.imageUrl || itemOrTitle.url || itemOrTitle.poster');
    expect(deweyPanelSource).toContain('id: makeArchiveId(source, primary, 0)');
    expect(deweyPanelSource).not.toContain('id: makeArchiveId(source, primary.title, 0)');
  });

  it('keeps video snaps full-frame in inline cards and preview modals', () => {
    expect(deweyPanelCss).toContain('.dewey-historian .dh-inline-archive-media video');
    expect(deweyPanelCss).toContain('gameplay snaps are evidence, not decorative crops');
    expect(deweyPanelCss).toContain('object-fit: contain');
    expect(deweyPanelCss).toContain('.dewey-historian .dh-image-preview-media');
    expect(deweyPanelCss).toContain('metadata can load after layout');
    expect(deweyPanelCss).toContain('width: 100%;');
  });

  it('renders unavailable media/search outcomes as a distinct outage state', () => {
    expect(deweyPanelSource).toContain("status: 'unavailable'");
    expect(deweyPanelSource).toContain("mediaResolveResult?.status === 'unavailable'");
    expect(deweyPanelSource).toContain("mediaResolveResult?.webFallbackStatus === 'unavailable'");
    expect(deweyPanelSource).toContain("searchResult?.status === 'unavailable'");
    expect(deweyPanelSource).toContain('buildDeweyUnavailableReply');
    expect(deweyPanelSource).toContain('isError: true');
  });

  it('surfaces Dewey Kit Coach readiness from the backend status contract', () => {
    expect(deweyPanelSource).toContain("DEWEY_COACH_STATUS_PATH = '/api/local/dewey/coach/status'");
    expect(deweyPanelSource).toContain('fetchDeweyCoachStatus');
    expect(deweyPanelSource).toContain('setInterval(refreshCoachStatus, 15000)');
    expect(deweyPanelSource).toContain('coachLane: null');
    expect(deweyPanelSource).toContain('coachLabel: null');
    expect(deweyPanelSource).toContain('const coachBadgeLabel');
    expect(deweyPanelSource).toContain("coachStatus?.coachLabel || coachBadgeMeta.label");
    expect(deweyPanelSource).toContain('Coach Ready');
    expect(deweyPanelSource).toContain('General Coach');
    expect(deweyPanelSource).toContain('Coach Unavailable');
    expect(deweyPanelSource).toContain('dh-coach-status');
    expect(deweyPanelCss).toContain('.dewey-historian .dh-coach-status.coach-ready');
    expect(deweyPanelCss).toContain('.dewey-historian .dh-coach-status.general-only');
    expect(deweyPanelCss).toContain('.dewey-historian .dh-coach-status.unavailable');
  });

  it('starts the local resolver for lore-gallery turns before unavailable fallback', () => {
    expect(deweyPanelSource).toContain('Start local game resolution before chat so resolver-confirmed ambiguity can ask before a card renders.');
    expect(deweyPanelSource).toMatch(/let mediaResolvePromise = null\s+if \(shouldUseGallery\) \{/);
    expect(deweyPanelSource).not.toMatch(/let mediaResolvePromise = null\s+if \(isMediaIntent\) \{/);
    expect(deweyPanelSource).toContain('const localArchiveReply = llmFirstMediaAuthoritative || resolverClosestMatch ?');
    expect(deweyPanelSource).toContain('const useLocalArchiveReply = Boolean(localArchiveReply) && (Boolean(chatError) || (!cleanReply && archiveCards.length === 0))');
    expect(deweyPanelSource).toContain('const galleryUnavailable = !suppressArchiveCardsForTurn && archiveCards.length === 0 && !localArchiveReply && !resolverMismatchReply && (mediaUnavailable || searchUnavailable)');
    expect(deweyPanelSource).toContain('const localResolverCatalogMiss = Boolean(');

    const localFallbackIndex = deweyPanelSource.indexOf('const localArchiveReply = llmFirstMediaAuthoritative || resolverClosestMatch');
    const unavailableFallbackIndex = deweyPanelSource.indexOf("? buildDeweyUnavailableReply(searchUnavailable ? 'search' : 'media')");
    expect(localFallbackIndex).toBeGreaterThan(-1);
    expect(unavailableFallbackIndex).toBeGreaterThan(localFallbackIndex);
  });

  it('sends displayed media evidence from the resolver into Dewey chat', () => {
    expect(deweyPanelSource).toContain('buildDisplayedMediaEvidence');
    expect(deweyPanelSource).toContain('buildDisplayedMediaEvidence(earlyMediaResolveResult)');
    expect(deweyPanelSource).toContain('verifiedGalleryMediaEvidence || buildDisplayedMediaEvidence(earlyMediaResolveResult)');
    expect(deweyPanelSource).toContain('mediaEvidence: displayedMediaEvidence');
    expect(deweyPanelSource).toContain('media_evidence: mediaEvidence || null');
    expect(deweyMediaUtilsSource).toContain('export function buildDisplayedMediaEvidence');
    expect(deweyMediaUtilsSource).toContain('requested_media_found');
    expect(deweyMediaUtilsSource).toContain('primary_media');
    expect(deweyMediaUtilsSource).toContain('source_tree');
    expect(deweyMediaUtilsSource).toContain('media_only_archive_match');
    expect(deweyMediaUtilsSource).toContain('playable_metadata');
    expect(deweyMediaUtilsSource).toContain('arcade\\s+panel');
  });

  it('sends attached reference photos through Dewey chat and trusts backend verified media', () => {
    expect(deweyPanelSource).toContain('DEWEY_REFERENCE_PHOTO_MAX_BYTES = 6 * 1024 * 1024');
    expect(deweyPanelSource).toContain('Send photo to Dewey');
    expect(deweyPanelSource).toContain('Test: Attach any photo of box art, marquee, or cabinet piece and ask Dewey to find the matching one.');
    expect(deweyPanelSource).toContain('const [pendingReferencePhoto, setPendingReferencePhoto] = useState(null)');
    expect(deweyPanelSource).toContain('readReferencePhotoAsDataUrl');
    expect(deweyPanelSource).toContain('reference_image_base64: referenceImageBase64 || null');
    expect(deweyPanelSource).toContain('referenceImageBase64,');
    expect(deweyPanelSource).toContain('const shouldUseGallery = !hasReferencePhotoForTurn &&');
    expect(deweyPanelSource).toContain('const displayedMediaEvidence = hasReferencePhotoForTurn');
    expect(deweyPanelSource).toContain('verifiedGalleryMediaEvidence || buildDisplayedMediaEvidence(earlyMediaResolveResult)');
    expect(deweyPanelSource).toContain("WHY(REFERENCE-PHOTO-UI-01): reference-photo turns must use backend visual verification, not the text-only resolver.");
    expect(deweyPanelSource).toContain('llmFirstGalleryAvailable && sseGalleryItems.length > 0');
    expect(deweyPanelCss).toContain('.dewey-historian .dh-reference-photo-hint');
    expect(deweyPanelCss).toContain('.dewey-historian .dh-reference-photo-pill.attached');
  });

  it('routes arcade media turns through verified local gallery search before chat', () => {
    expect(deweySearchClientSource).toContain('export function isVerifiedLocalArcadeGalleryResult');
    expect(deweySearchClientSource).toContain("diagnostic?.persona === 'dewey'");
    expect(deweySearchClientSource).toContain("diagnostic?.reason === VERIFIED_ARCADE_GALLERY_REASON");
    expect(deweySearchClientSource).toContain('export function buildVerifiedGalleryMediaEvidence');
    expect(deweySearchClientSource).toContain('gallery_inventory');
    expect(deweySearchClientSource).toContain('export async function scanForRelatedArcadeTitles');
    expect(deweySearchClientSource).toContain("mode: 'related_arcade_titles'");
    expect(deweySearchClientSource).toContain('relatedTitles');
    expect(deweyPanelSource).toContain('const ARCADE_GALLERY_PLATFORM_TITLE_RE');
    expect(deweyPanelSource).toContain('const shouldBypassArcadeGalleryForConsolePlatformTitle = isPlatformTitleRequest');
    expect(deweyPanelSource).toContain('const shouldSearchVerifiedArcadeGallery = shouldUseGallery');
    expect(deweyPanelSource).toContain('!shouldBypassArcadeGalleryForConsolePlatformTitle');
    expect(deweyPanelSource).toContain('Arcade gallery candidate detected, verifying local gallery');
    expect(deweyPanelSource).toContain('searchItems = isVerifiedLocalArcadeGalleryResult(searchResult) && Array.isArray(searchResult.items)');
    expect(deweyPanelSource).toContain("buildArchiveCardsFromItems(searchItems, 'arcade_media_gallery')");
    expect(deweyPanelSource).toContain("logDeweyMediaTiming(turnId, 'verified_arcade_gallery_rendered'");
    expect(deweyPanelSource).toContain('only the explicit local gallery diagnostic is authoritative; every miss/Wright/unavailable result falls back to resolver/chat');
    expect(deweyPanelSource).toContain('verified gallery inventory must guide narration');

    const verifiedSearchIndex = deweyPanelSource.indexOf('let searchPromise = null');
    const chatIndex = deweyPanelSource.indexOf('await streamDeweyChat');
    expect(verifiedSearchIndex).toBeGreaterThan(-1);
    expect(chatIndex).toBeGreaterThan(verifiedSearchIndex);
  });

  it('appends related arcade galleries after the verified primary response renders', () => {
    expect(deweyPanelSource).toContain('scanForRelatedArcadeTitles');
    expect(deweyPanelSource).toContain('appendRelatedArcadeGalleries');
    expect(deweyPanelSource).toContain('appendArchiveCardsToMessage');
    expect(deweyPanelSource).toContain("buildArchiveCardsFromItems(result.items, 'related_arcade_gallery')");
    expect(deweyPanelSource).toContain('title: `Related: ${relatedTitle}`');
    expect(deweyPanelSource).toContain('scanForRelatedArcadeTitles(narrationText, primaryTitle, 2)');
    expect(deweyPanelSource).toContain('verifiedArcadeGalleryAvailable && archiveCards.length > 0 && relatedPrimaryTitle');
    expect(deweyPanelSource).toContain('related galleries are a post-narration delight');

    const addMessageIndex = deweyPanelSource.indexOf("const assistantMessageId = addMessage(formatted, 'dewey', messageOptions)");
    const relatedAppendIndex = deweyPanelSource.indexOf('void appendRelatedArcadeGalleries({');
    expect(addMessageIndex).toBeGreaterThan(-1);
    expect(relatedAppendIndex).toBeGreaterThan(addMessageIndex);
  });

  it('routes platform-version follow-ups through Wright instead of stale arcade gallery media', () => {
    expect(deweySearchClientSource).toContain('export async function searchWrightGrounded');
    expect(deweySearchClientSource).toContain("return searchDeweyGateway(query, { route: 'wright' })");
    expect(deweyPanelSource).toContain('searchWrightGrounded');
    expect(deweyPanelSource).toContain('PLATFORM_SWITCH_FOLLOWUP_RE');
    expect(deweyPanelSource).toContain('PLATFORM_SWITCH_PLATFORM_RE');
    expect(deweyPanelSource).toContain('detectPlatformSwitchFollowUp');
    expect(deweyPanelSource).toContain('buildPlatformSwitchWrightQuery');
    expect(deweyPanelSource).toContain('platform-version follow-ups use grounded Wright search and must not reuse the active arcade carousel');
    expect(deweyPanelSource).toContain('const shouldUseGallery = !hasReferencePhotoForTurn && !isPlatformListRequest && !isUnsafeTextArtworkRequest && !platformSwitchFollowUp');
    expect(deweyPanelSource).toContain('Platform-version follow-up detected, routing Wright grounded search');
    expect(deweyPanelSource).toContain('searchPromise = searchWrightGrounded(wrightSearchQuery)');
    expect(deweyPanelSource).toContain('buildWrightGroundedReply');
    expect(deweyPanelSource).toContain('platformSwitchFollowUp && wrightGroundedReply');
    expect(deweyPanelSource).toContain('(platformSwitchFollowUp && wrightSearchQuery)');
  });

  it('passes missing-media fallback evidence when local arcade media is not authoritative', () => {
    expect(deweyPanelSource).toContain('buildNoMediaFallbackEvidence');
    expect(deweyPanelSource).toContain("media_status: 'not_found'");
    expect(deweyPanelSource).toContain("attempted_title: title");
    expect(deweyPanelSource).toContain("fallbackAction: 'wright_search'");
    expect(deweyPanelSource).toContain("fallbackAction: 'chat_media_fallback'");
    expect(deweyPanelSource).toContain('verifiedGalleryMediaEvidence || buildDisplayedMediaEvidence(earlyMediaResolveResult) || noMediaFallbackEvidence');
  });

  it('does not run the pre-chat artwork resolver for platform game-list requests', () => {
    expect(deweyPanelSource).toContain('isPlatformGameListRequest');
    expect(deweyPanelSource).toContain('const isPlatformListRequest = isPlatformGameListRequest(trimmed)');
    expect(deweyPanelSource).toContain('!isPlatformListRequest && !isUnsafeTextArtworkRequest && !platformSwitchFollowUp && (isArchiveClarificationAnswer || isLoreQuery || isMediaIntent || archiveFollowUpNeedsResolver || isPotentialArchiveRequest || isPlatformTitleRequest || isArchiveDiscussionRequest || isArchiveMetadataRequest)');
    expect(deweyPanelSource).toContain('platform browse/list wording is answered by');
    expect(deweyMediaUtilsSource).toContain('export function isPlatformGameListRequest');
    expect(deweyMediaUtilsSource).toContain('PLATFORM_GAME_LIST_RE');
  });

  it('runs the pre-chat archive resolver for concrete platform plus title requests', () => {
    expect(deweyPanelSource).toContain('isExplicitPlatformTitleRequest');
    expect(deweyPanelSource).toContain('const isPlatformTitleRequest = isExplicitPlatformTitleRequest(trimmed)');
    expect(deweyPanelSource).toContain('isPotentialArchiveRequest || isPlatformTitleRequest');
    expect(deweyPanelSource).toContain('even without a show verb');
    expect(deweyMediaUtilsSource).toContain('Ready to Rumble Sega');
    expect(deweyMediaUtilsSource).toContain('export function isExplicitPlatformTitleRequest');
    expect(deweyMediaUtilsSource).toContain('DEWEY-PLATFORM-TITLE-01');
  });

  it('does not run the pre-chat artwork resolver for unsafe fuzzy text-artwork turns', () => {
    expect(deweyPanelSource).toContain('isUnsafeDeweyTextArtworkRequest');
    expect(deweyPanelSource).toContain('const isUnsafeTextArtworkRequest = isUnsafeDeweyTextArtworkRequest(trimmed)');
    expect(deweyPanelSource).toContain('!isPlatformListRequest && !isUnsafeTextArtworkRequest && !platformSwitchFollowUp && (isArchiveClarificationAnswer || isLoreQuery || isMediaIntent || archiveFollowUpNeedsResolver || isPotentialArchiveRequest || isPlatformTitleRequest || isArchiveDiscussionRequest || isArchiveMetadataRequest)');
    expect(deweyPanelSource).toContain('backend verification or quarantine before the UI renders any archive card');
    expect(deweyMediaUtilsSource).toContain('export function isUnsafeDeweyTextArtworkRequest');
    expect(deweyMediaUtilsSource).toContain('UNSAFE_TEXT_ARTWORK_RE');
    expect(deweyMediaUtilsSource).toContain('INCOMPLETE_PLATFORM_PHRASE_RE');
    expect(deweyMediaUtilsSource).toContain('BARE_SONIC_ONE_RE');
  });

  it('keeps chat streaming failures inside Dewey fallback rendering', () => {
    expect(deweyPanelSource).toMatch(/let chatError = null[\s\S]*try \{[\s\S]*await streamDeweyChat[\s\S]*\} catch \(error\) \{[\s\S]*chatError = error[\s\S]*Chat stream failed/);
    expect(deweyPanelSource).toContain("endpoint: `${getGatewayUrl()}/api/local/dewey/chat`");
    expect(deweyPanelSource).toContain('speechStream.cancel()');
    expect(deweyPanelSource).toContain('this answer uses local LaunchBox archive evidence only');
    expect(deweyPanelSource).toContain('const buildLiveChatUnavailableReply = (resolveResult = null) =>');
    expect(deweyPanelSource).toContain('Live Dewey chat is unavailable right now.');
    expect(deweyPanelSource).toContain('? buildLiveChatUnavailableReply(mediaResolveResult)');
    expect(deweyPanelSource).toContain('resolveResult?.requestedTitleText || resolveResult?.requestedTitle');
    expect(deweyPanelSource).toContain('I could not find ${requestedTitle} in the local LaunchBox archive.');
    expect(deweyPanelSource).toContain('WHY(DEWEY-DISCUSSION-01): discussion turns name a subject; if chat is down, report the local miss instead of blaming context.');
    expect(deweyPanelSource).toContain('const buildLocalArchiveSummary = (notes = \'\') =>');
    expect(deweyPanelSource).toContain('const truncateArchiveText = (value = \'\', maxLength = 240) =>');
    expect(deweyPanelSource).toContain('return truncateArchiveText(firstSentence || cleaned, 220)');
    expect(deweyPanelSource).not.toContain('return truncate(firstSentence || cleaned, 220)');
    expect(deweyPanelSource).toContain('Dewey needs a spoken fallback, not a database dump');
    expect(deweyPanelSource).toContain('const buildLocalArchiveMediaTruthLine = (resolveResult = null) =>');
    expect(deweyPanelSource).toContain('resolveResult?.requestedMediaFound !== false');
    expect(deweyPanelSource).toContain('resolveResult?.localAlternateNote');
    expect(deweyPanelSource).toContain('WHY(DEWEY-MEDIA-TRUTH-01): exact cabinet/marquee misses must not be described as if the requested asset was found.');
    expect(deweyPanelSource).toContain('if (mediaTruthLine) lines.push(mediaTruthLine)');
    expect(deweyPanelSource).toContain('const notes = buildLocalArchiveSummary(game.notes)');
    expect(deweyPanelSource).toContain('I found ${title} in the local LaunchBox archive.');
    expect(deweyPanelSource).toContain('chatError && localResolverCatalogMiss');
  });

  it('answers archive metadata questions from local resolver facts before visual fallbacks', () => {
    expect(deweyPanelSource).toContain('const DEWEY_ARCHIVE_METADATA_RE =');
    expect(deweyPanelSource).toContain('const isDeweyArchiveMetadataRequest =');
    expect(deweyPanelSource).toContain('const isArchiveMetadataRequest = isDeweyArchiveMetadataRequest(trimmed)');
    expect(deweyPanelSource).toContain('WHY(DEWEY-LOCAL-FACT-01): release/platform facts should use local metadata');
    expect(deweyPanelSource).toContain('const buildLocalArchiveMetadataReply = (message = \'\', resolveResult = null, failureState = {}) =>');
    expect(deweyPanelSource).toContain('came out in ${year}');
    expect(deweyPanelSource).toContain('}, { message: trimmed })');
    expect(deweyPanelSource).toContain('isMediaIntent && !isArchiveMetadataRequest');
  });

  it('answers simple greetings locally instead of demanding arcade context', () => {
    expect(deweyPanelSource).toContain("const DEWEY_GREETING_REPLY = \"I'm here.");
    expect(deweyPanelSource).toContain('const DEWEY_GREETING_RE =');
    expect(deweyPanelSource).toContain('const isDeweyGreeting =');
    expect(deweyPanelSource).toContain('if (!hasReferencePhotoForTurn && isDeweyGreeting(trimmed))');
    expect(deweyPanelSource).toContain('WHY(DEWEY-GREETING-01): if live chat is down, a greeting must not fall through to the underspecified-archive fallback.');
    expect(deweyPanelSource).toContain("speakDeweyFallback(DEWEY_GREETING_REPLY, 'greeting_fallback')");
    expect(deweyPanelSource).toContain('addMessage(formatAssistantResponse(DEWEY_GREETING_REPLY), \'dewey\')');
  });

  it('routes discussion-about-title turns through the local archive before chat fallback', () => {
    expect(deweyPanelSource).toContain('const DEWEY_ARCHIVE_DISCUSSION_RE =');
    expect(deweyPanelSource).toContain('const isDeweyArchiveDiscussionRequest =');
    expect(deweyPanelSource).toContain('const isArchiveDiscussionRequest = isDeweyArchiveDiscussionRequest(trimmed)');
    expect(deweyPanelSource).toContain('const isLoreQuery = isArchiveDiscussionRequest || loreKeywords.some');
    expect(deweyPanelSource).toContain('isPotentialArchiveRequest || isPlatformTitleRequest || isArchiveDiscussionRequest');
    expect(deweyPanelSource).toContain('isMediaIntent || archiveFollowUpNeedsResolver || isPlatformTitleRequest || isArchiveDiscussionRequest');
  });

  it('keeps resolver archive subject memory available for follow-up media asks', () => {
    expect(deweyPanelSource).toContain('archiveSubjectRef');
    expect(deweyPanelSource).toContain('const rememberArchiveSubject = useCallback');
    expect(deweyPanelSource).toContain('inline archive cards can disappear while the next "yes/show that" still refers to them');
    expect(deweyPanelSource).toContain('ARCHIVE_AFFIRMATION_FOLLOWUP_RE');
    expect(deweyPanelSource).toContain('yes(?:,?\\s+(?:please|i do|absolutely|sure))?');
    expect(deweyPanelSource).toContain('pendingArchiveMediaFollowUpRef');
    expect(deweyPanelSource).toContain('const archiveFollowUpSubject = pendingArchiveMediaFollowUp || archiveSubjectRef.current');
    expect(deweyPanelSource).toContain('const archiveFollowUpNeedsResolver = archiveAffirmationFollowUp || missingArchiveCardFollowUp');
    expect(deweyPanelSource).toContain('const acceptedArchiveMediaOffer = Boolean(');
    expect(deweyPanelSource).toContain('pendingArchiveMediaFollowUp?.resolveMessage');
    expect(deweyPanelSource).toContain('(acceptedArchiveMediaOffer && pendingArchiveMediaFollowUp?.resolveMessage)');
    expect(deweyPanelSource).toContain('? buildMediaFallbackReply(resolverMessage, mediaResolveResult)');
    expect(deweyPanelSource).toContain('isMissingArchiveCardFollowUp(trimmed, archiveFollowUpSubject)');
    expect(deweyPanelSource).toContain("I don't see the control panel");
    expect(deweyPanelSource).toContain('titleless media follow-up and must reuse the current archive subject');
    expect(deweyPanelSource).toContain('hasAssistantMediaFollowUpQuestion');
    expect(deweyPanelSource).toContain('a new assistant offer must not silently inherit the previous archive card');
    expect(deweyPanelSource).toContain('buildAssistantOfferResolverMessage');
    expect(deweyPanelSource).toContain('resolveMessage: `${hardwareEntity.title} ${suggestedVisualIntent}`.trim()');
    expect(deweyPanelSource).toContain('[title, platform, suggestedVisualIntent].filter(Boolean).join(\' \')');
    expect(deweyPanelSource).toContain('isUsableAssistantOfferResolveResult');
    expect(deweyPanelSource).toContain("logDeweyMediaTiming(turnId, 'assistant_offer_resolver_start'");
    expect(deweyPanelSource).toContain("logDeweyMediaTiming(turnId, 'assistant_offer_resolver_end'");
    expect(deweyPanelSource).toContain('const pendingArchivePromptSubject = buildPendingArchiveFollowUpSubject');
    expect(deweyPanelSource).toContain('resolvedSubject: offeredFollowUpSubject');
    expect(deweyPanelSource).toContain('pendingArchiveMediaFollowUpRef.current = pendingArchivePromptSubject');
    expect(deweyPanelSource).toContain('activeGalleryItem || archiveFollowUpSubject || archiveSubjectRef.current || activeSubjectRef.current');
    expect(deweyPanelSource).toContain('active_visual_intent: requestedVisualIntent || resolverActiveSubject?.visual_intent ||');
    expect(deweyPanelSource).toContain('rememberArchiveSubject(mediaResolveResult.game, suggestedFollowUpVisualIntent || requestedVisualIntent)');
    expect(deweyPanelSource).toContain('rememberArchiveSubject(primary, suggestedFollowUpVisualIntent || requestedVisualIntent)');
    expect(deweyPanelSource).not.toContain('activeSubject: mediaResolveResult?.game || activeSubject');
  });

  it('keeps inline archive card descriptions short enough for cabinet chat', () => {
    expect(deweyPanelSource).toContain('WHY(DEWEY-CARD-LENGTH-01): LaunchBox notes can be thousands');
    expect(deweyPanelSource).toContain("description: truncateArchiveText(primary.description || primary.eraDescription || '', 220)");
    expect(deweyPanelSource).not.toContain("description: primary.description || primary.eraDescription || ''");
  });

  it('renders console bundle support actions without replacing the box-art card face', () => {
    expect(deweyMediaUtilsSource).toContain(';(resolveResult.contextMedia || []).forEach(pushAsset)');
    expect(deweyMediaUtilsSource).toContain(';(resolveResult.manuals || []).forEach(pushAsset)');
    expect(deweyMediaUtilsSource).toContain("kind: isManual ? 'manual' : (isVideo ? 'video' : 'image')");
    expect(deweyPanelSource).toContain('const supportVideo = normalizedItems.find(item => item.kind === \'video\' && item.videoUrl)');
    expect(deweyPanelSource).toContain('const supportManual = normalizedItems.find(item => item.kind === \'manual\' && item.manualUrl)');
    expect(deweyPanelSource).toContain('supportVideoUrl: primary.videoUrl ? \'\' : supportVideo?.videoUrl || \'\'');
    expect(deweyPanelSource).toContain('manualUrl: supportManual?.manualUrl || \'\'');
    expect(deweyPanelSource).toContain('const handleSupportVideoPreview = () =>');
    expect(deweyPanelSource).toContain('WHY(DEWEY-CONSOLE-BUNDLE-01): console cards should keep box art as the face');
    expect(deweyPanelSource).toContain('<a className="dh-inline-archive-action" href={card.manualUrl} target="_blank" rel="noreferrer">');
    expect(deweyPanelCss).toContain('.dewey-historian .dh-inline-archive-actions');
  });

  it('asks one clarification before rendering media for ambiguous archive subjects', () => {
    expect(deweyPanelSource).toContain('buildArchiveClarificationReply');
    expect(deweyPanelSource).toContain('resolveArchiveClarificationChoice');
    expect(deweyPanelSource).toContain('pendingArchiveClarificationRef');
    expect(deweyPanelSource).toContain('POTENTIAL_ARCHIVE_REQUEST_RE');
    expect(deweyPanelSource).toContain('need\\s+to\\s+see');
    expect(deweyPanelSource).toContain('const archiveClarificationChoice = resolveArchiveClarificationChoice(trimmed, pendingArchiveClarificationRef.current)');
    expect(deweyPanelSource).toContain('const resolverMessage = archiveClarificationChoice?.resolveMessage ||');
    expect(deweyPanelSource).toContain('const chatMessage = archiveClarificationChoice?.resolveMessage ||');
    expect(deweyPanelSource).toContain('(acceptedArchiveMediaOffer && pendingArchiveMediaFollowUp?.resolveMessage) ||');
    expect(deweyPanelSource).toContain('const isArchiveClarificationAnswer = Boolean(archiveClarificationChoice)');
    expect(deweyPanelSource).toContain('isArchiveClarificationAnswer || isLoreQuery || isMediaIntent || archiveFollowUpNeedsResolver || isPotentialArchiveRequest');
    expect(deweyPanelSource).toContain('earlyMediaResolveResult?.needsClarification');
    expect(deweyPanelSource).toContain('WHY(DEWEY-ARTWORK-VERIFY-01): only resolver-confirmed ambiguity');
    expect(deweyPanelSource).toContain('should stop a card before backend visual verification runs.');
    expect(deweyPanelSource).toContain('pendingArchiveClarificationRef.current = {');
    expect(deweyPanelSource).toContain("logDeweyMediaTiming(turnId, 'clarification_requested'");
    expect(deweyPanelSource).toContain('message: resolverMessage');
    expect(deweyPanelSource).toContain('message: chatMessage');

    const clarificationIndex = deweyPanelSource.indexOf('if (earlyMediaResolveResult?.needsClarification)');
    const chatIndex = deweyPanelSource.indexOf('await streamDeweyChat');
    const cardsIndex = deweyPanelSource.indexOf('let archiveCards = []');
    expect(clarificationIndex).toBeGreaterThan(-1);
    expect(chatIndex).toBeGreaterThan(clarificationIndex);
    expect(cardsIndex).toBeGreaterThan(chatIndex);
  });

  it('does not pass stale active subjects into broad lore resolver turns', () => {
    expect(deweyPanelSource).toContain("platform: 'Sega Genesis'");
    expect(deweyPanelSource).toContain("'mega drive'");
    expect(deweyPanelSource).toContain("'megadrive'");
    expect(deweyPanelSource).toContain("'sega mega drive'");
    expect(deweyPanelSource).toContain("platform: 'Sega Dreamcast'");
    expect(deweyPanelSource).toContain("'sega dreamcast'");
    expect(deweyPanelSource).toContain("'dreamcast'");
    expect(deweyPanelSource).toContain("'dc'");
    expect(deweyPanelSource).toContain("platform: 'Sega CD'");
    expect(deweyPanelSource).toContain("'sega cd'");
    expect(deweyPanelSource).toContain("'mega cd'");
    expect(deweyPanelSource).toContain("'sega megacd'");
    expect(deweyPanelSource).toContain("platform: 'Sega Saturn'");
    expect(deweyPanelSource).toContain("'sega saturn'");
    expect(deweyPanelSource).toContain("'saturn'");
    expect(deweyPanelSource).toContain('SEGA_SATURN_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain("platform: 'Microsoft Xbox 360'");
    expect(deweyPanelSource).toContain("'microsoft xbox 360'");
    expect(deweyPanelSource).toContain("'xbox360'");
    expect(deweyPanelSource).toContain("'x360'");
    expect(deweyPanelSource).toContain('XBOX360_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain('XBOX360_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain("platform: 'Microsoft Xbox'");
    expect(deweyPanelSource).toContain("'microsoft xbox'");
    expect(deweyPanelSource).toContain("'original xbox'");
    expect(deweyPanelSource).toContain("'xbox classic'");
    expect(deweyPanelSource).toContain('XBOX_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain("platform: 'Sega Game Gear'");
    expect(deweyPanelSource).toContain("'sega game gear'");
    expect(deweyPanelSource).toContain("'game gear'");
    expect(deweyPanelSource).toContain("platform: 'Sega Master System'");
    expect(deweyPanelSource).toContain("'sega master system'");
    expect(deweyPanelSource).toContain("'master system'");
    expect(deweyPanelSource).toContain("'sms'");
    expect(deweyPanelSource).toContain("'sega mark iii'");
    expect(deweyPanelSource).toContain("platform: 'ColecoVision'");
    expect(deweyPanelSource).toContain("'colecovision'");
    expect(deweyPanelSource).toContain("'coleco vision'");
    expect(deweyPanelSource).toContain("platform: 'Mattel Intellivision'");
    expect(deweyPanelSource).toContain("'mattel intellivision'");
    expect(deweyPanelSource).toContain("'intellivision'");
    expect(deweyPanelSource).toContain('MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain('MATTEL_INTELLIVISION_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain("platform: 'WonderSwan'");
    expect(deweyPanelSource).toContain("'bandai wonderswan'");
    expect(deweyPanelSource).toContain("'bandai wonder swan'");
    expect(deweyPanelSource).toContain("'wonderswan'");
    expect(deweyPanelSource).toContain("'wonder swan'");
    expect(deweyPanelSource).toContain("platform: 'WonderSwan Color'");
    expect(deweyPanelSource).toContain("'bandai wonderswan color'");
    expect(deweyPanelSource).toContain("'bandai wonder swan color'");
    expect(deweyPanelSource).toContain("'wonderswan color'");
    expect(deweyPanelSource).toContain("'wsc'");
    expect(deweyPanelSource).toContain("platform: 'Sony Playstation 2'");
    expect(deweyPanelSource).toContain("'sony playstation 2'");
    expect(deweyPanelSource).toContain("'playstation2'");
    expect(deweyPanelSource).toContain("'ps2'");
    expect(deweyPanelSource).toContain("platform: 'Sony Playstation 3'");
    expect(deweyPanelSource).toContain("'sony playstation 3'");
    expect(deweyPanelSource).toContain("'playstation3'");
    expect(deweyPanelSource).toContain("'ps3'");
    expect(deweyPanelSource).toContain("platform: 'Sony PSP Minis'");
    expect(deweyPanelSource).toContain("'sony psp minis'");
    expect(deweyPanelSource).toContain("'playstation minis'");
    expect(deweyPanelSource).toContain('SONY_PSP_MINIS_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain("platform: 'Sony PSP'");
    expect(deweyPanelSource).toContain("'sony psp'");
    expect(deweyPanelSource).toContain("'playstation portable'");
    expect(deweyPanelSource).toContain('SONY_PSP_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain('SONY_PSP_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain("platform: 'Atari 2600'");
    expect(deweyPanelSource).toContain("'atari 2600'");
    expect(deweyPanelSource).toContain("'atari vcs'");
    expect(deweyPanelSource).toContain("platform: 'Atari 7800'");
    expect(deweyPanelSource).toContain("'atari 7800'");
    expect(deweyPanelSource).toContain("platform: 'Atari Jaguar'");
    expect(deweyPanelSource).toContain("'atari jaguar'");
    expect(deweyPanelSource).toContain("'jaguar'");
    expect(deweyPanelSource).toContain('ATARI_JAGUAR_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain("platform: 'Panasonic 3DO'");
    expect(deweyPanelSource).toContain("'panasonic 3do'");
    expect(deweyPanelSource).toContain("'3do'");
    expect(deweyPanelSource).toContain("'3do interactive multiplayer'");
    expect(deweyPanelSource).toContain('PANASONIC_3DO_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain('PANASONIC_3DO_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain("platform: 'Tandy TRS-80 Color Computer'");
    expect(deweyPanelSource).toContain("'tandy trs 80 color computer'");
    expect(deweyPanelSource).toContain("'trs 80 coco'");
    expect(deweyPanelSource).toContain("'radio shack color computer'");
    expect(deweyPanelSource).toContain('TANDY_COCO_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain('TANDY_COCO_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain("platform: 'Atari Lynx'");
    expect(deweyPanelSource).toContain("'atari lynx'");
    expect(deweyPanelSource).toContain("'lynx'");
    expect(deweyPanelSource).toContain("platform: 'Sinclair ZX Spectrum'");
    expect(deweyPanelSource).toContain("'zx spectrum'");
    expect(deweyPanelSource).toContain("'spectrum 128k'");
    expect(deweyPanelSource).toContain("platform: 'Amstrad CPC'");
    expect(deweyPanelSource).toContain("'amstrad cpc'");
    expect(deweyPanelSource).toContain("'cpc6128'");
    expect(deweyPanelSource).toContain("platform: 'Sharp X68000'");
    expect(deweyPanelSource).toContain("'sharp x68000'");
    expect(deweyPanelSource).toContain("'x68k'");
    expect(deweyPanelSource).toContain("platform: 'Microsoft Windows 3.x'");
    expect(deweyPanelSource).toContain("'windows 3.x'");
    expect(deweyPanelSource).toContain("'win3x'");
    expect(deweyPanelSource).toContain('READY_ARCHIVE_PLATFORM_CONTRACTS.map');
    expect(deweyPanelSource).toContain('FUTURE_PINBALL_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain("normalizeSubjectTitleKey(activeSubject.platform) === 'future pinball'");
    expect(deweyPanelSource).toContain('GOG_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain("normalizeSubjectTitleKey(activeSubject.platform) === 'gog com'");
    expect(deweyPanelSource).toContain("platform: 'Microsoft MSX'");
    expect(deweyPanelSource).toContain("'microsoft msx'");
    expect(deweyPanelSource).toContain("'msx1'");
    expect(deweyPanelSource).toContain("platform: 'Microsoft MSX2+'");
    expect(deweyPanelSource).toContain("'microsoft msx 2 plus'");
    expect(deweyPanelSource).toContain("'msx2 plus'");
    expect(deweyPanelSource).toContain("platform: 'Microsoft MSX2'");
    expect(deweyPanelSource).toContain("'microsoft msx 2'");
    expect(deweyPanelSource).toContain("'msx2'");
    expect(deweyPanelSource).toContain("platform: 'Nintendo Game Boy Advance'");
    expect(deweyPanelSource).toContain("'game boy advance'");
    expect(deweyPanelSource).toContain("'gameboy advance'");
    expect(deweyPanelSource).toContain("'gba'");
    expect(deweyPanelSource).toContain("platform: 'Nintendo Game Boy'");
    expect(deweyPanelSource).toContain("'nintendo game boy'");
    expect(deweyPanelSource).toContain("'gameboy'");
    expect(deweyPanelSource).toContain("'gb'");
    expect(deweyPanelSource).toContain("platform: 'Nintendo GameCube'");
    expect(deweyPanelSource).toContain("'nintendo gamecube'");
    expect(deweyPanelSource).toContain("'game cube'");
    expect(deweyPanelSource).toContain("'gcn'");
    expect(deweyPanelSource).toContain("platform: 'Nintendo 64 DD'");
    expect(deweyPanelSource).toContain("'nintendo 64 dd'");
    expect(deweyPanelSource).toContain("'n64dd'");
    expect(deweyPanelSource).toContain("'64dd'");
    expect(deweyPanelSource).toContain("platform: 'Nintendo 64'");
    expect(deweyPanelSource).toContain("'nintendo 64'");
    expect(deweyPanelSource).toContain("'n64'");
    expect(deweyPanelSource).toContain("'n 64'");
    expect(deweyPanelSource).toContain("platform: 'Nintendo DS'");
    expect(deweyPanelSource).toContain("'nintendo ds'");
    expect(deweyPanelSource).toContain("'nds'");
    expect(deweyPanelSource).toContain("'ds'");
    expect(deweyPanelSource).toContain("'nintendo dual screen'");
    expect(deweyPanelSource).toContain("platform: 'Nintendo Switch'");
    expect(deweyPanelSource).toContain("'nintendo switch'");
    expect(deweyPanelSource).toContain("'switch'");
    expect(deweyPanelSource).toContain('NINTENDO_SWITCH_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain('NINTENDO_SWITCH_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain("platform: 'Nintendo Wii'");
    expect(deweyPanelSource).toContain("'nintendo wii'");
    expect(deweyPanelSource).toContain("'wii'");
    expect(deweyPanelSource).toContain("platform: 'Nintendo Wii U'");
    expect(deweyPanelSource).toContain("'nintendo wii u'");
    expect(deweyPanelSource).toContain("'nintendo wiiu'");
    expect(deweyPanelSource).toContain("'wii u'");
    expect(deweyPanelSource).toContain("'wiiu'");
    expect(deweyPanelSource).toContain('WII_U_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain('NINTENDO_WII_U_EXCLUDED_PLATFORM_RE');
    expect(deweyPanelSource).toContain("platform: 'Nintendo WiiWare'");
    expect(deweyPanelSource).toContain("'nintendo wiiware'");
    expect(deweyPanelSource).toContain("'wiiware'");
    expect(deweyPanelSource).toContain("'wii ware'");
    expect(deweyPanelSource).toContain("platform: 'Nintendo Wii U Ware'");
    expect(deweyPanelSource).toContain("'nintendo wii u ware'");
    expect(deweyPanelSource).toContain("'wii u ware'");
    expect(deweyPanelSource).toContain("'wiiuware'");
    expect(deweyPanelSource).toContain('WII_U_WARE_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain("platform: 'Nintendo Wii U VC'");
    expect(deweyPanelSource).toContain("'nintendo wii u vc'");
    expect(deweyPanelSource).toContain("'wii u virtual console'");
    expect(deweyPanelSource).toContain('WII_U_VC_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain('nintendo\\s+wii\\s*u\\s*(?:vc|virtual\\s+console)');
    expect(deweyPanelSource).toContain("platform: 'Nintendo Game Boy Color'");
    expect(deweyPanelSource).toContain("'nintendo game boy color'");
    expect(deweyPanelSource).toContain("'gameboy color'");
    expect(deweyPanelSource).toContain("'gbc'");
    expect(deweyPanelSource).toContain("platform: 'NEC TurboGrafx-16'");
    expect(deweyPanelSource).toContain("'nec turbografx 16'");
    expect(deweyPanelSource).toContain("'tg16'");
    expect(deweyPanelSource).toContain("'pc engine'");
    expect(deweyPanelSource).toContain("platform: 'NEC TurboGrafx-CD'");
    expect(deweyPanelSource).toContain("'pc engine cd'");
    expect(deweyPanelSource).toContain("'turboduo'");
    expect(deweyPanelSource).toContain("'super cd rom2'");
    expect(deweyPanelSource).toContain('sega\\s+genesis|genesis|sega\\s+mega\\s+drive|mega\\s*drive');
    expect(deweyPanelSource).toContain('sega\\s+dreamcast|dreamcast|dc');
    expect(deweyPanelSource).toContain('sega\\s*[-]?\\s*cd|segacd|mega\\s*[-]?\\s*cd');
    expect(deweyPanelSource).toContain('sega\\s+master\\s+system|master\\s+system|sms');
    expect(deweyPanelSource).toContain('colecovision|coleco\\s+vision');
    expect(deweyPanelSource).toContain('MATTEL_INTELLIVISION_PLATFORM_CONTEXT_RE');
    expect(deweyPanelSource).toContain('bandai\\s+wonderswan\\s+color|bandai\\s+wonder\\s+swan\\s+color');
    expect(deweyPanelSource).toContain('bandai\\s+wonderswan|bandai\\s+wonder\\s+swan|wonderswan|wonder\\s+swan');
    expect(deweyPanelSource).toContain('sony\\s+playstation\\s+2|sony\\s+playstation2|playstation\\s+2|playstation2|ps2');
    expect(deweyPanelSource).toContain('sony\\s+playstation\\s+3|sony\\s+playstation3|playstation\\s+3|playstation3|ps3');
    expect(deweyPanelSource).toContain('atari\\s+2600|2600|atari\\s+vcs');
    expect(deweyPanelSource).toContain('atari\\s+7800|7800');
    expect(deweyPanelSource).toContain('atari\\s+lynx|lynx');
    expect(deweyPanelSource).toContain('sinclair\\s+zx\\s+spectrum|zx\\s+spectrum');
    expect(deweyPanelSource).toContain('amstrad\\s+cpc');
    expect(deweyPanelSource).toContain('sony\\s+playstation|playstation|ps1|psx|ps\\s+one|psone');
    expect(deweyPanelSource).toContain('nintendo\\s+game\\s*cube|game\\s*cube|gamecube|gcn');
    expect(deweyPanelSource).toContain('nintendo\\s+64\\s*(?:dd|disk\\s*drive)|n64\\s*(?:dd|disk\\s*drive)|64\\s*dd');
    expect(deweyPanelSource).toContain('nintendo\\s+64|n\\s*64');
    expect(deweyPanelSource).toContain('nintendo\\s+ds|nintendo\\s+dual\\s+screen|nds|ds');
    expect(deweyPanelSource).toContain('game\\s+boy\\s+color|gbc');
    expect(deweyPanelSource).toContain('nintendo\\s+wii\\s*u\\s*ware');
    expect(deweyPanelSource).toContain('wii\\s*u\\s*(?:vc|virtual\\s+console)');
    expect(deweyPanelSource).toContain('nec\\s+turbografx\\s*[-]?\\s*16');
    expect(deweyPanelSource).toContain('tg\\s*[-]?\\s*16|pc\\s+engine');
    expect(deweyPanelSource).toContain('turbografx\\s*[-]?\\s*cd');
    expect(deweyPanelSource).toContain('pce\\s*[-]?\\s*cd');
    expect(deweyPanelSource).toContain('tandy\\s+trs[-\\s]*80\\s+color\\s+computer');
    expect(deweyPanelSource).toContain('trs[-\\s]*80\\s+coco');
    expect(deweyMediaUtilsSource).toContain("'sega genesis'");
    expect(deweyMediaUtilsSource).toContain("'sega mega drive'");
    expect(deweyMediaUtilsSource).toContain("'sega dreamcast'");
    expect(deweyMediaUtilsSource).toContain("'dreamcast'");
    expect(deweyMediaUtilsSource).toContain("'dc'");
    expect(deweyMediaUtilsSource).toContain("'sega saturn'");
    expect(deweyMediaUtilsSource).toContain("'saturn'");
    expect(deweyMediaUtilsSource).toContain('SEGA_SATURN_EXCLUDED_PLATFORM_RE');
    expect(deweyMediaUtilsSource).toContain("platformKey === 'sega saturn'");
    expect(deweyMediaUtilsSource).toContain("'microsoft xbox 360'");
    expect(deweyMediaUtilsSource).toContain("'xbox360'");
    expect(deweyMediaUtilsSource).toContain("'x360'");
    expect(deweyMediaUtilsSource).toContain('XBOX360_EXCLUDED_PLATFORM_RE');
    expect(deweyMediaUtilsSource).toContain("platformKey === 'microsoft xbox 360'");
    expect(deweyMediaUtilsSource).toContain("'microsoft xbox'");
    expect(deweyMediaUtilsSource).toContain("'original xbox'");
    expect(deweyMediaUtilsSource).toContain("'xbox classic'");
    expect(deweyMediaUtilsSource).toContain('XBOX_EXCLUDED_PLATFORM_RE');
    expect(deweyMediaUtilsSource).toContain("platformKey === 'microsoft xbox'");
    expect(deweyMediaUtilsSource).toContain("'tandy trs 80 color computer'");
    expect(deweyMediaUtilsSource).toContain("'trs 80 coco'");
    expect(deweyMediaUtilsSource).toContain("'radio shack color computer'");
    expect(deweyMediaUtilsSource).toContain('TANDY_COCO_EXCLUDED_PLATFORM_RE');
    expect(deweyMediaUtilsSource).toContain("platformKey === 'tandy trs 80 color computer'");
    expect(deweyMediaUtilsSource).toContain("'colecovision'");
    expect(deweyMediaUtilsSource).toContain("'coleco vision'");
    expect(deweyMediaUtilsSource).toContain("'mattel intellivision'");
    expect(deweyMediaUtilsSource).toContain("'intellivision'");
    expect(deweyMediaUtilsSource).toContain('MATTEL_INTELLIVISION_EXCLUDED_PLATFORM_RE');
    expect(deweyMediaUtilsSource).toContain("platformKey === 'mattel intellivision'");
    expect(deweyMediaUtilsSource).toContain("'bandai wonderswan'");
    expect(deweyMediaUtilsSource).toContain("'bandai wonder swan'");
    expect(deweyMediaUtilsSource).toContain("'wonderswan'");
    expect(deweyMediaUtilsSource).toContain("'wonder swan'");
    expect(deweyMediaUtilsSource).toContain("'bandai wonderswan color'");
    expect(deweyMediaUtilsSource).toContain("'bandai wonder swan color'");
    expect(deweyMediaUtilsSource).toContain("'wonderswan color'");
    expect(deweyMediaUtilsSource).toContain("'wsc'");
    expect(deweyMediaUtilsSource).toContain("'nintendo 64 dd'");
    expect(deweyMediaUtilsSource).toContain("'n64dd'");
    expect(deweyMediaUtilsSource).toContain("'64dd'");
    expect(deweyMediaUtilsSource).toContain("'sony playstation 2'");
    expect(deweyMediaUtilsSource).toContain("'playstation2'");
    expect(deweyMediaUtilsSource).toContain("'ps2'");
    expect(deweyMediaUtilsSource).toContain("'sony playstation 3'");
    expect(deweyMediaUtilsSource).toContain("'playstation3'");
    expect(deweyMediaUtilsSource).toContain("'ps3'");
    expect(deweyMediaUtilsSource).toContain("'sony playstation'");
    expect(deweyMediaUtilsSource).toContain("'psx'");
    expect(deweyMediaUtilsSource).toContain("'ps one'");
    expect(deweyMediaUtilsSource).toContain("'atari 2600'");
    expect(deweyMediaUtilsSource).toContain("'atari vcs'");
    expect(deweyMediaUtilsSource).toContain("'atari 7800'");
    expect(deweyMediaUtilsSource).toContain("'atari lynx'");
    expect(deweyMediaUtilsSource).toContain("'lynx'");
    expect(deweyMediaUtilsSource).toContain("'sinclair zx spectrum'");
    expect(deweyMediaUtilsSource).toContain("'zx spectrum'");
    expect(deweyMediaUtilsSource).toContain("'spectrum 128k'");
    expect(deweyMediaUtilsSource).toContain("'amstrad cpc'");
    expect(deweyMediaUtilsSource).toContain("'cpc6128'");
    expect(deweyMediaUtilsSource).toContain("'nintendo game boy advance'");
    expect(deweyMediaUtilsSource).toContain("'gameboy advance'");
    expect(deweyMediaUtilsSource).toContain("'nintendo game boy color'");
    expect(deweyMediaUtilsSource).toContain("'gameboy color'");
    expect(deweyMediaUtilsSource).toContain("'gbc'");
    expect(deweyMediaUtilsSource).toContain("'nintendo wii u ware'");
    expect(deweyMediaUtilsSource).toContain("'wii u ware'");
    expect(deweyMediaUtilsSource).toContain("'wiiuware'");
    expect(deweyMediaUtilsSource).toContain("'nintendo wii u vc'");
    expect(deweyMediaUtilsSource).toContain("'wii u vc'");
    expect(deweyMediaUtilsSource).toContain("'wii u virtual console'");
    expect(deweyMediaUtilsSource).toContain("'nintendo game boy'");
    expect(deweyMediaUtilsSource).toContain("'gameboy'");
    expect(deweyMediaUtilsSource).toContain("'nintendo gamecube'");
    expect(deweyMediaUtilsSource).toContain("'game cube'");
    expect(deweyMediaUtilsSource).toContain("'gcn'");
    expect(deweyMediaUtilsSource).toContain("'nec turbografx 16'");
    expect(deweyMediaUtilsSource).toContain("'turbografx'");
    expect(deweyMediaUtilsSource).toContain("'tg16'");
    expect(deweyMediaUtilsSource).toContain("'pc engine'");
    expect(deweyPanelSource).toContain('shouldReuseActiveSubjectForResolver');
    expect(deweyPanelSource).toContain('broad lore turns can change answer subjects; only titleless visual follow-ups may inherit old media context');
    expect(deweyPanelSource).toContain('const priorSubjectForPlatformCarry = toActiveSubject(');
    expect(deweyPanelSource).toContain('const activePlatformSubject = activeSubject || priorSubjectForPlatformCarry');
    expect(deweyPanelSource).toContain('const resolverActiveSubject = shouldReuseActiveSubject ? activeSubject : null');
    expect(deweyPanelSource).toContain('shouldCarryActiveConsolePlatformForResolver');
    expect(deweyPanelSource).toContain('const resolverActivePlatform = resolverActiveSubject?.platform || (shouldCarryActiveConsolePlatform ? activePlatformSubject?.platform ||');
    expect(deweyPanelSource).toContain("active_title: resolverActiveSubject?.title || ''");
    expect(deweyPanelSource).toContain('active_platform: resolverActivePlatform');
    expect(deweyPanelSource).not.toContain("active_title: activeSubject?.title || ''");
    expect(deweyPanelSource).toContain('ACTIVE_SUBJECT_VISUAL_FOLLOWUP_RE');
    expect(deweyPanelSource).toContain('ACTIVE_SUBJECT_PRONOUN_VISUAL_RE');
  });

  it('clears sticky archive subjects when the user names a different game title', () => {
    expect(deweyPanelSource).toContain('messageMentionsDifferentGameThan');
    expect(deweyPanelSource).toContain('extractMessageGameTitles');
    expect(deweyPanelSource).toContain('clear stale refs before resolver seeding so Tron cannot inherit Star Wars media');
    expect(deweyPanelSource).toContain('a new game name in the turn must not resurrect the previous resolver subject');
    expect(deweyPanelSource).toContain('archive and active subjects must clear together or gallery cards keep the old game');
    expect(deweyPanelSource).toContain('const stickyGalleryItem = showGallery && galleryItems[0]?.title ? galleryItems[0] : null');
    expect(deweyPanelSource).toContain('pole position');
    expect(deweyPanelSource).toContain('ridge racer');
    expect(deweyPanelSource).toContain('crazy taxi');
    expect(deweyPanelSource).toContain('primal rage');
    expect(deweyPanelSource).toContain('GARBAGE_SUBJECT_TITLES');
    expect(deweyPanelSource).toContain('isGarbageSubjectTitle');
    expect(deweyPanelSource).toContain('media types, not game titles');
  });

  it('reconciles the answer subject before rendering archive cards', () => {
    expect(deweyPanelSource).toContain('shouldReconcileAnswerSubjectFromReply');
    expect(deweyPanelSource).toContain('STT can garble a media ask while Dewey\'s prose names the corrected title');
    expect(deweyPanelSource).toContain('const answerResolverMessage = isMediaIntent && requestedVisualIntent');
    expect(deweyPanelSource).toContain("`${cleanReply} ${requestedVisualIntent}`");
    expect(deweyPanelSource).toContain('const answerResolveResult = await resolveGameMedia({ message: answerResolverMessage })');
    expect(deweyPanelSource).not.toContain('!shouldUseGallery || isMediaIntent || archiveAffirmationFollowUp');
    expect(deweyPanelSource).toContain('answerSubjectReconciled = true');
    expect(deweyPanelSource).toContain('resolverGalleryRequest = cleanReply');
    expect(deweyPanelSource).toContain('buildGalleryItemsFromResolveResult(mediaResolveResult, resolverGalleryRequest)');

    const cleanReplyIndex = deweyPanelSource.indexOf('const { text: cleanReply, media } = parseMediaPayload(rawReply)');
    const answerResolverIndex = deweyPanelSource.indexOf('const answerResolveResult = await resolveGameMedia({ message: answerResolverMessage })');
    const archiveCardsIndex = deweyPanelSource.indexOf('let archiveCards = []');
    expect(cleanReplyIndex).toBeGreaterThan(-1);
    expect(answerResolverIndex).toBeGreaterThan(cleanReplyIndex);
    expect(archiveCardsIndex).toBeGreaterThan(answerResolverIndex);
  });

  it('suppresses stale archive cards when answer-subject reconciliation cannot verify a card', () => {
    expect(deweyPanelSource).toContain('let suppressArchiveCardsForTurn = false');
    expect(deweyPanelSource).toContain('suppressArchiveCardsForTurn = true');
    expect(deweyPanelSource).toContain('clearActiveSubject()');
    expect(deweyPanelSource).toContain('!suppressArchiveCardsForTurn && shouldUseGallery && gallerySource.length > 0');
    expect(deweyPanelSource).toContain('!suppressArchiveCardsForTurn && shouldUseGallery && sseGalleryItems.length > 0');
    expect(deweyPanelSource).toContain('const carouselItems = suppressArchiveCardsForTurn ? []');
    expect(deweyPanelSource).toContain("must not silently attach the previous turn's card");
  });

  it('blocks closest-match resolver cards from rendering as exact archive answers', () => {
    expect(deweyPanelSource).toContain('isResolverClosestMatch');
    expect(deweyPanelSource).toContain('buildResolverMismatchReply');
    expect(deweyPanelSource).toContain('const resolverClosestMatch = isResolverClosestMatch(mediaResolveResult)');
    expect(deweyPanelSource).toContain('const resolvedGalleryItems = (!resolverBackedConsoleContractBundle && (llmFirstMediaAuthoritative || resolverClosestMatch || suppressArchiveCardsForTurn)) ? [] : buildGalleryItemsFromResolveResult(mediaResolveResult, resolverGalleryRequest)');
    expect(deweyPanelSource).toContain('const localArchiveReply = llmFirstMediaAuthoritative || resolverClosestMatch ?');
    expect(deweyPanelSource).toContain('!resolverMismatchReply && (mediaUnavailable || searchUnavailable)');
  });

  it('prefers resolver-backed console contract cards over search and SSE galleries', () => {
    expect(deweyPanelSource).toContain('const resolverBackedConsoleContractBundle = Boolean(');
    expect(deweyPanelSource).toContain("consoleContractForPlatform(mediaResolveResult?.game?.platform || '')");
    expect(deweyPanelSource).toContain('const llmFirstGalleryAvailable = Boolean(llmFirstMediaAuthoritative && !resolverBackedConsoleContractBundle)');
    expect(deweyPanelSource).toContain('if (!resolverBackedConsoleContractBundle && verifiedArcadeGalleryAvailable && gallerySource.length > 0)');
  });

  it('renders a visible web source tag on web-sourced archive cards', () => {
    expect(deweyPanelSource).toContain('sourceLabel');
    expect(deweyPanelSource).toContain('from the web');
    expect(deweyPanelSource).toContain('dh-inline-archive-source-tag');
  });

  it('paints the overlay boot frame before first interactive reveal', () => {
    expect(deweyElectronMainSource).toContain('backgroundThrottling: false');
    expect(deweyElectronMainSource).toContain('aa:overlay-revealed');
    expect(deweyElectronMainSource).toContain('aa:overlay-hidden');
    expect(deweyElectronMainSource).toContain('revealWindowMs');
    expect(deweyPanelSource).toContain('overlayBootFrameVisible');
    expect(deweyPanelSource).toContain('aa:overlay-revealed');
    expect(deweyPanelSource).toContain('ARCHIVE SPINNING UP...');
    expect(deweyPanelCss).toContain('dh-overlay-boot-frame');
  });

  it('seeds overlay subjects from runtime state only through the existing reveal path', () => {
    expect(deweyPanelSource).toContain('fetchOverlayRuntimeState');
    expect(deweyPanelSource).toContain('seedOverlaySubjectFromRuntimeState');
    expect(deweyPanelSource).toContain("window.addEventListener('aa:overlay-revealed'");
    expect(deweyPanelSource).toContain('rememberActiveSubject');
  });

  it('registers SUMMON-2 backslash shortcuts with runtime self-check logging', () => {
    expect(deweyElectronMainSource).toContain("const DEWEY_SUMMON_ACCELERATOR = '\\\\';");
    expect(deweyElectronMainSource).toContain("const DEWEY_QUIT_ACCELERATOR = 'Ctrl+\\\\';");
    expect(deweyElectronMainSource).toContain('globalShortcut.isRegistered(accelerator)');
    expect(deweyElectronMainSource).toContain('Backend-WS hotkey path remains available');
    expect(deweyElectronMainSource).toContain('Ctrl+\\\\ to quit');
    expect(deweyElectronMainSource).not.toContain("globalShortcut.register('F9'");
    expect(deweyElectronMainSource).not.toContain('Shift+F9');
    expect(deweyElectronMainSource).not.toContain('Shift+\\\\');
  });

  it('arms and disarms overlay voice capture from summon visibility events only in overlay mode', () => {
    expect(deweyPanelSource).toContain("from './deweyOverlayVoiceArm'");
    expect(deweyPanelSource).toContain('shouldArmOverlayVoiceOnReveal');
    expect(deweyPanelSource).toContain('shouldDisarmOverlayVoiceOnHide');
    expect(deweyPanelSource).toContain('overlayVoiceAutoArmActiveRef');
    expect(deweyPanelSource).toContain("window.addEventListener('aa:overlay-revealed'");
    expect(deweyPanelSource).toContain("window.addEventListener('aa:overlay-hidden'");
    expect(deweyPanelSource).toContain('if (!isOverlayMode || typeof window');
    expect(deweyPanelSource).toContain('SUMMON-2 R4 overlay voice auto-arm failed');
    expect(deweyPanelSource).toContain('SUMMON-2 R4 overlay voice disarm failed');
  });

  it('maps Sam handoff chips to the live Scorekeeper panel route', () => {
    expect(deweyPanelSource).toContain("sam: { id: 'scorekeeper', label: 'Scorekeeper Sam' }");
    expect(deweyPanelSource).toContain("'scorekeeper'");
    expect(deweyPanelSource).toContain('ASSISTANTS_AGENT_ALLOWLIST');
  });

  it('renders normal streamed spoken text instead of post-hoc resolver fallback copy', () => {
    expect(deweyPanelSource).toContain('const spokenTextParts = []');
    expect(deweyPanelSource).toContain('spokenTextParts.push(chunk)');
    expect(deweyPanelSource).toContain('const spokenDisplayText = spokenTextParts.join');
    expect(deweyPanelSource).toContain('buildDeweyDisplayText');
    expect(deweyPanelSource).toContain('chat text must');
    expect(deweyPanelSource).toContain('mirror what Dewey already spoke');
    expect(deweyPanelSource).not.toContain('galleryUnavailable || resolverMismatchReply ? fallbackReply : (cleanReply || fallbackReply)');
  });

  it('defers streamed TTS when the resolver has already verified local archive media', () => {
    expect(deweyPanelSource).toContain('const shouldDeferSpeechForResolverGallery = Boolean(');
    expect(deweyPanelSource).toContain('(verifiedArcadeGalleryAvailable && searchItems.length > 0)');
    expect(deweyPanelSource).toContain('earlyMediaResolveResult?.found');
    expect(deweyPanelSource).toContain('!isResolverClosestMatch(earlyMediaResolveResult)');
    expect(deweyPanelSource).toContain('if (shouldDeferSpeechForResolverGallery) return');
    expect(deweyPanelSource).toContain('Resolver-confirmed gallery turns defer');
    expect(deweyPanelSource).toContain('cannot say artwork is unavailable while a');
  });

  it('speaks resolver fallback replies when no streamed TTS chunks were produced', () => {
    expect(deweyPanelSource).toContain('createSpeechStream, stopSpeaking, isSpeaking, speak');
    expect(deweyPanelSource).toContain('buildDeweyVoiceFailureNotice');
    expect(deweyPanelSource).toContain('const speakDeweyFallback = useCallback');
    expect(deweyPanelSource).toContain('DEWEY-VOICE-FALLBACK-01');
    expect(deweyPanelSource).toContain('DEWEY-VOICE-FAIL-LOUD-01');
    expect(deweyPanelSource).toContain("speakDeweyFallback(clarificationReply, 'resolver_clarification')");
    expect(deweyPanelSource).toContain('if (!spokenDisplayText)');
    expect(deweyPanelSource).toContain('allowRapidRepeat: true');
    expect(deweyPanelSource).toContain('addSystemMessage(buildDeweyVoiceFailureNotice(err))');
    expect(deweyPanelSource).toContain('The text reply is still shown.');
    expect(deweyPanelSource).toContain("'resolver_gallery_reply'");
    expect(deweyPanelSource).toContain("'local_archive_reply'");
  });

  it('lets LLM-first backend media outrank the pre-chat resolver card', () => {
    expect(deweyPanelSource).toContain('parsed.llm_media_request');
    expect(deweyPanelSource).toContain('llmFirstMediaAuthoritative');
    expect(deweyPanelSource).toContain('const llmMediaHasGallery = galleryMedia.length > 0 || galleryImages.length > 0');
    expect(deweyPanelSource).toContain('const llmFirstMediaAuthoritative = Boolean(llmMediaRequest && llmMediaHasGallery)');
    expect(deweyPanelSource).toContain('const llmMediaMissed = Boolean(llmMediaRequest && !llmMediaHasGallery)');
    expect(deweyPanelSource).toContain('an LLM media miss must not hide a deterministic');
    expect(deweyPanelSource).toContain("buildArchiveCardsFromItems(sseGalleryItems, 'dewey_chat_llm_media')");
    expect(deweyPanelSource).toContain("llmMediaStatus === 'miss'");
    expect(deweyPanelSource).toContain('llmFirstMediaAuthoritative || resolverClosestMatch ?');
    expect(deweyPanelSource).toContain('const preferResolverGalleryReply = Boolean(');
    expect(deweyPanelSource).toContain('llmMediaMissed &&');
    expect(deweyPanelSource).toContain('mediaResolveResult?.requestedMediaFound !== false');
  });

  it('recognizes console hardware follow-ups as active-subject media asks', () => {
    expect(deweyPanelSource).toContain('console|system|controller|gamepad|control\\s+pad|accessor');
    expect(deweyMediaUtilsSource).toContain('CONSOLE_RE');
    expect(deweyMediaUtilsSource).toContain('CONTROLLER_RE');
    expect(deweyMediaUtilsSource).toContain('ACCESSORIES_RE');
    expect(deweyMediaUtilsSource).toContain('BOX_RE');
    expect(deweyMediaUtilsSource).toContain("return 'console photo'");
    expect(deweyMediaUtilsSource).toContain("return 'controller'");
    expect(deweyMediaUtilsSource).toContain("return 'accessories'");
    expect(deweyMediaUtilsSource).toContain("return 'box art'");
  });
});
