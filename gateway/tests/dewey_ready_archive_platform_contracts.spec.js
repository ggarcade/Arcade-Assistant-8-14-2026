import { describe, expect, it } from '@jest/globals';
import { READY_ARCHIVE_PLATFORM_CONTRACTS } from '../../shared/deweyReadyArchivePlatforms.js';
import {
  consolePlatformContractForText,
  shouldBypassArcadeGalleryForConsoleContract,
  shouldCarryActiveConsolePlatform,
} from '../services/deweyPlatformContracts.js';

describe('Dewey ready archive platform contracts', () => {
  it.each(READY_ARCHIVE_PLATFORM_CONTRACTS.map(contract => [
    contract.platform,
    contract.aliases[0],
    contract.sampleTitles[0],
  ]))('routes %s aliases as archive console contracts', (platform, alias, title) => {
    const contract = consolePlatformContractForText(`show me ${title} ${alias}`);

    expect(contract).toMatchObject({ platform });
    expect(shouldBypassArcadeGalleryForConsoleContract(`show me ${title} ${alias}`)).toBe(true);
    expect(shouldCarryActiveConsolePlatform('show me another one', platform)).toMatchObject({ platform });
    expect(shouldCarryActiveConsolePlatform('show me the arcade cabinet', platform)).toBeNull();
  });

  it('keeps Future Pinball explicit and breaks active context on adjacent runtime buckets', () => {
    expect(consolePlatformContractForText('show me Black Pyramid Future Pinball')).toMatchObject({
      platform: 'Future Pinball',
    });
    expect(consolePlatformContractForText('show me Black Pyramid FuturePinball')).toMatchObject({
      platform: 'Future Pinball',
    });

    for (const message of ['show me Pinball FX', 'show me Visual Pinball', 'show me GOG.com pinball', 'show me PC Games pinball', 'show me DOS Box pinball']) {
      expect(consolePlatformContractForText(message)?.platform).not.toBe('Future Pinball');
      expect(shouldCarryActiveConsolePlatform(message, 'Future Pinball')).toBeNull();
    }

    expect(shouldCarryActiveConsolePlatform('show me Bad Cats', 'Future Pinball')).toMatchObject({
      platform: 'Future Pinball',
    });
  });

  it('keeps GOG.com explicit and breaks active context on adjacent PC/runtime buckets', () => {
    expect(consolePlatformContractForText('show me Baldurs Gate GOG.com')).toMatchObject({
      platform: 'GOG.com',
    });
    expect(consolePlatformContractForText('show me Arcanum GOG')).toMatchObject({
      platform: 'GOG.com',
    });
    expect(consolePlatformContractForText('show me Beneath a Steel Sky Good Old Games')).toMatchObject({
      platform: 'GOG.com',
    });

    for (const message of ['show me GOG Galaxy', 'show me PC Games', 'show me Windows', 'show me DOS Box', 'show me Steam', 'show me TeknoParrot', 'show me the arcade cabinet']) {
      expect(consolePlatformContractForText(message)?.platform).not.toBe('GOG.com');
      expect(shouldCarryActiveConsolePlatform(message, 'GOG.com')).toBeNull();
    }

    expect(shouldCarryActiveConsolePlatform('show me Arcanum', 'GOG.com')).toMatchObject({
      platform: 'GOG.com',
    });
  });

  it('keeps DOS Box explicit without absorbing Microsoft MS-DOS or adjacent runtime buckets', () => {
    expect(consolePlatformContractForText('show me 10th Frame DOS Box')).toMatchObject({
      platform: 'DOS Box',
    });
    expect(consolePlatformContractForText('show me Abuse DOSBox')).toMatchObject({
      platform: 'DOS Box',
    });

    for (const message of ['show me Aladdin DOS', 'show me Microsoft MS-DOS', 'show me Windows', 'show me PC GAMES', 'show me GOG.com', 'show me ScummVM', 'show me OpenBOR', 'show me Big Fish Games', 'show me arcade games', 'show me MAME', 'show me DOS Box launcher']) {
      expect(shouldCarryActiveConsolePlatform(message, 'DOS Box')).toBeNull();
    }

    expect(consolePlatformContractForText('show me Aladdin DOS')).toMatchObject({
      platform: 'Microsoft MS-DOS',
    });
    expect(consolePlatformContractForText('show me Aladdin Microsoft MS-DOS')).toMatchObject({
      platform: 'Microsoft MS-DOS',
    });
    expect(consolePlatformContractForText('show me DOS Box launcher')?.platform).not.toBe('DOS Box');
    expect(shouldCarryActiveConsolePlatform('show me Aladdin', 'DOS Box')).toMatchObject({
      platform: 'DOS Box',
    });
  });

  it('keeps broad Windows explicit without absorbing Windows 3.x or adjacent runtime buckets', () => {
    expect(consolePlatformContractForText('show me Ben10 Windows')).toMatchObject({
      platform: 'Windows',
    });
    expect(consolePlatformContractForText('show me Batman Arkham Knight Microsoft Windows')).toMatchObject({
      platform: 'Windows',
    });
    expect(consolePlatformContractForText('show me Batman Arkham Asylum Windows 10')).toMatchObject({
      platform: 'Windows',
    });

    for (const message of ['show me Bad Mojo Windows 3.x', 'show me PC', 'show me PC GAMES', 'show me DOS Box', 'show me Microsoft MS-DOS', 'show me GOG.com', 'show me ScummVM', 'show me OpenBOR', 'show me Big Fish Games', 'show me TeknoParrot', 'show me arcade games', 'show me MAME', 'show me Windows launcher', 'show me Windows store']) {
      expect(shouldCarryActiveConsolePlatform(message, 'Windows')).toBeNull();
    }

    expect(consolePlatformContractForText('show me Bad Mojo Windows 3.x')).toMatchObject({
      platform: 'Microsoft Windows 3.x',
    });
    expect(consolePlatformContractForText('show me Windows launcher')?.platform).not.toBe('Windows');
    expect(consolePlatformContractForText('show me Windows store')?.platform).not.toBe('Windows');
    expect(shouldCarryActiveConsolePlatform('show me Akimbot', 'Windows')).toMatchObject({
      platform: 'Windows',
    });
  });

  it('keeps PC GAMES explicit and breaks active context on adjacent runtime buckets', () => {
    expect(consolePlatformContractForText('show me Devil May Cry 4 PC GAMES')).toMatchObject({
      platform: 'PC GAMES',
    });
    expect(consolePlatformContractForText('show me GRID PC Games')).toMatchObject({
      platform: 'PC GAMES',
    });
    expect(consolePlatformContractForText("show me Assassin's Creed PCGames")).toMatchObject({
      platform: 'PC GAMES',
    });

    for (const message of ['show me PC', 'show me games', 'show me Windows', 'show me DOS Box', 'show me Steam', 'show me GOG.com', 'show me TeknoParrot', 'show me PC Gun Games', 'show me PC GAMES launcher', 'show me the arcade cabinet']) {
      expect(shouldCarryActiveConsolePlatform(message, 'PC GAMES')).toBeNull();
    }

    expect(consolePlatformContractForText('show me PC Gun Games')?.platform).not.toBe('PC GAMES');
    expect(consolePlatformContractForText('show me PC GAMES launcher')?.platform).not.toBe('PC GAMES');
    expect(shouldCarryActiveConsolePlatform('show me GRID', 'PC GAMES')).toMatchObject({
      platform: 'PC GAMES',
    });
  });

  it('keeps TeknoParrot explicit and breaks active context on adjacent arcade/runtime buckets', () => {
    expect(consolePlatformContractForText('show me Blade Arcus from Shining TeknoParrot')).toMatchObject({
      platform: 'TeknoParrot',
    });
    expect(consolePlatformContractForText('show me Battle Fantasia Tekno Parrot')).toMatchObject({
      platform: 'TeknoParrot',
    });
    expect(consolePlatformContractForText('show me Aliens Armageddon TeknoParrot Arcade')).toMatchObject({
      platform: 'TeknoParrot',
    });
    expect(consolePlatformContractForText('show me Ballistics TeknoParrot Gun Games')).toMatchObject({
      platform: 'TeknoParrot',
    });

    for (const message of ['show me arcade games', 'show me MAME', 'show me Windows', 'show me PC Games', 'show me DOS Box', 'show me Steam', 'show me GOG.com', 'show me TeknoParrot launcher']) {
      expect(shouldCarryActiveConsolePlatform(message, 'TeknoParrot')).toBeNull();
    }

    expect(consolePlatformContractForText('show me TeknoParrot launcher')?.platform).not.toBe('TeknoParrot');
    expect(shouldCarryActiveConsolePlatform('show me Ballistics', 'TeknoParrot')).toMatchObject({
      platform: 'TeknoParrot',
    });
  });

  it('keeps ScummVM explicit and breaks active context on adjacent adventure/runtime buckets', () => {
    expect(consolePlatformContractForText('show me tentacle ScummVM video')).toMatchObject({
      platform: 'ScummVM',
    });
    expect(consolePlatformContractForText('show me samnmax Scumm VM logo')).toMatchObject({
      platform: 'ScummVM',
    });

    for (const message of [
      'show me SCUMM games',
      'show me VM games',
      'show me point and click games',
      'show me LucasArts games',
      'show me DOS Box',
      'show me Microsoft MS-DOS',
      'show me Windows',
      'show me PC GAMES',
      'show me GOG.com',
      'show me Steam',
      'show me OpenBOR',
      'show me Big Fish Games',
      'show me Future Pinball',
      'show me Visual Pinball',
      'show me Pinball FX',
      'show me TeknoParrot',
      'show me arcade games',
      'show me MAME',
      'show me ScummVM launcher',
    ]) {
      expect(consolePlatformContractForText(message)?.platform).not.toBe('ScummVM');
      expect(shouldCarryActiveConsolePlatform(message, 'ScummVM')).toBeNull();
    }

    expect(shouldCarryActiveConsolePlatform('show me sky video', 'ScummVM')).toMatchObject({
      platform: 'ScummVM',
    });
  });

  it('keeps OpenBOR explicit and breaks active context on adjacent runtime and genre buckets', () => {
    expect(consolePlatformContractForText('show me A Tale of Vengeance OpenBOR video')).toMatchObject({
      platform: 'OpenBOR',
    });
    expect(consolePlatformContractForText('show me Avengers - United Battle Force Open BOR video')).toMatchObject({
      platform: 'OpenBOR',
    });

    for (const message of [
      'show me BOR games',
      'show me beat em up games',
      'show me brawler games',
      'show me Windows',
      'show me PC GAMES',
      'show me DOS Box',
      'show me Microsoft MS-DOS',
      'show me GOG.com',
      'show me ScummVM',
      'show me Big Fish Games',
      'show me TeknoParrot',
      'show me arcade games',
      'show me MAME',
      'show me OpenBOR launcher',
    ]) {
      expect(consolePlatformContractForText(message)?.platform).not.toBe('OpenBOR');
      expect(shouldCarryActiveConsolePlatform(message, 'OpenBOR')).toBeNull();
    }

    expect(shouldCarryActiveConsolePlatform('show me Battle Toads video', 'OpenBOR')).toMatchObject({
      platform: 'OpenBOR',
    });
  });

  it('keeps Big Fish Games explicit and breaks active context on genre, store, and adjacent runtime buckets', () => {
    expect(consolePlatformContractForText('show me Abyss - The Wraiths of Eden Big Fish Games logo')).toMatchObject({
      platform: 'Big Fish Games',
    });
    expect(consolePlatformContractForText('show me Aloha Solitaire BigFishGames logo')).toMatchObject({
      platform: 'Big Fish Games',
    });
    expect(consolePlatformContractForText('show me Awakening - The Dreamless Castle BigFish Games')).toMatchObject({
      platform: 'Big Fish Games',
    });

    for (const message of [
      'show me fish games',
      'show me fishing games',
      'show me hidden object games',
      'show me casual games',
      'show me Big Fish launcher',
      'show me Big Fish Games store',
      'show me Windows',
      'show me PC GAMES',
      'show me DOS Box',
      'show me Microsoft MS-DOS',
      'show me GOG.com',
      'show me ScummVM',
      'show me OpenBOR',
      'show me TeknoParrot',
      'show me arcade games',
      'show me MAME',
    ]) {
      expect(consolePlatformContractForText(message)?.platform).not.toBe('Big Fish Games');
      expect(shouldCarryActiveConsolePlatform(message, 'Big Fish Games')).toBeNull();
    }

    expect(shouldCarryActiveConsolePlatform('show me Aloha Solitaire logo', 'Big Fish Games')).toMatchObject({
      platform: 'Big Fish Games',
    });
  });
});
