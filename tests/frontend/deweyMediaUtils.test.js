import { describe, expect, it } from '@jest/globals';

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
  resolveArchiveClarificationChoice
} from '../../frontend/src/panels/dewey/deweyMediaUtils.js';

describe('Dewey media intent helpers', () => {
  it('detects plain Robotron cabinet picture requests', () => {
    const message = 'Can you show me pictures of a Robotron cabinet?';

    expect(isDeweyMediaIntent(message)).toBe(true);
    expect(inferDeweyVisualIntent(message)).toBe('cabinet');
  });

  it('does not treat normal historian text as media intent', () => {
    expect(isDeweyMediaIntent('Tell me about Robotron')).toBe(false);
  });

  it('treats broad picture asks as visual overview, not exact gameplay', () => {
    const message = 'Show me pictures of Pac-Man.';

    expect(isDeweyMediaIntent(message)).toBe(true);
    expect(inferDeweyVisualIntent(message)).toBe('visual overview');
  });

  it('keeps PSP and Minis visual asks on the media route', () => {
    expect(isDeweyMediaIntent('Show me PSP Tekken 6 box art')).toBe(true);
    expect(isDeweyMediaIntent('Show me History Ice Road Truckers PlayStation Minis box art')).toBe(true);
    expect(inferDeweyVisualIntent('Show me Sony PSP console')).toBe('console photo');
  });

  it('keeps Future Pinball visual asks on the media route without claiming generic pinball', () => {
    expect(isDeweyMediaIntent('Show me Black Pyramid Future Pinball box art')).toBe(true);
    expect(isDeweyMediaIntent('Show me Bad Cats FuturePinball video')).toBe(true);
    expect(isPlatformGameListRequest('Show me Future Pinball games')).toBe(true);
    expect(isPlatformGameListRequest('Show me FuturePinball titles')).toBe(true);
    expect(isPlatformGameListRequest('Show me Pinball FX games')).toBe(false);
    expect(isPlatformGameListRequest('Show me pinball games')).toBe(false);
  });

  it('keeps GOG.com visual asks scoped while adjacent PC buckets remain routable', () => {
    expect(isDeweyMediaIntent('Show me Baldurs Gate GOG.com box art')).toBe(true);
    expect(isDeweyMediaIntent('Show me Arcanum GOG gameplay screenshot')).toBe(true);
    expect(isDeweyMediaIntent('Show me Beneath a Steel Sky Good Old Games logo')).toBe(true);
    expect(isPlatformGameListRequest('Show me GOG.com games')).toBe(true);
    expect(isPlatformGameListRequest('Show me GOG titles')).toBe(true);
    expect(isPlatformGameListRequest('Show me Good Old Games library')).toBe(true);
    expect(isPlatformGameListRequest('Show me GOG Galaxy games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Windows games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PC Games')).toBe(true);
    expect(isPlatformGameListRequest('Show me DOS Box games')).toBe(true);
  });

  it('keeps OpenBOR visual and list asks scoped without claiming bare genre wording', () => {
    expect(isDeweyMediaIntent('Show me A Tale of Vengeance OpenBOR video')).toBe(true);
    expect(isDeweyMediaIntent('Show me Battle Toads OpenBOR logo')).toBe(true);
    expect(isExplicitPlatformTitleRequest('A Tale of Vengeance OpenBOR')).toBe(true);
    expect(isPlatformGameListRequest('Show me OpenBOR games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Open BOR titles')).toBe(true);
    expect(isPlatformGameListRequest('Show me BOR games')).toBe(false);
    expect(isPlatformGameListRequest('Show me beat em up games')).toBe(false);
    expect(isPlatformGameListRequest('Show me OpenBOR launcher')).toBe(false);
  });

  it('keeps Big Fish Games visual and list asks scoped without claiming fish or genre wording', () => {
    expect(isDeweyMediaIntent('Show me Abyss - The Wraiths of Eden Big Fish Games logo')).toBe(true);
    expect(isDeweyMediaIntent('Show me Aloha Solitaire BigFishGames logo')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Abyss - The Wraiths of Eden Big Fish Games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Big Fish Games')).toBe(true);
    expect(isPlatformGameListRequest('Show me BigFishGames titles')).toBe(true);
    expect(isDeweyMediaIntent('Show me Big Fish Games')).toBe(false);
    expect(isPlatformGameListRequest('Show me fish games')).toBe(false);
    expect(isPlatformGameListRequest('Show me fishing games')).toBe(false);
    expect(isPlatformGameListRequest('Show me hidden object games')).toBe(false);
    expect(isPlatformGameListRequest('Show me casual games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Big Fish Games store')).toBe(false);
  });

  it('keeps platform game-list requests out of the artwork resolver intent', () => {
    expect(isPlatformGameListRequest('Show me Sega Genesis games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Mega Drive games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Dreamcast games')).toBe(true);
    expect(isPlatformGameListRequest('Show me DC games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Sega CD games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Mega CD games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Sega Saturn games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Saturn games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Atari Jaguar games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Jaguar games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Panasonic 3DO games')).toBe(true);
    expect(isPlatformGameListRequest('Show me 3DO games')).toBe(true);
    expect(isPlatformGameListRequest('Show me 3DO Interactive Multiplayer games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Tandy TRS-80 Color Computer games')).toBe(true);
    expect(isPlatformGameListRequest('Show me TRS-80 CoCo games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Tandy Color Computer games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Radio Shack Color Computer games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Xbox 360 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Microsoft Xbox 360 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me X360 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Xbox games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Microsoft Xbox games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Original Xbox games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Sega Master System games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Master System games')).toBe(true);
    expect(isPlatformGameListRequest('Show me SMS games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Sega Mark III games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Sega Game Gear games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Game Gear games')).toBe(true);
    expect(isPlatformGameListRequest('Show me ColecoVision games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Coleco Vision games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Intellivision games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Mattel Intellivision games')).toBe(true);
    expect(isPlatformGameListRequest('Show me WonderSwan games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Wonder Swan games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Bandai WonderSwan games')).toBe(true);
    expect(isPlatformGameListRequest('Show me WonderSwan Color games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Wonder Swan Color games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Bandai WonderSwan Color games')).toBe(true);
    expect(isPlatformGameListRequest('Show me WSC games')).toBe(true);
    expect(isPlatformGameListRequest('Show me GBA games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Game Boy Advance games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Game Boy games')).toBe(true);
    expect(isPlatformGameListRequest('Show me GB games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Atari 2600 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Atari 7800 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Atari Lynx games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Atari ST games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Apple II games')).toBe(true);
    expect(isPlatformGameListRequest('Show me ZX Spectrum games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Spectrum games')).toBe(true);
    expect(isPlatformGameListRequest('Show me ZX Spectrum 128K games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Amstrad CPC games')).toBe(true);
    expect(isPlatformGameListRequest('Show me CPC games')).toBe(true);
    expect(isPlatformGameListRequest('Show me CPC6128 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Sharp X68000 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me X68000 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me X68K games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Windows 3.x games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Win3x games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Windows 3.1 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me MSX games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Microsoft MSX games')).toBe(true);
    expect(isPlatformGameListRequest('Show me MSX2 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Microsoft MSX2 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me MSX2+ games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Microsoft MSX2 Plus games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Lynx games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PS2 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PlayStation 2 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PS3 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PlayStation 3 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PSP games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PlayStation Portable games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PSP Minis games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PlayStation Minis games')).toBe(true);
    expect(isPlatformGameListRequest('Show me GameCube games')).toBe(true);
    expect(isPlatformGameListRequest('Show me GCN games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo 64 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me N64 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo 64 DD games')).toBe(true);
    expect(isPlatformGameListRequest('Show me N64DD games')).toBe(true);
    expect(isPlatformGameListRequest('Show me 64DD games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo DS games')).toBe(true);
    expect(isPlatformGameListRequest('Show me NDS games')).toBe(true);
    expect(isPlatformGameListRequest('Show me DS games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo Switch games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Switch games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo Wii games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Wii games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo Wii U games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Wii U games')).toBe(true);
    expect(isPlatformGameListRequest('Show me WiiU games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo WiiWare games')).toBe(true);
    expect(isPlatformGameListRequest('Show me WiiWare games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Wii Ware games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo Wii U Ware games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Wii U Ware games')).toBe(true);
    expect(isPlatformGameListRequest('Show me WiiUWare games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo Wii U VC games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Wii U VC games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Nintendo Wii U Virtual Console games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Game Boy Color games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Gameboy Color games')).toBe(true);
    expect(isPlatformGameListRequest('Show me GBC games')).toBe(true);
    expect(isPlatformGameListRequest('Show me TurboGrafx-16 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me TG16 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PC Engine games')).toBe(true);
    expect(isPlatformGameListRequest('Show me TurboGrafx-CD games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PC Engine CD games')).toBe(true);
    expect(isPlatformGameListRequest('Show me TurboDuo games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Commodore 64 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me C64 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Commodore Amiga games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Amiga games')).toBe(true);
    expect(isPlatformGameListRequest('Show me A500 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Amiga CD32 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me CD32 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me MS-DOS games')).toBe(true);
    expect(isPlatformGameListRequest('Show me DOS games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Future Pinball games')).toBe(true);
    expect(isPlatformGameListRequest('Show me FuturePinball games')).toBe(true);
    expect(isPlatformGameListRequest('Show me GOG.com games')).toBe(true);
    expect(isPlatformGameListRequest('Show me GOG games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Good Old Games library')).toBe(true);
    expect(isPlatformGameListRequest('Show me GOG Galaxy games')).toBe(false);
    expect(isPlatformGameListRequest('Show me OpenBOR games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Open BOR titles')).toBe(true);
    expect(isPlatformGameListRequest('Show me BOR games')).toBe(false);
    expect(isPlatformGameListRequest('Show me beat em up games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Big Fish Games')).toBe(true);
    expect(isPlatformGameListRequest('Show me BigFishGames titles')).toBe(true);
    expect(isPlatformGameListRequest('Show me fish games')).toBe(false);
    expect(isPlatformGameListRequest('Show me fishing games')).toBe(false);
    expect(isPlatformGameListRequest('Show me hidden object games')).toBe(false);
    expect(isPlatformGameListRequest('Show me casual games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Windows games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PC Games')).toBe(true);
    expect(isPlatformGameListRequest('Show me DOS Box games')).toBe(true);
    expect(isPlatformGameListRequest('What Super Mario games were for the Wii U?')).toBe(true);
    expect(isDeweyMediaIntent('Show me Sega Genesis games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Mega Drive games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Dreamcast games')).toBe(false);
    expect(isDeweyMediaIntent('Show me DC games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Sega CD games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Mega CD games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Sega Saturn games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Saturn games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Atari Jaguar games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Jaguar games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Panasonic 3DO games')).toBe(false);
    expect(isDeweyMediaIntent('Show me 3DO games')).toBe(false);
    expect(isDeweyMediaIntent('Show me 3DO Interactive Multiplayer games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Tandy TRS-80 Color Computer games')).toBe(false);
    expect(isDeweyMediaIntent('Show me TRS-80 CoCo games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Tandy Color Computer games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Radio Shack Color Computer games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Xbox games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo Wii U games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Wii U games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Microsoft Xbox games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Original Xbox games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Sega Master System games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Master System games')).toBe(false);
    expect(isDeweyMediaIntent('Show me SMS games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Sega Mark III games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Sega Game Gear games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Game Gear games')).toBe(false);
    expect(isDeweyMediaIntent('Show me ColecoVision games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Coleco Vision games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Intellivision games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Mattel Intellivision games')).toBe(false);
    expect(isDeweyMediaIntent('Show me WonderSwan games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Bandai WonderSwan games')).toBe(false);
    expect(isDeweyMediaIntent('Show me WonderSwan Color games')).toBe(false);
    expect(isDeweyMediaIntent('Show me WSC games')).toBe(false);
    expect(isDeweyMediaIntent('Show me GBA games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Game Boy Advance games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Game Boy games')).toBe(false);
    expect(isDeweyMediaIntent('Show me GB games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Atari 2600 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Atari 7800 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Atari Lynx games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Atari ST games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Apple II games')).toBe(false);
    expect(isDeweyMediaIntent('Show me ZX Spectrum games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Spectrum games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Amstrad CPC games')).toBe(false);
    expect(isDeweyMediaIntent('Show me CPC games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Sharp X68000 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me X68000 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Windows 3.x games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Win3x games')).toBe(false);
    expect(isDeweyMediaIntent('Show me MSX games')).toBe(false);
    expect(isDeweyMediaIntent('Show me MSX2 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me MSX2+ games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Lynx games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PS2 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PlayStation 2 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PS3 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PlayStation 3 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PSP games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PlayStation Portable games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PSP Minis games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PlayStation Minis games')).toBe(false);
    expect(isDeweyMediaIntent('Show me GameCube games')).toBe(false);
    expect(isDeweyMediaIntent('Show me GCN games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo 64 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me N64 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo 64 DD games')).toBe(false);
    expect(isDeweyMediaIntent('Show me N64DD games')).toBe(false);
    expect(isDeweyMediaIntent('Show me 64DD games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo DS games')).toBe(false);
    expect(isDeweyMediaIntent('Show me NDS games')).toBe(false);
    expect(isDeweyMediaIntent('Show me DS games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo Switch games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Switch games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo Wii games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Wii games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo WiiWare games')).toBe(false);
    expect(isDeweyMediaIntent('Show me WiiWare games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Wii Ware games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo Wii U Ware games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Wii U Ware games')).toBe(false);
    expect(isDeweyMediaIntent('Show me WiiUWare games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo Wii U VC games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Wii U VC games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Nintendo Wii U Virtual Console games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Game Boy Color games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Gameboy Color games')).toBe(false);
    expect(isDeweyMediaIntent('Show me GBC games')).toBe(false);
    expect(isDeweyMediaIntent('Show me TurboGrafx-16 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me TG16 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PC Engine games')).toBe(false);
    expect(isDeweyMediaIntent('Show me TurboGrafx-CD games')).toBe(false);
    expect(isDeweyMediaIntent('Show me PC Engine CD games')).toBe(false);
    expect(isDeweyMediaIntent('Show me TurboDuo games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Commodore 64 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me C64 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Commodore Amiga games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Amiga games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Amiga CD32 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me CD32 games')).toBe(false);
    expect(isDeweyMediaIntent('Show me MS-DOS games')).toBe(false);
    expect(isDeweyMediaIntent('Show me GOG.com games')).toBe(false);
    expect(isDeweyMediaIntent('Show me GOG games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Good Old Games library')).toBe(false);
    expect(isDeweyMediaIntent('Show me DOS games')).toBe(false);
    expect(isDeweyMediaIntent('Show me Future Pinball games')).toBe(false);
    expect(isDeweyMediaIntent('Show me FuturePinball games')).toBe(false);
    expect(isDeweyMediaIntent('What Super Mario games were for the Wii U?')).toBe(false);
    expect(isPlatformGameListRequest('Show me the original Mario Bros. arcade game')).toBe(false);
    expect(isPlatformGameListRequest('Show me ZX Spectrum Next games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Amstrad GX4000 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Sharp X68030 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Windows 95 games')).toBe(true);
    expect(isPlatformGameListRequest('Show me PC Games')).toBe(true);
    expect(isPlatformGameListRequest('Show me Pinball FX games')).toBe(false);
    expect(isPlatformGameListRequest('Show me pinball games')).toBe(false);
    expect(isPlatformGameListRequest('Show me DD games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Disk Drive games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Nintendo 3DS games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Nintendo Switch 2 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Switch 2 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Nintendo eShop games')).toBe(false);
    expect(isPlatformGameListRequest('Show me eShop games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Switch Online games')).toBe(false);
    expect(isPlatformGameListRequest('Show me DSiWare games')).toBe(false);
    expect(isPlatformGameListRequest('Show me DSi games')).toBe(false);
    expect(isPlatformGameListRequest('Show me handheld games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Color games')).toBe(false);
    expect(isPlatformGameListRequest('Show me VC games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Virtual Console games')).toBe(false);
    expect(isPlatformGameListRequest('Show me MSX Turbo R games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Master System Gun Games')).toBe(false);
    expect(isPlatformGameListRequest('Show me GG games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Saturn ST-V games')).toBe(false);
    expect(isPlatformGameListRequest('Show me ST-V games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Saturn Gun Games')).toBe(false);
    expect(isPlatformGameListRequest('Show me SS games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Jaguar CD games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Atari Jaguar CD games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Jaguar XJ220 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Atari games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Panasonic games')).toBe(false);
    expect(isPlatformGameListRequest('Show me 3DO M2 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Panasonic M2 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me M2 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me FZ-1 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me 3DO Company games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Tandy games')).toBe(false);
    expect(isPlatformGameListRequest('Show me TRS-80 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me CoCo games')).toBe(false);
    expect(isPlatformGameListRequest('Show me CoCo 2 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me TRS-80 Model III games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Dragon 32 games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Radio Shack games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Xbox One games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Xbox Series games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Xbox Live Arcade games')).toBe(false);
    expect(isPlatformGameListRequest('Show me XBLA games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Microsoft games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Coleco ADAM games')).toBe(false);
    expect(isPlatformGameListRequest('Show me ADAM games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Coleco Telstar games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Telstar games')).toBe(false);
    expect(isPlatformGameListRequest('Show me SwanCrystal games')).toBe(false);
    expect(isPlatformGameListRequest('Show me WS games')).toBe(false);
    expect(isPlatformGameListRequest('Show me Bandai games')).toBe(false);
  });

  it('detects concrete platform plus title turns without requiring media wording', () => {
    expect(isExplicitPlatformTitleRequest('Sega Genesis Sonic the Hedgehog')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Sonic the Hedgehog from Sega Genesis')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Sonic the Hedgehog Mega Drive')).toBe(true);
    expect(isExplicitPlatformTitleRequest('MegaDrive Sonic the Hedgehog')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Sega Dreamcast Crazy Taxi')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Crazy Taxi Dreamcast')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Sonic Adventure DC')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Sonic CD Sega CD')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Batman Returns Mega CD')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Ecco the Dolphin Sega-CD')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Iron Helix Sega MegaCD')).toBe(true);
    expect(isExplicitPlatformTitleRequest('NiGHTS into Dreams Sega Saturn')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Panzer Dragoon Saturn')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Virtua Fighter 2 Sega Saturn')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Alien vs Predator Atari Jaguar')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Tempest 2000 Jaguar')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Rayman Atari Jaguar')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Alone in the Dark Panasonic 3DO')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Road Rash 3DO')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Gex 3DO Interactive Multiplayer')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Dungeons of Daggorath Tandy TRS-80 Color Computer')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Dungeons of Daggorath TRS-80 CoCo')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Mega-Bug Tandy CoCo')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Halo 2 Xbox')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Fable Microsoft Xbox')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Ninja Gaiden Original Xbox')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Project Gotham Racing Xbox Classic')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Alex Kidd Master System')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Phantasy Star SMS')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Wonder Boy III Sega Master System')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Alex Kidd Sega Mark III')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Sonic the Hedgehog Game Gear')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Shinobi Sega Game Gear')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Addams Family Game Gear')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Sonic Chaos Game Gear')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Donkey Kong ColecoVision')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Zaxxon Coleco Vision')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Astrosmash Intellivision')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Advanced D&D Treasure of Tarmin Mattel Intellivision')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Gunpey WonderSwan')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Klonoa Moonlight Museum Bandai Wonder Swan')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Final Fantasy WonderSwan Color')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Dicing Knight WSC')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Digital Monster Card Game Bandai WonderSwan Color')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Ready to rumble Sega')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Ready to rumble, Sega.')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Show me Super Mario Bros. from the Wii')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Show me Super Mario Bros. from the Wii U')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Mario Kart 8 Wii U')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Mario Kart 8 Nintendo WiiU')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Wii Sports Wii')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Super Mario Galaxy Nintendo Wii')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Legend of Zelda Twilight Princess Wii')).toBe(true);
    expect(isExplicitPlatformTitleRequest('World of Goo WiiWare')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Alien Crush Returns Wii Ware')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Adventure Island The Beginning Nintendo WiiWare')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Axiom Verge Wii U Ware')).toBe(true);
    expect(isExplicitPlatformTitleRequest('1001 Spikes Nintendo Wii U Ware')).toBe(true);
    expect(isExplicitPlatformTitleRequest('140 WiiUWare')).toBe(true);
    expect(isExplicitPlatformTitleRequest('6180 The Moon Wii UWare')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Earthbound Wii U VC')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Donkey Kong 64 Nintendo Wii U VC')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Adventures of Bayou Billy Wii U Virtual Console')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Balloon Fight Nintendo WiiU VC')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Metroid Fusion GBA')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Sonic Advance from Game Boy Advance')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Tetris Game Boy')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Super Mario Land GB')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Pac-Man Atari 2600')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Space Invaders 2600')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Adventure Atari VCS')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Galaga Atari 7800')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Food Fight 7800')).toBe(true);
    expect(isExplicitPlatformTitleRequest('California Games Atari Lynx')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Blue Lightning Lynx')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Addams Family Atari ST')).toBe(true);
    expect(isExplicitPlatformTitleRequest('221b Baker Street Atari 1040ST')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Karateka Apple II')).toBe(true);
    expect(isExplicitPlatformTitleRequest('221b Baker Street Apple IIe')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Knight Lore ZX Spectrum')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Bubble Bobble Spectrum')).toBe(true);
    expect(isExplicitPlatformTitleRequest('La Abadia del Crimen Spectrum 128K')).toBe(true);
    expect(isExplicitPlatformTitleRequest('1942 Amstrad CPC')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Addams Family CPC')).toBe(true);
    expect(isExplicitPlatformTitleRequest('3D Snooker CPC6128')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Akumajou Dracula Sharp X68000')).toBe(true);
    expect(isExplicitPlatformTitleRequest('A-Jax X68000')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Afterburner II X68K')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Bad Mojo Windows 3.x')).toBe(true);
    expect(isExplicitPlatformTitleRequest('3-D Ultra Pinball Windows 3.1')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Adventure of Hyperman Win3x')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Black Pyramid Future Pinball')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Bad Cats FuturePinball')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Bubble Bobble Future Pinball')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Baldurs Gate GOG.com')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Arcanum GOG')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Beneath a Steel Sky Good Old Games')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Abyss - The Wraiths of Eden Big Fish Games')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Aloha Solitaire BigFishGames')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Baldurs Gate PC GAMES')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Baldurs Gate Windows')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Baldurs Gate DOS Box')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Baldurs Gate TeknoParrot')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Bad Mojo Windows')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Bad Mojo Windows 95')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Bad Mojo Windows XP')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Antarctic Adventure MSX')).toBe(true);
    expect(isExplicitPlatformTitleRequest('1942 Microsoft MSX')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Chess Game MSX1')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Aleste MSX2')).toBe(true);
    expect(isExplicitPlatformTitleRequest('1942 Microsoft MSX2')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Arkanoid II Revenge of Doh MSX 2')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Space Manbow MSX2+')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Space Manbow Microsoft MSX2 Plus')).toBe(true);
    expect(isExplicitPlatformTitleRequest('D.C. Connection MSX 2+')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Final Fantasy X PS2')).toBe(true);
    expect(isExplicitPlatformTitleRequest('God of War PlayStation 2')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Batman Arkham Asylum PS3')).toBe(true);
    expect(isExplicitPlatformTitleRequest('God of War III PlayStation 3')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Tekken 6 PSP')).toBe(true);
    expect(isExplicitPlatformTitleRequest('God of War PlayStation Portable')).toBe(true);
    expect(isExplicitPlatformTitleRequest('History Ice Road Truckers PSP Minis')).toBe(true);
    expect(isExplicitPlatformTitleRequest('History Ice Road Truckers PlayStation Minis')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Metroid Prime GameCube')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Super Smash Bros. Melee Nintendo GameCube')).toBe(true);
    expect(isExplicitPlatformTitleRequest('F-Zero GX GCN')).toBe(true);
    expect(isExplicitPlatformTitleRequest('GoldenEye N64')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Super Mario 64 Nintendo 64')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Mario Kart 64 N 64')).toBe(true);
    expect(isExplicitPlatformTitleRequest('F-Zero X Expansion Kit N64DD')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Mario Artist Paint Studio Nintendo 64 DD')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Doshin the Giant N64 Disk Drive')).toBe(true);
    expect(isExplicitPlatformTitleRequest('New Super Mario Bros Nintendo DS')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Mario Kart DS')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Legend of Zelda Phantom Hourglass NDS')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Breath of the Wild Nintendo Switch')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Super Mario Odyssey Switch')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Mario Kart 8 Deluxe Nintendo Switch')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Pokemon Crystal Game Boy Color')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Super Mario Bros Deluxe GBC')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Zelda Oracle of Ages Gameboy Color')).toBe(true);
    expect(isExplicitPlatformTitleRequest("Bonk's Adventure TurboGrafx-16")).toBe(true);
    expect(isExplicitPlatformTitleRequest('Blazing Lazers TG16')).toBe(true);
    expect(isExplicitPlatformTitleRequest('R-Type TG-16')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Splatterhouse PC Engine')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Akumajou Dracula X TurboGrafx-CD')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Gate of Thunder PC Engine CD')).toBe(true);
    expect(isExplicitPlatformTitleRequest('R-Type Complete PCE-CD')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Lords of Thunder TurboDuo')).toBe(true);
    expect(isExplicitPlatformTitleRequest('The Last Ninja C64')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Impossible Mission Commodore 64')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Shadow of the Beast Amiga')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Lemmings Commodore Amiga')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Turrican II A500')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Alien Breed 3D CD32')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Cannon Fodder Amiga CD32')).toBe(true);
    expect(isExplicitPlatformTitleRequest('1000 Miglia DOS')).toBe(true);
    expect(isExplicitPlatformTitleRequest('11th Hour MS-DOS')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Sega')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sega Genesis')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sega Dreamcast')).toBe(false);
    expect(isExplicitPlatformTitleRequest('DC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sega DC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sega CD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mega CD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('CD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mega')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sonic CDX')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sega Saturn')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Saturn')).toBe(false);
    expect(isExplicitPlatformTitleRequest('SS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Panzer Dragoon SS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Panzer Dragoon Saturn ST-V')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Panzer Dragoon ST-V')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Panzer Dragoon Saturn Gun Games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Atari Jaguar')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Jaguar')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alien vs Predator Atari')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alien vs Predator Jaguar CD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alien vs Predator Atari Jaguar CD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Jaguar XJ220')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Panasonic 3DO')).toBe(false);
    expect(isExplicitPlatformTitleRequest('3DO')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alone in the Dark Panasonic')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alone in the Dark 3DO M2')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alone in the Dark Panasonic M2')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alone in the Dark M2')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alone in the Dark FZ-1')).toBe(false);
    expect(isExplicitPlatformTitleRequest('The 3DO Company')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Tandy TRS-80 Color Computer')).toBe(false);
    expect(isExplicitPlatformTitleRequest('TRS-80 CoCo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Dungeons of Daggorath Tandy')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Dungeons of Daggorath TRS-80')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Dungeons of Daggorath CoCo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Dungeons of Daggorath Dragon 32')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Halo 3 Microsoft Xbox 360')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Halo 3 Xbox 360')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Halo 3 Xbox360')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Halo 3 X360')).toBe(true);
    expect(isExplicitPlatformTitleRequest('Microsoft Xbox 360')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Xbox 360')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Xbox360')).toBe(false);
    expect(isExplicitPlatformTitleRequest('X360')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Microsoft Xbox')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Xbox')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Original Xbox')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Xbox Classic')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Halo 2 Microsoft')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Halo 2 360')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Halo 2 Xbox One')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Halo 2 Xbox Series')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Halo 2 Xbox Live Arcade')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Halo 2 XBLA')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sega Master System')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Master System')).toBe(false);
    expect(isExplicitPlatformTitleRequest('SMS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sega Mark III')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mark III')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alex Kidd Mark III')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sega Game Gear')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Game Gear')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GG')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sonic GG')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Alex Kidd Master System Gun Games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('ColecoVision')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Coleco Vision')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Donkey Kong Coleco')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Donkey Kong Coleco ADAM')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Donkey Kong ADAM')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Donkey Kong Coleco Telstar')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Donkey Kong Telstar')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mattel Intellivision')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Intellivision')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Astrosmash Mattel')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Astrosmash INTV')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Astrosmash M Network')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Astrosmash Intellivision Amico')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Astrosmash Intellivision Lives')).toBe(false);
    expect(isExplicitPlatformTitleRequest('WonderSwan')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Wonder Swan')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Bandai WonderSwan')).toBe(false);
    expect(isExplicitPlatformTitleRequest('WonderSwan Color')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Wonder Swan Color')).toBe(false);
    expect(isExplicitPlatformTitleRequest('WSC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Gunpey WS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Gunpey SwanCrystal')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Gunpey Bandai')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Atari')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Atari 2600')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Atari 7800')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Atari Lynx')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Atari ST')).toBe(false);
    expect(isExplicitPlatformTitleRequest('ST')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Apple II')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Apple IIe')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Apple IIGS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('ZX Spectrum')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Spectrum')).toBe(false);
    expect(isExplicitPlatformTitleRequest('ZX Spectrum 128K')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Knight Lore ZX')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sinclair Knight Lore')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Knight Lore ZX81')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Knight Lore ZX Spectrum Next')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Amstrad CPC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('CPC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('CPC6128')).toBe(false);
    expect(isExplicitPlatformTitleRequest('1942 Amstrad')).toBe(false);
    expect(isExplicitPlatformTitleRequest('1942 GX4000')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Sharp X68000')).toBe(false);
    expect(isExplicitPlatformTitleRequest('X68000')).toBe(false);
    expect(isExplicitPlatformTitleRequest('X68K')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Akumajou Dracula Sharp')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Akumajou Dracula X68')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Akumajou Dracula X68030')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Microsoft Windows 3.x')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Windows 3.x')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Win3x')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Future Pinball')).toBe(false);
    expect(isExplicitPlatformTitleRequest('FuturePinball')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Pinball FX')).toBe(false);
    expect(isExplicitPlatformTitleRequest('pinball games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GOG.com')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GOG')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Good Old Games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GOG Galaxy')).toBe(false);
    expect(isExplicitPlatformTitleRequest('OpenBOR')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Open BOR')).toBe(false);
    expect(isExplicitPlatformTitleRequest('BOR games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('beat em up games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('OpenBOR launcher')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Big Fish Games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('BigFishGames')).toBe(false);
    expect(isExplicitPlatformTitleRequest('fish games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('fishing games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('hidden object games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('casual games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Big Fish Games store')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Baldurs Gate Steam')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Bad Mojo Win')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Bad Mojo PC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Microsoft MSX')).toBe(false);
    expect(isExplicitPlatformTitleRequest('MSX')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Microsoft MSX2')).toBe(false);
    expect(isExplicitPlatformTitleRequest('MSX2')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Microsoft MSX2+')).toBe(false);
    expect(isExplicitPlatformTitleRequest('MSX2+')).toBe(false);
    expect(isExplicitPlatformTitleRequest('MSX2 Plus')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Antarctic Adventure Microsoft')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Antarctic Adventure MSX Turbo R')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Lynx')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PS2')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PlayStation 2')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PS3')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PlayStation 3')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PSP')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PlayStation Portable')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PSP Minis')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PlayStation Minis')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GameCube')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GCN')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GC Metroid Prime')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Nintendo 64')).toBe(false);
    expect(isExplicitPlatformTitleRequest('N64')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Nintendo 64 DD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('N64DD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('64DD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GoldenEye Nintendo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('F-Zero X Expansion Kit DD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('F-Zero X Expansion Kit Disk Drive')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Nintendo DS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('NDS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('DS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mario Kart Nintendo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mario Kart Nintendo 3DS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mario Kart 3DS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mario Kart DSiWare')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mario Kart DSi')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Nintendo Switch')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Switch')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Breath of the Wild Nintendo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Breath of the Wild Nintendo Switch 2')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Breath of the Wild Switch 2')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Axiom Verge Nintendo eShop')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Axiom Verge eShop')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Axiom Verge Nintendo Switch Online')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Axiom Verge Switch Online')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mario Kart handheld')).toBe(false);
    expect(isExplicitPlatformTitleRequest('switch to chat')).toBe(false);
    expect(isExplicitPlatformTitleRequest('switch view')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Wii')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Nintendo Wii')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Wii U')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Nintendo Wii U')).toBe(false);
    expect(isExplicitPlatformTitleRequest('WiiWare')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Wii Ware')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Nintendo WiiWare')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Wii U Ware')).toBe(false);
    expect(isExplicitPlatformTitleRequest('WiiUWare')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Nintendo Wii U Ware')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Wii U VC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Nintendo Wii U VC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Wii U Virtual Console')).toBe(false);
    expect(isExplicitPlatformTitleRequest('VC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Virtual Console')).toBe(false);
    expect(isExplicitPlatformTitleRequest('World of Goo Nintendo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('World of Goo motion controls')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Axiom Verge Nintendo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Axiom Verge Ware')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Earthbound VC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Earthbound Virtual Console')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Earthbound Nintendo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Wii Sports motion controls')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Mario Kart handheld')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Game Boy Color')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GBC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Pokemon Crystal Nintendo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Pokemon Crystal handheld')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Pokemon Crystal Color')).toBe(false);
    expect(isExplicitPlatformTitleRequest('NEC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PCE')).toBe(false);
    expect(isExplicitPlatformTitleRequest('TurboGrafx-16')).toBe(false);
    expect(isExplicitPlatformTitleRequest('TG16')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PC Engine')).toBe(false);
    expect(isExplicitPlatformTitleRequest('TurboGrafx-CD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PC Engine CD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('TurboDuo')).toBe(false);
    expect(isExplicitPlatformTitleRequest('PCE-CD')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Commodore 64')).toBe(false);
    expect(isExplicitPlatformTitleRequest('C64')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Commodore Amiga')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Amiga')).toBe(false);
    expect(isExplicitPlatformTitleRequest('A500')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Commodore Amiga CD32')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Amiga CD32')).toBe(false);
    expect(isExplicitPlatformTitleRequest('CD32')).toBe(false);
    expect(isExplicitPlatformTitleRequest('CD 32')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Microsoft MS-DOS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('MS-DOS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('MSDOS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('DOS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('1000 Miglia PC')).toBe(false);
    expect(isExplicitPlatformTitleRequest("Bonk's Adventure TurboGrafx-CD")).toBe(true);
    expect(isExplicitPlatformTitleRequest("Bonk's Adventure PC Engine CD")).toBe(true);
    expect(isExplicitPlatformTitleRequest('Lemmings Amiga CD32')).toBe(true);
    expect(isExplicitPlatformTitleRequest('VCS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Atari VCS')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GBA')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Game Boy Advance')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Game Boy')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GB')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Game Boy Color')).toBe(false);
    expect(isExplicitPlatformTitleRequest('GBC')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Sega Genesis games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Dreamcast games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me PS2 games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me PS3 games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me PSP games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me PSP Minis games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me GBA games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me TurboGrafx games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Atari ST games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Apple II games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me ZX Spectrum games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Amstrad CPC games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Sharp X68000 games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Windows 3.x games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me MSX games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Commodore 64 games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Commodore Amiga games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me Amiga CD32 games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Show me MS-DOS games')).toBe(false);
    expect(isExplicitPlatformTitleRequest('What Super Mario games were for the Wii U?')).toBe(false);
    expect(isExplicitPlatformTitleRequest('Genesis controller')).toBe(false);
  });

  it('marks fuzzy text-artwork turns unsafe for the pre-chat resolver', () => {
    expect(isUnsafeDeweyTextArtworkRequest('Show me Twinkle Tail from Sega Genesis')).toBe(true);
    expect(isUnsafeDeweyTextArtworkRequest('Show me pictures of Tinkletink, please')).toBe(true);
    expect(isUnsafeDeweyTextArtworkRequest('Show me ready to rumble from')).toBe(true);
    expect(isUnsafeDeweyTextArtworkRequest('Show me Sonic 1')).toBe(true);
    expect(isUnsafeDeweyTextArtworkRequest('Show me Claire Wars')).toBe(true);
    expect(isUnsafeDeweyTextArtworkRequest('Show me Sonic the Hedgehog from Sega Genesis')).toBe(false);
    expect(isUnsafeDeweyTextArtworkRequest('Show me Sonic the Hedgehog on Mega Drive')).toBe(false);
    expect(isUnsafeDeweyTextArtworkRequest('Show me Sega Genesis games')).toBe(false);
  });

  it('detects control panel, marquee, and cabinet look requests', () => {
    expect(isDeweyMediaIntent('show the control panel')).toBe(true);
    expect(inferDeweyVisualIntent('show the control panel')).toBe('control panel');
    expect(isDeweyMediaIntent('show the marquee')).toBe(true);
    expect(inferDeweyVisualIntent('what did the Robotron cabinet look like')).toBe('cabinet');
  });

  it('recognizes Nintendo arcade hardware and cabinet-family entities', () => {
    expect(resolveDeweyHardwareEntity('What about PlayChoice?')).toMatchObject({
      title: 'PlayChoice-10'
    });
    expect(resolveDeweyHardwareEntity('Did Nintendo have an arcade cabinet with Duck Hunt in it?')).toMatchObject({
      title: 'Vs. Duck Hunt'
    });
    expect(resolveDeweyHardwareEntity('show me the red tent')).toMatchObject({
      title: 'Nintendo VS. System'
    });
  });

  it('detects PlayChoice cabinet picture requests as media intent', () => {
    const message = 'Can I see a picture of a PlayChoice cabinet?';

    expect(isDeweyMediaIntent(message)).toBe(true);
    expect(inferDeweyVisualIntent(message)).toBe('cabinet');
  });

  it('detects contextual cabinet follow-ups as media intent', () => {
    const message = 'I would like to see the cabinet.';

    expect(isDeweyMediaIntent(message)).toBe(true);
    expect(inferDeweyVisualIntent(message)).toBe('cabinet');
  });

  it('builds one natural clarification for ambiguous arcade-versus-console titles', () => {
    const reply = buildArchiveClarificationReply({
      needsClarification: true,
      ambiguityCandidates: [
        {
          title: 'Vs. Super Mario Bros.',
          platform: 'Arcade MAME',
          context: 'arcade'
        },
        {
          title: 'Super Mario Bros.',
          platform: 'Nintendo Entertainment System',
          context: 'console'
        }
      ]
    });

    expect(reply).toBe('I can take that two ways: the Nintendo Entertainment System game, or the arcade/cabinet version like Vs. Super Mario Bros. on Arcade MAME. Which one do you mean?');
  });

  it('builds a truthful clarification for multi-title media requests', () => {
    const reply = buildArchiveClarificationReply({
      needsClarification: true,
      clarificationType: 'multi_subject_media_request',
      ambiguityCandidates: [
        { title: 'Pac Man' },
        { title: 'E.T. the Extra-Terrestrial' }
      ]
    });

    expect(reply).toBe('I heard more than one title: Pac Man and E.T. the Extra-Terrestrial. Ask for one title at a time so I do not show the wrong archive media.');
  });

  it('resolves archive clarification choices into deterministic follow-up resolver messages', () => {
    const pending = {
      visualIntent: 'cabinet',
      ambiguityCandidates: [
        {
          title: 'Vs. Super Mario Bros.',
          platform: 'Arcade MAME',
          context: 'arcade'
        },
        {
          title: 'Super Mario Bros.',
          platform: 'Nintendo Entertainment System',
          context: 'console'
        }
      ]
    };

    expect(resolveArchiveClarificationChoice('the arcade one', pending)).toMatchObject({
      title: 'Vs. Super Mario Bros.',
      platform: 'Arcade MAME',
      context: 'arcade',
      visualIntent: 'cabinet',
      resolveMessage: 'Vs. Super Mario Bros. Arcade MAME cabinet'
    });
    expect(resolveArchiveClarificationChoice('the NES game', {
      ...pending,
      visualIntent: ''
    })).toMatchObject({
      title: 'Super Mario Bros.',
      platform: 'Nintendo Entertainment System',
      context: 'console',
      visualIntent: 'box art',
      resolveMessage: 'Super Mario Bros. Nintendo Entertainment System box art'
    });
  });

  it('treats likely speech-to-text drift as media intent', () => {
    const message = 'He showed me the arcade cabinet for Mortal Kombat.';

    expect(isDeweyMediaIntent(message)).toBe(true);
    expect(inferDeweyVisualIntent(message)).toBe('cabinet');
  });

  it('builds gallery items from deterministic resolver media', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Robotron: 2084',
        platform: 'Arcade MAME',
        publisher: 'Williams',
        year: '1982',
        notes: 'Twin-stick arcade shooter.'
      },
      primaryImage: {
        url: '/api/launchbox/image/Arcade%20MAME/Arcade%20-%20Cabinet/Robotron_%202084-01.png',
        type: 'Cabinet',
        folder: 'Arcade - Cabinet',
        source: 'local',
        kind: 'image'
      },
      images: []
    }, 'Can you show me pictures of a Robotron cabinet?');

    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({
      title: 'Robotron: 2084',
      publisher: 'Williams',
      genre: 'Cabinet',
      platform: 'Arcade MAME'
    });
    expect(items[0].image).toContain('/api/launchbox/image/');
  });

  it('builds gallery items from deterministic resolver video snaps', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Robotron: 2084',
        platform: 'Arcade MAME',
        publisher: 'Williams',
        year: '1982',
        notes: 'Twin-stick arcade shooter.'
      },
      primaryImage: {
        url: '/api/launchbox/image/Arcade%20MAME/Screenshot%20-%20Gameplay/Robotron_%202084-01.png',
        type: 'Screenshot',
        folder: 'Screenshot - Gameplay',
        source: 'local',
        kind: 'image'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Arcade%20MAME/Robotron_%202084-01.mp4',
        poster: '/api/launchbox/image/Arcade%20MAME/Screenshot%20-%20Gameplay/Robotron_%202084-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Arcade%20MAME/Robotron_%202084-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      videos: [],
      images: []
    }, 'show me gameplay for Robotron');

    expect(items[0]).toMatchObject({
      title: 'Robotron: 2084 Gameplay Video',
      kind: 'video',
      videoUrl: '/api/launchbox/video/Arcade%20MAME/Robotron_%202084-01.mp4',
      image: '/api/launchbox/image/Arcade%20MAME/Screenshot%20-%20Gameplay/Robotron_%202084-01.png',
      poster: '/api/launchbox/image/Arcade%20MAME/Screenshot%20-%20Gameplay/Robotron_%202084-01.png',
      mediaFolder: 'LaunchBox Video Snap'
    });
  });

  it('builds gallery items from console context media and manuals', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Super Mario Bros.',
        platform: 'Nintendo Entertainment System',
        publisher: 'Nintendo',
        year: '1985',
        notes: 'Side-scrolling platform game.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros..pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros..pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Super Mario Bros on NES');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      title: 'Super Mario Bros. Box Art',
      image: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.-01.mp4',
      mediaFolder: 'LaunchBox Video Snap'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros..pdf',
      mediaFolder: 'Manual',
      eraDescription: 'Manual resolved from local LaunchBox manuals.'
    });
  });

  it('keeps NES Zelda box art first while preserving video and manual support media', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'The Legend of Zelda',
        platform: 'Nintendo Entertainment System',
        publisher: 'Nintendo',
        year: '1986',
        notes: 'Original NES adventure game.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/The%20Legend%20of%20Zelda-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Nintendo%20Entertainment%20System/The%20Legend%20of%20Zelda-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Nintendo%20Entertainment%20System/The%20Legend%20of%20Zelda.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/The%20Legend%20of%20Zelda-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20Entertainment%20System/The%20Legend%20of%20Zelda-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/The%20Legend%20of%20Zelda-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Nintendo%20Entertainment%20System/The%20Legend%20of%20Zelda.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Legends of Zelda NES');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'The Legend of Zelda',
      kind: 'image',
      image: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/The%20Legend%20of%20Zelda-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Nintendo%20Entertainment%20System/The%20Legend%20of%20Zelda-01.mp4',
      mediaFolder: 'LaunchBox Video Snap'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Nintendo%20Entertainment%20System/The%20Legend%20of%20Zelda.pdf',
      mediaFolder: 'Manual'
    });
  });

  it('sorts NES bundle cards to box art first when the resolver primary is a support video', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Super Mario Bros. 3',
        platform: 'Nintendo Entertainment System',
        publisher: 'Nintendo',
        year: '1988',
        notes: 'Third NES platform game.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203-01.mp4',
        poster: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.%203-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.%203-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.%203-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Super Mario 3 NES');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Super Mario Bros. 3',
      image: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.%203-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203-01.mp4',
      mediaFolder: 'LaunchBox Video Snap'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203.pdf',
      mediaFolder: 'Manual'
    });
  });

  it('sorts SNES bundle cards to box art first when the resolver primary is a support video', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Super Mario World',
        platform: 'Super Nintendo Entertainment System',
        publisher: 'Nintendo',
        year: '1990',
        notes: 'SNES pack-in platform game.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Super%20Nintendo%20Entertainment%20System/Super%20Mario%20World-01.mp4',
        poster: '/api/launchbox/image/Super%20Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20World-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Super%20Nintendo%20Entertainment%20System/Super%20Mario%20World-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Super%20Nintendo%20Entertainment%20System/Super%20Mario%20World.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Super%20Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20World-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Super%20Nintendo%20Entertainment%20System/Super%20Mario%20World-01.mp4',
          poster: '/api/launchbox/image/Super%20Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20World-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Super%20Nintendo%20Entertainment%20System/Super%20Mario%20World.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Super Mario World SNES');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Super Mario World',
      image: '/api/launchbox/image/Super%20Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20World-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Super%20Nintendo%20Entertainment%20System/Super%20Mario%20World-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Super%20Nintendo%20Entertainment%20System/Super%20Mario%20World.pdf'
    });
  });

  it('sorts Genesis bundle cards to box art first while preserving video and manual support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Sonic the Hedgehog',
        platform: 'Sega Genesis',
        publisher: 'Sega',
        year: '1991',
        notes: 'Genesis pack-in platform game.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Sega%20Genesis/Sonic%20the%20Hedgehog-01.mp4',
        poster: '/api/launchbox/image/Sega%20Genesis/Box%20-%20Front/Sonic%20the%20Hedgehog-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Sega%20Genesis/Sonic%20the%20Hedgehog-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Sega%20Genesis/Sonic%20the%20Hedgehog.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Sega%20Genesis/Box%20-%20Front/Sonic%20the%20Hedgehog-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Sega%20Genesis/Sonic%20the%20Hedgehog-01.mp4',
          poster: '/api/launchbox/image/Sega%20Genesis/Box%20-%20Front/Sonic%20the%20Hedgehog-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Sega%20Genesis/Sonic%20the%20Hedgehog.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Sonic the Hedgehog Genesis');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Sonic the Hedgehog',
      image: '/api/launchbox/image/Sega%20Genesis/Box%20-%20Front/Sonic%20the%20Hedgehog-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Sega%20Genesis/Sonic%20the%20Hedgehog-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Sega%20Genesis/Sonic%20the%20Hedgehog.pdf'
    });
  });

  it('sorts Dreamcast bundle cards to box art first while preserving video and manual support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Crazy Taxi',
        platform: 'Sega Dreamcast',
        publisher: 'Sega',
        year: '2000',
        notes: 'Dreamcast arcade conversion.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Sega%20Dreamcast/Crazy%20Taxi-01.mp4',
        poster: '/api/launchbox/image/Sega%20Dreamcast/Box%20-%20Front/Crazy%20Taxi-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Sega%20Dreamcast/Crazy%20Taxi-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Sega%20Dreamcast/Crazy%20Taxi.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Sega%20Dreamcast/Box%20-%20Front/Crazy%20Taxi-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Sega%20Dreamcast/Crazy%20Taxi-01.mp4',
          poster: '/api/launchbox/image/Sega%20Dreamcast/Box%20-%20Front/Crazy%20Taxi-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Sega%20Dreamcast/Crazy%20Taxi.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Crazy Taxi Dreamcast');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Crazy Taxi',
      image: '/api/launchbox/image/Sega%20Dreamcast/Box%20-%20Front/Crazy%20Taxi-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Sega%20Dreamcast/Crazy%20Taxi-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Sega%20Dreamcast/Crazy%20Taxi.pdf'
    });
  });

  it('sorts PlayStation 2 bundle cards to box art first while preserving disc and video support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Final Fantasy X',
        platform: 'Sony Playstation 2',
        publisher: 'Square',
        year: '2001',
        notes: 'PlayStation 2 role-playing game fixture.'
      },
      primaryMedia: {
        url: '/api/dewey/artwork/Sony%20Playstation%202/Box%20-%20Front/Final%20Fantasy%20X-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      primaryVideo: {
        url: '/api/dewey/artwork/Sony%20Playstation%202/Video%20-%20Snap/Final%20Fantasy%20X-01.mp4',
        type: 'Gameplay Video',
        folder: 'Dewey Video Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/dewey/artwork/Sony%20Playstation%202/Box%20-%20Front/Final%20Fantasy%20X-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/dewey/artwork/Sony%20Playstation%202/Disc/Final%20Fantasy%20X-01.png',
          type: 'Disc',
          folder: 'Disc',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/dewey/artwork/Sony%20Playstation%202/Video%20-%20Snap/Final%20Fantasy%20X-01.mp4',
          poster: '/api/dewey/artwork/Sony%20Playstation%202/Box%20-%20Front/Final%20Fantasy%20X-01.png',
          type: 'Gameplay Video',
          folder: 'Dewey Video Snap',
          source: 'local',
          kind: 'video'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Final Fantasy X PS2');

    expect(items.map(item => item.kind)).toEqual(['image', 'image', 'video']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Final Fantasy X',
      image: '/api/dewey/artwork/Sony%20Playstation%202/Box%20-%20Front/Final%20Fantasy%20X-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      image: '/api/dewey/artwork/Sony%20Playstation%202/Disc/Final%20Fantasy%20X-01.png',
      mediaFolder: 'Disc'
    });
    expect(items[2]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/dewey/artwork/Sony%20Playstation%202/Video%20-%20Snap/Final%20Fantasy%20X-01.mp4'
    });
  });

  it('sorts PlayStation 3 bundle cards to box art first while preserving video and disc support', () => {
    const resolveResult = {
      found: true,
      game: {
        title: 'God of War III',
        platform: 'Sony Playstation 3',
        publisher: 'Sony Computer Entertainment',
        year: '2010',
        notes: 'PlayStation 3 action game fixture.'
      },
      primaryMedia: {
        url: '/api/dewey/artwork/Sony%20Playstation%203/Box%20-%20Front/God%20of%20War%20III-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      primaryVideo: {
        url: '/api/dewey/artwork/Sony%20Playstation%203/Video%20-%20Snap/God%20of%20War%20III-01.mp4',
        type: 'Gameplay Video',
        folder: 'Dewey Video Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/dewey/artwork/Sony%20Playstation%203/Box%20-%20Front/God%20of%20War%20III-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/dewey/artwork/Sony%20Playstation%203/Video%20-%20Snap/God%20of%20War%20III-01.mp4',
          poster: '/api/dewey/artwork/Sony%20Playstation%203/Box%20-%20Front/God%20of%20War%20III-01.png',
          type: 'Gameplay Video',
          folder: 'Dewey Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/dewey/artwork/Sony%20Playstation%203/Disc/God%20of%20War%20III-01.png',
          type: 'Disc',
          folder: 'Disc',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    };

    const ordinaryItems = buildGalleryItemsFromResolveResult(resolveResult, 'Tell me about God of War III PS3');

    expect(ordinaryItems.map(item => item.kind)).toEqual(['image', 'video', 'image']);
    expect(ordinaryItems[0]).toMatchObject({
      gameTitle: 'God of War III',
      image: '/api/dewey/artwork/Sony%20Playstation%203/Box%20-%20Front/God%20of%20War%20III-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(ordinaryItems[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/dewey/artwork/Sony%20Playstation%203/Video%20-%20Snap/God%20of%20War%20III-01.mp4'
    });
    expect(ordinaryItems[2]).toMatchObject({
      image: '/api/dewey/artwork/Sony%20Playstation%203/Disc/God%20of%20War%20III-01.png',
      mediaFolder: 'Disc'
    });

    const discItems = buildGalleryItemsFromResolveResult({
      ...resolveResult,
      primaryMedia: resolveResult.contextMedia[2]
    }, 'show me the God of War III PS3 disc');

    expect(discItems[0]).toMatchObject({
      image: '/api/dewey/artwork/Sony%20Playstation%203/Disc/God%20of%20War%20III-01.png',
      mediaFolder: 'Disc'
    });
    expect(discItems.map(item => item.kind)).toEqual(expect.arrayContaining(['image', 'video']));
  });

  it('sorts GBA bundle cards to box art first while preserving video and manual support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Metroid Fusion',
        platform: 'Nintendo Game Boy Advance',
        publisher: 'Nintendo',
        year: '2002',
        notes: 'GBA Metroid sequel.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Nintendo%20Game%20Boy%20Advance/Metroid%20Fusion-01.mp4',
        poster: '/api/launchbox/image/Nintendo%20Game%20Boy%20Advance/Box%20-%20Front/Metroid%20Fusion-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Nintendo%20Game%20Boy%20Advance/Metroid%20Fusion-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Nintendo%20Game%20Boy%20Advance/Metroid%20Fusion.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Game%20Boy%20Advance/Box%20-%20Front/Metroid%20Fusion-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20Game%20Boy%20Advance/Metroid%20Fusion-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20Game%20Boy%20Advance/Box%20-%20Front/Metroid%20Fusion-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Nintendo%20Game%20Boy%20Advance/Metroid%20Fusion.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Metroid Fusion GBA');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Metroid Fusion',
      image: '/api/launchbox/image/Nintendo%20Game%20Boy%20Advance/Box%20-%20Front/Metroid%20Fusion-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Nintendo%20Game%20Boy%20Advance/Metroid%20Fusion-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Nintendo%20Game%20Boy%20Advance/Metroid%20Fusion.pdf'
    });
  });

  it('sorts Game Boy bundle cards to box art first while preserving video and manual support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Tetris',
        platform: 'Nintendo Game Boy',
        publisher: 'Nintendo',
        year: '1989',
        notes: 'Original Game Boy puzzle fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Nintendo%20Game%20Boy/Tetris-01.mp4',
        poster: '/api/launchbox/image/Nintendo%20Game%20Boy/Box%20-%20Front/Tetris-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Nintendo%20Game%20Boy/Tetris-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Nintendo%20Game%20Boy/Tetris.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Game%20Boy/Box%20-%20Front/Tetris-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20Game%20Boy/Tetris-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20Game%20Boy/Box%20-%20Front/Tetris-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Nintendo%20Game%20Boy/Tetris.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Tetris Game Boy');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Tetris',
      image: '/api/launchbox/image/Nintendo%20Game%20Boy/Box%20-%20Front/Tetris-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Nintendo%20Game%20Boy/Tetris-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Nintendo%20Game%20Boy/Tetris.pdf'
    });
  });

  it('sorts GameCube bundle cards to box art first while preserving video and manual support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Metroid Prime',
        platform: 'Nintendo GameCube',
        publisher: 'Nintendo',
        year: '2002',
        notes: 'GameCube first-person adventure fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Nintendo%20GameCube/Metroid%20Prime-01.mp4',
        poster: '/api/launchbox/image/Nintendo%20GameCube/Box%20-%20Front/Metroid%20Prime-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Nintendo%20GameCube/Metroid%20Prime-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Nintendo%20GameCube/Metroid%20Prime.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20GameCube/Box%20-%20Front/Metroid%20Prime-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20GameCube/Metroid%20Prime-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20GameCube/Box%20-%20Front/Metroid%20Prime-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Nintendo%20GameCube/Metroid%20Prime.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Metroid Prime GameCube');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Metroid Prime',
      image: '/api/launchbox/image/Nintendo%20GameCube/Box%20-%20Front/Metroid%20Prime-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Nintendo%20GameCube/Metroid%20Prime-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Nintendo%20GameCube/Metroid%20Prime.pdf'
    });
  });

  it('sorts Atari 2600 bundle cards to box art first while preserving video and manual support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Adventure',
        platform: 'Atari 2600',
        publisher: 'Atari',
        year: '1980',
        notes: 'Atari 2600 adventure fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Atari%202600/Adventure-01.mp4',
        poster: '/api/launchbox/image/Atari%202600/Box%20-%20Front/Adventure-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Atari%202600/Adventure-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Atari%202600/Adventure.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Atari%202600/Box%20-%20Front/Adventure-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Atari%202600/Adventure-01.mp4',
          poster: '/api/launchbox/image/Atari%202600/Box%20-%20Front/Adventure-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Atari%202600/Adventure.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Adventure Atari 2600');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Adventure',
      image: '/api/launchbox/image/Atari%202600/Box%20-%20Front/Adventure-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Atari%202600/Adventure-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Atari%202600/Adventure.pdf'
    });
  });

  it('sorts Atari 7800 bundle cards to box art first while preserving video and manual support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Galaga',
        platform: 'Atari 7800',
        publisher: 'Atari',
        year: '1984',
        notes: 'Atari 7800 Galaga fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Atari%207800/Galaga-01.mp4',
        poster: '/api/launchbox/image/Atari%207800/Box%20-%20Front/Galaga-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Atari%207800/Galaga-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Atari%207800/Galaga.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Atari%207800/Box%20-%20Front/Galaga-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Atari%207800/Galaga-01.mp4',
          poster: '/api/launchbox/image/Atari%207800/Box%20-%20Front/Galaga-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Atari%207800/Galaga.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Galaga Atari 7800');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'Galaga',
      image: '/api/launchbox/image/Atari%207800/Box%20-%20Front/Galaga-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Atari%207800/Galaga-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Atari%207800/Galaga.pdf'
    });
  });

  it('sorts Atari Lynx bundle cards to box art first while preserving video and manual support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'California Games',
        platform: 'Atari Lynx',
        publisher: 'Atari',
        year: '1989',
        notes: 'Atari Lynx pack-in sports fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Atari%20Lynx/California%20Games-01.mp4',
        poster: '/api/launchbox/image/Atari%20Lynx/Box%20-%20Front/California%20Games-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Atari%20Lynx/California%20Games-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Atari%20Lynx/California%20Games.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Atari%20Lynx/Box%20-%20Front/California%20Games-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Atari%20Lynx/California%20Games-01.mp4',
          poster: '/api/launchbox/image/Atari%20Lynx/Box%20-%20Front/California%20Games-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/Atari%20Lynx/California%20Games.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about California Games Atari Lynx');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: 'California Games',
      image: '/api/launchbox/image/Atari%20Lynx/Box%20-%20Front/California%20Games-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Atari%20Lynx/California%20Games-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/Atari%20Lynx/California%20Games.pdf'
    });
  });

  it('sorts TurboGrafx-16 bundle cards to box art first while preserving video and manual support', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: "Bonk's Adventure",
        platform: 'NEC TurboGrafx-16',
        publisher: 'NEC',
        year: '1990',
        notes: 'TurboGrafx-16 mascot platformer fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/NEC%20TurboGrafx-16/Bonk_s%20Adventure-01.mp4',
        poster: '/api/launchbox/image/NEC%20TurboGrafx-16/Box%20-%20Front/Bonk_s%20Adventure-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/NEC%20TurboGrafx-16/Bonk_s%20Adventure-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/NEC%20TurboGrafx-16/Bonk_s%20Adventure.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/NEC%20TurboGrafx-16/Box%20-%20Front/Bonk_s%20Adventure-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/NEC%20TurboGrafx-16/Bonk_s%20Adventure-01.mp4',
          poster: '/api/launchbox/image/NEC%20TurboGrafx-16/Box%20-%20Front/Bonk_s%20Adventure-01.png',
          type: 'Gameplay Video',
          folder: 'LaunchBox Video Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/manual/NEC%20TurboGrafx-16/Bonk_s%20Adventure.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, "Tell me about Bonk's Adventure TurboGrafx-16");

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'manual']);
    expect(items[0]).toMatchObject({
      gameTitle: "Bonk's Adventure",
      image: '/api/launchbox/image/NEC%20TurboGrafx-16/Box%20-%20Front/Bonk_s%20Adventure-01.png',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/NEC%20TurboGrafx-16/Bonk_s%20Adventure-01.mp4'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      manualUrl: '/api/launchbox/manual/NEC%20TurboGrafx-16/Bonk_s%20Adventure.pdf'
    });
  });

  it('sorts TurboGrafx-CD archive cards to box, video, title screen, disc, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Akumajou Dracula X - Chi no Rondo',
        platform: 'NEC TurboGrafx-CD',
        publisher: 'Konami',
        year: '1993',
        notes: 'TurboGrafx-CD archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/NEC%20TurboGrafx-CD/Box%20-%20Front/Akumajou%20Dracula%20X-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/NEC%20TurboGrafx-CD/Box%20-%20Front/Akumajou%20Dracula%20X-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/NEC%20TurboGrafx-CD/Akumajou%20Dracula%20X-01.mp4',
          poster: '/api/launchbox/image/NEC%20TurboGrafx-CD/Box%20-%20Front/Akumajou%20Dracula%20X-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/NEC%20TurboGrafx-CD/Screenshot%20-%20Game%20Title/Akumajou%20Dracula%20X-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/NEC%20TurboGrafx-CD/Disc/Akumajou%20Dracula%20X-01.png',
          type: 'Disc',
          folder: 'Disc',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/NEC%20TurboGrafx-CD/Clear%20Logo/Akumajou%20Dracula%20X-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Akumajou Dracula X TurboGrafx-CD');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Disc',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image', 'image']);
  });

  it('sorts Sega CD archive cards to box, video, title screen, disc, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Sonic CD',
        platform: 'Sega CD',
        publisher: 'Sega',
        year: '1993',
        notes: 'Sega CD archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Sega%20CD/Box%20-%20Front/Sonic%20CD-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Sega%20CD/Box%20-%20Front/Sonic%20CD-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Sega%20CD/Sonic%20CD-01.mp4',
          poster: '/api/launchbox/image/Sega%20CD/Box%20-%20Front/Sonic%20CD-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Sega%20CD/Screenshot%20-%20Game%20Title/Sonic%20CD-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Sega%20CD/Disc/Iron%20Helix-01.png',
          type: 'Disc',
          folder: 'Disc',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Sega%20CD/Clear%20Logo/Sonic%20CD-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Sonic CD Sega CD');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Disc',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image', 'image']);
  });

  it('sorts Sega Saturn archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'NiGHTS into Dreams',
        platform: 'Sega Saturn',
        publisher: 'Sega',
        year: '1996',
        notes: 'Sega Saturn archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Sega%20Saturn/Box%20-%20Front/NiGHTS%20into%20Dreams-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Sega%20Saturn/Clear%20Logo/NiGHTS%20into%20Dreams-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Sega%20Saturn/NiGHTS%20into%20Dreams-01.mp4',
          poster: '/api/launchbox/image/Sega%20Saturn/Box%20-%20Front/NiGHTS%20into%20Dreams-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Sega%20Saturn/Screenshot%20-%20Game%20Title/NiGHTS%20into%20Dreams-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Sega%20Saturn/Box%20-%20Front/NiGHTS%20into%20Dreams-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about NiGHTS into Dreams Sega Saturn');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts Atari Jaguar archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Alien vs Predator',
        platform: 'Atari Jaguar',
        publisher: 'Atari',
        year: '1994',
        notes: 'Atari Jaguar archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Atari%20Jaguar/Box%20-%20Front/Alien%20vs%20Predator-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Atari%20Jaguar/Clear%20Logo/Alien%20vs%20Predator-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Atari%20Jaguar/Alien%20vs%20Predator-01.mp4',
          poster: '/api/launchbox/image/Atari%20Jaguar/Box%20-%20Front/Alien%20vs%20Predator-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Atari%20Jaguar/Screenshot%20-%20Game%20Title/Alien%20vs%20Predator-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Atari%20Jaguar/Box%20-%20Front/Alien%20vs%20Predator-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Alien vs Predator Atari Jaguar');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts Panasonic 3DO archive cards to box, video, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Alone in the Dark',
        platform: 'Panasonic 3DO',
        publisher: 'Interplay',
        year: '1994',
        notes: 'Panasonic 3DO archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Panasonic%203DO/Box%20-%20Front/Alone%20in%20the%20Dark-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Panasonic%203DO/Clear%20Logo/Alone%20in%20the%20Dark-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Panasonic%203DO/Alone%20in%20the%20Dark-01.mp4',
          poster: '/api/launchbox/image/Panasonic%203DO/Box%20-%20Front/Alone%20in%20the%20Dark-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Panasonic%203DO/Box%20-%20Front/Alone%20in%20the%20Dark-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Alone in the Dark Panasonic 3DO');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image']);
  });

  it('sorts Tandy CoCo archive cards to video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Dungeons of Daggorath',
        platform: 'Tandy TRS-80 Color Computer',
        publisher: 'Tandy',
        year: '1982',
        notes: 'Tandy TRS-80 Color Computer archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Tandy%20TRS-80%20Color%20Computer/Dungeons%20of%20Daggorath-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Tandy%20TRS-80%20Color%20Computer/Clear%20Logo/Dungeons%20of%20Daggorath-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Tandy%20TRS-80%20Color%20Computer/Screenshot%20-%20Game%20Title/Dungeons%20of%20Daggorath-01.jpg',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Tandy%20TRS-80%20Color%20Computer/Dungeons%20of%20Daggorath-01.mp4',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Dungeons of Daggorath TRS-80 CoCo');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['video', 'image', 'image']);
  });

  it('sorts Microsoft Xbox archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Halo 2',
        platform: 'Microsoft Xbox',
        publisher: 'Microsoft Game Studios',
        year: '2004',
        notes: 'Microsoft Xbox archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Microsoft%20Xbox/Box%20-%20Front/Halo%202-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Microsoft%20Xbox/Clear%20Logo/Halo%202-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Microsoft%20Xbox/Halo%202-01.mp4',
          poster: '/api/launchbox/image/Microsoft%20Xbox/Box%20-%20Front/Halo%202-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Microsoft%20Xbox/Screenshot%20-%20Game%20Title/Halo%202-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Microsoft%20Xbox/Box%20-%20Front/Halo%202-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Halo 2 Xbox');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts Microsoft Xbox 360 archive cards to box, title screen, disc, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Halo 3',
        platform: 'Microsoft Xbox 360',
        publisher: 'Microsoft Game Studios',
        year: '2007',
        notes: 'Microsoft Xbox 360 archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Microsoft%20Xbox%20360/Box%20-%20Front/Halo%203-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Microsoft%20Xbox%20360/Clear%20Logo/Halo%203-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Microsoft%20Xbox%20360/Disc/Halo%203-01.png',
          type: 'Disc',
          folder: 'Disc',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Microsoft%20Xbox%20360/Screenshot%20-%20Game%20Title/Halo%203-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Microsoft%20Xbox%20360/Box%20-%20Front/Halo%203-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Halo 3 Xbox 360');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Screenshot - Game Title',
      'Disc',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'image', 'image', 'image']);
  });

  it('sorts Nintendo 64 archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: '007 - GoldenEye',
        platform: 'Nintendo 64',
        publisher: 'Nintendo',
        year: '1997',
        notes: 'N64 archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%2064/Box%20-%20Front/007%20-%20GoldenEye-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%2064/Box%20-%20Front/007%20-%20GoldenEye-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%2064/007%20-%20GoldenEye-01.mp4',
          poster: '/api/launchbox/image/Nintendo%2064/Box%20-%20Front/007%20-%20GoldenEye-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Nintendo%2064/Screenshot%20-%20Game%20Title/007%20-%20GoldenEye-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Nintendo%2064/Clear%20Logo/007%20-%20GoldenEye-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about GoldenEye N64');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts Nintendo 64 DD archive cards to box, video, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'F-Zero X Expansion Kit',
        platform: 'Nintendo 64 DD',
        publisher: 'Nintendo',
        year: '2000',
        notes: '64DD archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%2064%20DD/Box%20-%20Front/F-Zero%20X%20Expansion%20Kit-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%2064%20DD/Box%20-%20Front/F-Zero%20X%20Expansion%20Kit-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%2064%20DD/F-Zero%20X%20Expansion%20Kit-01.mp4',
          poster: '/api/launchbox/image/Nintendo%2064%20DD/Box%20-%20Front/F-Zero%20X%20Expansion%20Kit-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Nintendo%2064%20DD/Clear%20Logo/F-Zero%20X%20Expansion%20Kit-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about F-Zero X Expansion Kit N64DD');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image']);
  });

  it('sorts Nintendo DS archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'New Super Mario Bros.',
        platform: 'Nintendo DS',
        publisher: 'Nintendo',
        year: '2006',
        notes: 'Nintendo DS archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%20DS/Box%20-%20Front/New%20Super%20Mario%20Bros-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20DS/Box%20-%20Front/New%20Super%20Mario%20Bros-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20DS/New%20Super%20Mario%20Bros-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20DS/Box%20-%20Front/New%20Super%20Mario%20Bros-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Nintendo%20DS/Screenshot%20-%20Game%20Title/New%20Super%20Mario%20Bros-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Nintendo%20DS/Clear%20Logo/New%20Super%20Mario%20Bros-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about New Super Mario Bros Nintendo DS');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts Nintendo Switch archive cards to box, title screen, gameplay, cart, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'The Legend of Zelda - Breath of the Wild',
        platform: 'Nintendo Switch',
        publisher: 'Nintendo',
        year: '2017',
        notes: 'Nintendo Switch archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%20Switch/Clear%20Logo/The%20Legend%20of%20Zelda%20Breath%20of%20the%20Wild-01.png',
        type: 'Logo',
        folder: 'Clear Logo',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Switch/Clear%20Logo/The%20Legend%20of%20Zelda%20Breath%20of%20the%20Wild-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Nintendo%20Switch/Cart%20-%20Front/The%20Legend%20of%20Zelda%20Breath%20of%20the%20Wild-01.png',
          type: 'Cartridge',
          folder: 'Cart - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Nintendo%20Switch/Screenshot%20-%20Gameplay/The%20Legend%20of%20Zelda%20Breath%20of%20the%20Wild-01.png',
          type: 'Gameplay Screenshot',
          folder: 'Screenshot - Gameplay',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Nintendo%20Switch/Screenshot%20-%20Game%20Title/The%20Legend%20of%20Zelda%20Breath%20of%20the%20Wild-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Nintendo%20Switch/Box%20-%20Front/The%20Legend%20of%20Zelda%20Breath%20of%20the%20Wild-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Breath of the Wild Nintendo Switch');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Screenshot - Game Title',
      'Screenshot - Gameplay',
      'Cart - Front',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'image', 'image', 'image', 'image']);
  });

  it('sorts Nintendo Wii archive cards to box, video, title screen, disc, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Wii Sports',
        platform: 'Nintendo Wii',
        publisher: 'Nintendo',
        year: '2006',
        notes: 'Nintendo Wii archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%20Wii/Clear%20Logo/Wii%20Sports-01.png',
        type: 'Logo',
        folder: 'Clear Logo',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Wii/Clear%20Logo/Wii%20Sports-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Nintendo%20Wii/Disc/Wii%20Sports-01.png',
          type: 'Disc',
          folder: 'Disc',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Nintendo%20Wii/Screenshot%20-%20Game%20Title/Wii%20Sports-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20Wii/Wii%20Sports-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20Wii/Box%20-%20Front/Wii%20Sports-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Nintendo%20Wii/Box%20-%20Front/Wii%20Sports-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Wii Sports Wii');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Disc',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image', 'image']);
  });

  it('sorts Nintendo WiiWare archive cards to box, video, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'World of Goo',
        platform: 'Nintendo WiiWare',
        publisher: '2D Boy',
        year: '2008',
        notes: 'Nintendo WiiWare archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%20WiiWare/Clear%20Logo/World%20of%20Goo-01.png',
        type: 'Logo',
        folder: 'Clear Logo',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20WiiWare/Clear%20Logo/World%20of%20Goo-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20WiiWare/World%20of%20Goo-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20WiiWare/Box%20-%20Front/World%20of%20Goo-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Nintendo%20WiiWare/Box%20-%20Front/World%20of%20Goo-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about World of Goo WiiWare');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image']);
  });

  it('sorts Nintendo Wii U Ware archive cards to logo-only media', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Axiom Verge',
        platform: 'Nintendo Wii U Ware',
        publisher: 'Thomas Happ Games',
        year: '2016',
        notes: 'Nintendo Wii U Ware archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%20Wii%20U%20Ware/Clear%20Logo/Axiom%20Verge-01.png',
        type: 'Logo',
        folder: 'Clear Logo',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Wii%20U%20Ware/Clear%20Logo/Axiom%20Verge-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Axiom Verge Wii U Ware');

    expect(items.map(item => item.mediaFolder)).toEqual(['Clear Logo']);
    expect(items.map(item => item.kind)).toEqual(['image']);
  });

  it('sorts Nintendo Wii U VC archive cards to video and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Earthbound',
        platform: 'Nintendo Wii U VC',
        publisher: 'Nintendo',
        year: '2013',
        notes: 'Nintendo Wii U VC archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%20Wii%20U%20VC/Clear%20Logo/Earthbound%20(VC-SNES)-01.png',
        type: 'Logo',
        folder: 'Clear Logo',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Wii%20U%20VC/Clear%20Logo/Earthbound%20(VC-SNES)-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20Wii%20U%20VC/Earthbound%20(VC-SNES)-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20Wii%20U%20VC/Clear%20Logo/Earthbound%20(VC-SNES)-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Earthbound Wii U VC');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['video', 'image']);
  });

  it('sorts Game Boy Color archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Pokemon Crystal Version',
        platform: 'Nintendo Game Boy Color',
        publisher: 'Nintendo',
        year: '2000',
        notes: 'Game Boy Color archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Nintendo%20Game%20Boy%20Color/Clear%20Logo/Pokemon%20Crystal-01.png',
        type: 'Logo',
        folder: 'Clear Logo',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Game%20Boy%20Color/Clear%20Logo/Pokemon%20Crystal-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Nintendo%20Game%20Boy%20Color/Screenshot%20-%20Game%20Title/Pokemon%20Crystal-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Nintendo%20Game%20Boy%20Color/Pokemon%20Crystal-01.mp4',
          poster: '/api/launchbox/image/Nintendo%20Game%20Boy%20Color/Box%20-%20Front/Pokemon%20Crystal-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Nintendo%20Game%20Boy%20Color/Box%20-%20Front/Pokemon%20Crystal-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Pokemon Crystal Game Boy Color');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts Master System archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Alex Kidd in Miracle World',
        platform: 'Sega Master System',
        publisher: 'Sega',
        year: '1986',
        notes: 'Master System archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Sega%20Master%20System/Box%20-%20Front/Alex%20Kidd-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Sega%20Master%20System/Box%20-%20Front/Alex%20Kidd-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Sega%20Master%20System/Alex%20Kidd-01.mp4',
          poster: '/api/launchbox/image/Sega%20Master%20System/Box%20-%20Front/Alex%20Kidd-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Sega%20Master%20System/Screenshot%20-%20Game%20Title/Alex%20Kidd-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Sega%20Master%20System/Clear%20Logo/Alex%20Kidd-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Alex Kidd Master System');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts Game Gear archive cards to box, video, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Sonic The Hedgehog',
        platform: 'Sega Game Gear',
        publisher: 'Sega',
        year: '1991',
        notes: 'Game Gear archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Sega%20Game%20Gear/Box%20-%20Front/Sonic%20The%20Hedgehog-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Sega%20Game%20Gear/Box%20-%20Front/Sonic%20The%20Hedgehog-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Sega%20Game%20Gear/Sonic%20The%20Hedgehog-01.mp4',
          poster: '/api/launchbox/image/Sega%20Game%20Gear/Box%20-%20Front/Sonic%20The%20Hedgehog-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Sega%20Game%20Gear/Clear%20Logo/Sonic%20The%20Hedgehog-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Sonic the Hedgehog Game Gear');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image']);
  });

  it('sorts ColecoVision archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Donkey Kong',
        platform: 'ColecoVision',
        publisher: 'Coleco',
        year: '1982',
        notes: 'ColecoVision archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/ColecoVision/Box%20-%20Front/Donkey%20Kong-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/ColecoVision/Box%20-%20Front/Donkey%20Kong-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/ColecoVision/Donkey%20Kong-01.mp4',
          poster: '/api/launchbox/image/ColecoVision/Box%20-%20Front/Donkey%20Kong-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/ColecoVision/Screenshot%20-%20Game%20Title/Donkey%20Kong-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/ColecoVision/Clear%20Logo/Donkey%20Kong-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Donkey Kong ColecoVision');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts Intellivision archive cards to box, video, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Astrosmash',
        platform: 'Mattel Intellivision',
        publisher: 'Mattel Electronics',
        year: '1981',
        notes: 'Mattel Intellivision archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Mattel%20Intellivision/Box%20-%20Front/Astrosmash-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Mattel%20Intellivision/Box%20-%20Front/Astrosmash-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/Mattel%20Intellivision/Astrosmash-01.mp4',
          poster: '/api/launchbox/image/Mattel%20Intellivision/Box%20-%20Front/Astrosmash-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/Mattel%20Intellivision/Clear%20Logo/Astrosmash-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Astrosmash Intellivision');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image']);
  });

  it('sorts WonderSwan archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'GunPey',
        platform: 'WonderSwan',
        publisher: 'Bandai',
        year: '1999',
        notes: 'WonderSwan archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/WonderSwan/Box%20-%20Front/GunPey-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/WonderSwan/Box%20-%20Front/GunPey-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/WonderSwan/GunPey-01.mp4',
          poster: '/api/launchbox/image/WonderSwan/Box%20-%20Front/GunPey-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/WonderSwan/Screenshot%20-%20Game%20Title/GunPey-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/WonderSwan/Clear%20Logo/GunPey-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about GunPey WonderSwan');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts WonderSwan Color archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Final Fantasy',
        platform: 'WonderSwan Color',
        publisher: 'Square',
        year: '2000',
        notes: 'WonderSwan Color archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/WonderSwan%20Color/Box%20-%20Front/Final%20Fantasy-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/WonderSwan%20Color/Box%20-%20Front/Final%20Fantasy-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/video/WonderSwan%20Color/Final%20Fantasy-01.mp4',
          poster: '/api/launchbox/image/WonderSwan%20Color/Box%20-%20Front/Final%20Fantasy-01.png',
          type: 'Gameplay Video',
          folder: 'Video - Snap',
          source: 'local',
          kind: 'video'
        },
        {
          url: '/api/launchbox/image/WonderSwan%20Color/Screenshot%20-%20Game%20Title/Final%20Fantasy-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/WonderSwan%20Color/Clear%20Logo/Final%20Fantasy-01.png',
          type: 'Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Final Fantasy WonderSwan Color');

    expect(items.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
  });

  it('sorts Commodore 64 archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Impossible Mission',
        platform: 'Commodore 64',
        publisher: 'Epyx',
        year: '1984',
        notes: 'C64 archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Commodore%2064/Impossible%20Mission-01.mp4',
        poster: '/api/launchbox/image/Commodore%2064/Box%20-%20Front/Impossible%20Mission-01.png',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Commodore%2064/Impossible%20Mission-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Commodore%2064/Screenshot%20-%20Game%20Title/Impossible%20Mission-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Commodore%2064/Clear%20Logo/Impossible%20Mission-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Commodore%2064/Box%20-%20Front/Impossible%20Mission-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Impossible Mission C64');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items[1]).toMatchObject({
      videoUrl: '/api/launchbox/video/Commodore%2064/Impossible%20Mission-01.mp4'
    });
  });

  it('sorts Commodore Amiga archive cards to box, video, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Lemmings',
        platform: 'Commodore Amiga',
        publisher: 'Psygnosis',
        year: '1991',
        notes: 'Amiga archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Commodore%20Amiga/Lemmings-01.mp4',
        poster: '/api/launchbox/image/Commodore%20Amiga/Box%20-%20Front/Lemmings_v1.4_1Disk_0270-01.png',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Commodore%20Amiga/Lemmings-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Commodore%20Amiga/Clear%20Logo/Lemmings-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Commodore%20Amiga/Box%20-%20Front/Lemmings_v1.4_1Disk_0270-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Lemmings Amiga');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items[1]).toMatchObject({
      videoUrl: '/api/launchbox/video/Commodore%20Amiga/Lemmings-01.mp4'
    });
  });

  it('sorts Commodore Amiga CD32 archive cards to box, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Cannon Fodder',
        platform: 'Commodore Amiga CD32',
        publisher: 'Virgin Interactive',
        year: '1994',
        notes: 'CD32 archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Commodore%20Amiga%20CD32/Cannon%20Fodder%20(Europe)-01.mp4',
        poster: '/api/launchbox/image/Commodore%20Amiga%20CD32/Box%20-%20Front/Cannon%20Fodder%20(Europe)-01.png',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Commodore%20Amiga%20CD32/Cannon%20Fodder%20(Europe)-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Commodore%20Amiga%20CD32/Clear%20Logo/Cannon%20Fodder%20(Europe)-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Commodore%20Amiga%20CD32/Screenshot%20-%20Game%20Title/Cannon%20Fodder%20(Europe)-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Commodore%20Amiga%20CD32/Box%20-%20Front/Cannon%20Fodder%20(Europe)-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Cannon Fodder CD32');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items[1]).toMatchObject({
      videoUrl: '/api/launchbox/video/Commodore%20Amiga%20CD32/Cannon%20Fodder%20(Europe)-01.mp4'
    });
  });

  it('sorts Microsoft MS-DOS archive cards to video and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: '1000 Miglia',
        platform: 'Microsoft MS-DOS',
        publisher: 'Simulmondo',
        year: '1992',
        notes: 'MS-DOS archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Microsoft%20MS-DOS/1000%20Miglia%20(1992)-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Microsoft%20MS-DOS/1000%20Miglia%20(1992)-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Microsoft%20MS-DOS/Clear%20Logo/1000%20Miglia%20(1992)-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about 1000 Miglia DOS');

    expect(items.map(item => item.kind)).toEqual(['video', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items[0]).toMatchObject({
      videoUrl: '/api/launchbox/video/Microsoft%20MS-DOS/1000%20Miglia%20(1992)-01.mp4'
    });
  });

  it('sorts Atari ST archive cards to box, gameplay screenshot, video, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: '1943 - The Battle of Midway',
        platform: 'Atari ST',
        publisher: 'Go!',
        year: '1988',
        notes: 'Atari ST archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Atari%20ST/Box%20-%20Front/1943%20-%20The%20Battle%20of%20Midway-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Atari%20ST/1943%20-%20The%20Battle%20of%20Midway-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Atari%20ST/Clear%20Logo/1943%20-%20The%20Battle%20of%20Midway-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Atari%20ST/Screenshot%20-%20Game%20Title/1943%20-%20The%20Battle%20of%20Midway-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Atari%20ST/Screenshot%20-%20Gameplay/1943%20-%20The%20Battle%20of%20Midway-01.png',
          type: 'Screenshot',
          folder: 'Screenshot - Gameplay',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about 1943 Atari ST');

    expect(items.map(item => item.kind)).toEqual(['image', 'image', 'video', 'image', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Box - Front',
      'Screenshot - Gameplay',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items[2]).toMatchObject({
      videoUrl: '/api/launchbox/video/Atari%20ST/1943%20-%20The%20Battle%20of%20Midway-01.mp4'
    });
  });

  it('sorts Apple II archive cards to box and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Karateka',
        platform: 'Apple II',
        publisher: 'Broderbund',
        year: '1984',
        notes: 'Apple II archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Apple%20II/Box%20-%20Front/Karateka%20(USA)-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Apple%20II/Clear%20Logo/Karateka-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Karateka Apple II');

    expect(items.map(item => item.kind)).toEqual(['image', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Box - Front',
      'Clear Logo'
    ]);
  });

  it('sorts Sinclair ZX Spectrum archive cards to box, video, title screen, gameplay screenshot, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Knight Lore',
        platform: 'Sinclair ZX Spectrum',
        publisher: 'Ultimate Play the Game',
        year: '1984',
        notes: 'ZX Spectrum archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Sinclair%20ZX%20Spectrum/Box%20-%20Front/Knight%20Lore%20(Europe)-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Sinclair%20ZX%20Spectrum/Knight%20Lore%20(Europe)-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Sinclair%20ZX%20Spectrum/Clear%20Logo/Knight%20Lore%20(Europe)-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Sinclair%20ZX%20Spectrum/Screenshot%20-%20Gameplay/Knight%20Lore%20(Europe)-01.png',
          type: 'Screenshot',
          folder: 'Screenshot - Gameplay',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Sinclair%20ZX%20Spectrum/Screenshot%20-%20Game%20Title/Knight%20Lore%20(Europe)-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Knight Lore ZX Spectrum');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image', 'image', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Screenshot - Gameplay',
      'Clear Logo'
    ]);
    expect(items[1]).toMatchObject({
      videoUrl: '/api/launchbox/video/Sinclair%20ZX%20Spectrum/Knight%20Lore%20(Europe)-01.mp4'
    });
  });

  it('sorts Amstrad CPC archive cards to box, video, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: '1942',
        platform: 'Amstrad CPC',
        publisher: 'Elite Systems',
        year: '1986',
        notes: 'Amstrad CPC archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Amstrad%20CPC/Box%20-%20Front/1942%20(Europe)-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Amstrad%20CPC/1942%20(Europe)-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Amstrad%20CPC/Clear%20Logo/1942%20(Europe)-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about 1942 Amstrad CPC');

    expect(items.map(item => item.kind)).toEqual(['image', 'video', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items[1]).toMatchObject({
      videoUrl: '/api/launchbox/video/Amstrad%20CPC/1942%20(Europe)-01.mp4'
    });
  });

  it('sorts Sharp X68000 archive cards to video, box, title screen, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Akumajou Dracula',
        platform: 'Sharp X68000',
        publisher: 'Konami',
        year: '1993',
        notes: 'Sharp X68000 archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Sharp%20X68000/Akumajou%20Dracula%20(1993)(Konami)(Hdf)-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Sharp%20X68000/Box%20-%20Front/Akumajou%20Dracula%20(1993)(Konami)(Hdf)-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Sharp%20X68000/Screenshot%20-%20Game%20Title/Akumajou%20Dracula%20(1993)(Konami)(Hdf)-01.png',
          type: 'Title Screen',
          folder: 'Screenshot - Game Title',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Sharp%20X68000/Clear%20Logo/Akumajou%20Dracula%20(1993)(Konami)(Hdf)-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Akumajou Dracula Sharp X68000');

    expect(items.map(item => item.kind)).toEqual(['video', 'image', 'image', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Video - Snap',
      'Box - Front',
      'Screenshot - Game Title',
      'Clear Logo'
    ]);
    expect(items[0]).toMatchObject({
      videoUrl: '/api/launchbox/video/Sharp%20X68000/Akumajou%20Dracula%20(1993)(Konami)(Hdf)-01.mp4'
    });
  });

  it('sorts Microsoft Windows 3.x archive cards as logo-only media', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Bad Mojo',
        platform: 'Microsoft Windows 3.x',
        publisher: 'Acclaim',
        year: '1996',
        notes: 'Windows 3.x archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/image/Microsoft%20Windows%203.x/Clear%20Logo/Bad%20Mojo%20(1996)-01.png',
        type: 'Clear Logo',
        folder: 'Clear Logo',
        source: 'local',
        kind: 'image'
      },
      contextMedia: [],
      videos: [],
      manuals: []
    }, 'Tell me about Bad Mojo Windows 3.x');

    expect(items.map(item => item.kind)).toEqual(['image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual(['Clear Logo']);
    expect(items[0]).toMatchObject({
      image: '/api/launchbox/image/Microsoft%20Windows%203.x/Clear%20Logo/Bad%20Mojo%20(1996)-01.png'
    });
  });

  it('sorts Microsoft MSX archive cards to video, box, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: '1942',
        platform: 'Microsoft MSX',
        publisher: 'ASCII',
        year: '1986',
        notes: 'MSX archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Microsoft%20MSX/1942%20(Japan)-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Microsoft%20MSX/Box%20-%20Front/1942%20(Japan)-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Microsoft%20MSX/Clear%20Logo/1942%20(Japan)-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about 1942 MSX');

    expect(items.map(item => item.kind)).toEqual(['video', 'image', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Video - Snap',
      'Box - Front',
      'Clear Logo'
    ]);
    expect(items[0]).toMatchObject({
      videoUrl: '/api/launchbox/video/Microsoft%20MSX/1942%20(Japan)-01.mp4'
    });
  });

  it('sorts Microsoft MSX2 archive cards to video and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Aleste',
        platform: 'Microsoft MSX2',
        publisher: 'Compile',
        year: '1988',
        notes: 'MSX2 archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Microsoft%20MSX2/Aleste%20(Japan)-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Microsoft%20MSX2/Clear%20Logo/Aleste%20(Japan)-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Aleste MSX2');

    expect(items.map(item => item.kind)).toEqual(['video', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Video - Snap',
      'Clear Logo'
    ]);
    expect(items[0]).toMatchObject({
      videoUrl: '/api/launchbox/video/Microsoft%20MSX2/Aleste%20(Japan)-01.mp4'
    });
  });

  it('sorts Microsoft MSX2+ archive cards to video, box, and logo', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Space Manbow',
        platform: 'Microsoft MSX2+',
        publisher: 'Konami',
        year: '1989',
        notes: 'MSX2+ archive-only platform fixture.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Microsoft%20MSX2%2B/Space%20Manbow%20(Japan)-01.mp4',
        type: 'Gameplay Video',
        folder: 'Video - Snap',
        source: 'local',
        kind: 'video'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Microsoft%20MSX2%2B/Box%20-%20Front/Space%20Manbow%20(1989)%20(Konami)%20(J)-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Microsoft%20MSX2%2B/Clear%20Logo/Space%20Manbow%20(Japan)-01.png',
          type: 'Clear Logo',
          folder: 'Clear Logo',
          source: 'local',
          kind: 'image'
        }
      ],
      videos: [],
      manuals: []
    }, 'Tell me about Space Manbow MSX2+');

    expect(items.map(item => item.kind)).toEqual(['video', 'image', 'image']);
    expect(items.map(item => item.mediaFolder || item.folder)).toEqual([
      'Video - Snap',
      'Box - Front',
      'Clear Logo'
    ]);
    expect(items[0]).toMatchObject({
      videoUrl: '/api/launchbox/video/Microsoft%20MSX2%2B/Space%20Manbow%20(Japan)-01.mp4'
    });
  });

  it('keeps explicit NES gameplay cards video-first while preserving box and manual support media', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Super Mario Bros. 3',
        platform: 'Nintendo Entertainment System',
        publisher: 'Nintendo',
        year: '1988',
        notes: 'Third NES platform game.'
      },
      primaryMedia: {
        url: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203-01.mp4',
        poster: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.%203-01.png',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryVideo: {
        url: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      primaryManual: {
        url: '/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203.pdf',
        type: 'Manual',
        folder: 'Manual',
        source: 'local',
        kind: 'manual'
      },
      contextMedia: [
        {
          url: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.%203-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        },
        {
          url: '/api/launchbox/manual/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203.pdf',
          type: 'Manual',
          folder: 'Manual',
          source: 'local',
          kind: 'manual'
        }
      ],
      videos: [],
      manuals: []
    }, 'show me gameplay of Super Mario 3 NES');

    expect(items.map(item => item.kind)).toEqual(['video', 'image', 'manual']);
    expect(items[0]).toMatchObject({
      kind: 'video',
      videoUrl: '/api/launchbox/video/Nintendo%20Entertainment%20System/Super%20Mario%20Bros.%203-01.mp4',
      image: '/api/launchbox/image/Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.%203-01.png',
      mediaFolder: 'LaunchBox Video Snap'
    });
    expect(items[1]).toMatchObject({
      kind: 'image',
      mediaFolder: 'Box - Front'
    });
    expect(items[2]).toMatchObject({
      kind: 'manual',
      mediaFolder: 'Manual'
    });
  });

  it('keeps local resolver media ahead of web fallback media', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Robotron: 2084',
        platform: 'Arcade MAME',
        publisher: 'Williams',
      },
      primaryMedia: {
        url: 'https://example.test/robotron-web.jpg',
        type: 'Cabinet',
        folder: 'Controlled Web Image',
        source: 'web',
        sourceProvider: 'wikimedia',
        sourceLabel: 'from the web',
        kind: 'image'
      },
      images: [
        {
          url: 'https://example.test/robotron-web.jpg',
          type: 'Cabinet',
          folder: 'Controlled Web Image',
          source: 'web',
          sourceProvider: 'wikimedia',
          sourceLabel: 'from the web',
          kind: 'image'
        },
        {
          url: '/api/launchbox/image/Arcade%20MAME/Box%20-%20Front/Robotron-01.png',
          type: 'Box Art',
          folder: 'Box - Front',
          source: 'local',
          kind: 'image'
        }
      ]
    }, 'show me the cabinet for Robotron');

    expect(items).toHaveLength(2);
    expect(items[0]).toMatchObject({
      source: 'local',
      mediaFolder: 'Box - Front'
    });
    expect(items[1]).toMatchObject({
      source: 'web',
      sourceProvider: 'wikimedia',
      sourceLabel: 'from the web'
    });
    expect(isWebMediaSource(items[1])).toBe(true);
  });

  it('keeps web fallback media provenance coherent and avoids pronoun titles', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'that screenshot',
        platform: 'Web',
      },
      primaryMedia: {
        url: 'https://example.test/eckersdorf-web.jpg',
        type: 'Screenshot',
        folder: 'Controlled Web Image',
        source: 'web',
        sourceProvider: 'wikimedia',
        sourceLabel: 'from the web',
        kind: 'image'
      },
      images: []
    }, 'Can you show me gameplay of that?');

    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({
      title: 'Dewey archive media',
      source: 'web',
      sourceProvider: 'wikimedia',
      sourceLabel: 'from the web',
      description: 'Screenshot resolved from the controlled web fallback.',
      eraDescription: 'Screenshot resolved from the controlled web fallback.'
    });
    expect(items[0].description).not.toMatch(/local Dewey|local artwork|local cabinet/i);
    expect(items[0].eraDescription).not.toMatch(/local Dewey|local artwork|local cabinet/i);
  });

  it('surfaces local alternate notes instead of treating alternate media as web', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Local Alternate Game',
        platform: 'Arcade MAME',
      },
      requestedMediaFound: false,
      localAlternateUsed: true,
      localAlternateNote: 'No local Cabinet was found, so I used local Box Art instead.',
      primaryMedia: {
        url: '/api/launchbox/image/Arcade%20MAME/Box%20-%20Front/Local%20Alternate%20Game-01.png',
        type: 'Box Art',
        folder: 'Box - Front',
        source: 'local',
        kind: 'image'
      },
      images: []
    }, 'show me the cabinet for Local Alternate Game');

    expect(items[0]).toMatchObject({
      source: 'local',
      sourceLabel: '',
      description: 'No local Cabinet was found, so I used local Box Art instead.'
    });
  });

  it('builds cardable local video alternates when requested cabinet art is missing', () => {
    const items = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: "Dragon's Lair",
        platform: 'Daphne',
      },
      requestedMediaFound: false,
      localAlternateUsed: true,
      localAlternateNote: 'No local Cabinet was found, so I used local Gameplay Video instead.',
      primaryMedia: {
        url: '/api/launchbox/video/Daphne/Dragon_s%20Lair-01.mp4',
        type: 'Gameplay Video',
        folder: 'LaunchBox Video Snap',
        source: 'local',
        kind: 'video'
      },
      videos: [],
      images: []
    }, "show me the cabinet for Dragon's Lair");

    expect(items[0]).toMatchObject({
      title: "Dragon's Lair",
      kind: 'video',
      videoUrl: '/api/launchbox/video/Daphne/Dragon_s%20Lair-01.mp4',
      source: 'local',
      sourceLabel: '',
      description: 'No local Cabinet was found, so I used local Gameplay Video instead.',
      mediaFolder: 'LaunchBox Video Snap'
    });
  });

  it('builds gallery items from SSE gallery_images URLs', () => {
    const items = buildGalleryItemsFromImageUrls(['/api/launchbox/image/robotron.png'], 'Robotron: 2084');

    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({
      title: 'Robotron: 2084',
      image: '/api/launchbox/image/robotron.png'
    });
  });

  it('builds gallery items from SSE gallery_media video objects', () => {
    const items = buildGalleryItemsFromImageUrls([
      {
        kind: 'video',
        url: '/api/launchbox/video/Arcade%20MAME/Robotron_%202084-01.mp4',
        videoUrl: '/api/launchbox/video/Arcade%20MAME/Robotron_%202084-01.mp4',
        poster: '/api/launchbox/image/Arcade%20MAME/Screenshot%20-%20Gameplay/Robotron_%202084-01.png',
        type: 'Video',
        source: 'local',
        platform: 'Arcade MAME'
      }
    ], 'Robotron: 2084');

    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({
      title: 'Robotron: 2084',
      kind: 'video',
      videoUrl: '/api/launchbox/video/Arcade%20MAME/Robotron_%202084-01.mp4',
      image: '/api/launchbox/image/Arcade%20MAME/Screenshot%20-%20Gameplay/Robotron_%202084-01.png',
      source: 'local',
      description: 'Video resolved from local Dewey/LaunchBox video snaps.',
      eraDescription: 'Video resolved from local Dewey/LaunchBox video snaps.'
    });
    expect(items[0].description).not.toMatch(/web fallback/i);
  });

  it('guards SSE fallback card titles from titleless pronoun composition', () => {
    const items = buildGalleryItemsFromImageUrls([
      {
        url: 'https://example.test/eckersdorf-web.jpg',
        type: 'Screenshot',
        source: 'web',
        sourceProvider: 'wikimedia',
        sourceLabel: 'from the web',
        kind: 'image'
      }
    ], 'that screenshot');

    expect(items[0]).toMatchObject({
      title: 'Dewey archive media',
      gameTitle: 'Dewey archive media',
      source: 'web',
      sourceLabel: 'from the web',
      description: 'Screenshot resolved from the controlled web fallback.',
      eraDescription: 'Screenshot resolved from the controlled web fallback.'
    });
  });

  it('uses a useful missing-image fallback', () => {
    const reply = buildMediaFallbackReply('show me a Robotron cabinet', {
      found: true,
      game: { title: 'Robotron: 2084', platform: 'Arcade MAME' },
      images: []
    });

    expect(reply).toContain('Robotron: 2084');
    expect(reply).toContain('twin-joystick');
    expect(reply).not.toMatch(/braintrust|Mind rephrasing/i);
  });

  it('uses hardware-aware fallback for PlayChoice cabinet misses', () => {
    const reply = buildMediaFallbackReply('Can I see a picture of a PlayChoice cabinet?', {
      found: true,
      game: { title: 'PlayChoice-10', platform: 'Nintendo arcade hardware' },
      images: []
    });

    expect(reply).toContain('PlayChoice-10');
    expect(reply).toContain('Nintendo arcade cabinet/system');
    expect(reply).toContain('local cabinet images');
    expect(reply).toContain('Nintendo VS. System');
    expect(reply).not.toMatch(/braintrust|unmatched game-entry|Mind rephrasing/i);
  });

  it('mentions controlled web fallback misses without generic rephrase copy', () => {
    const reply = buildMediaFallbackReply('Show me the cabinet for Banana Wizard 9000.', {
      found: false,
      game: null,
      images: [],
      webFallbackAttempted: true
    });

    expect(reply).toContain('controlled web image fallback');
    expect(reply).not.toMatch(/braintrust|unmatched game-entry|Mind rephrasing|still reaching out/i);
  });

  it('uses honest unavailable copy distinct from missing-media copy', () => {
    expect(buildDeweyUnavailableReply('media')).toContain('library connection is down');
    expect(buildDeweyUnavailableReply('media')).not.toMatch(/could not match|did not find/i);
    expect(buildDeweyUnavailableReply('search')).toContain('archive search connection is down');
  });
});
