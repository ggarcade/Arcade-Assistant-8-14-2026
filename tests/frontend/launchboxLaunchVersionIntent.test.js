import { describe, expect, it } from '@jest/globals'
import {
  extractLaunchPlatformSuffix,
  isIncompletePlatformOnlyLaunchTitle,
  parseVersionedLaunchIntent,
} from '../../frontend/src/panels/launchbox/launchVersionIntent.js'

describe('LoRa launch version intent parsing', () => {
  it('parses explicit platform-version title requests', () => {
    expect(parseVersionedLaunchIntent('Play the Genesis version of Pac-Man')).toEqual({
      title: 'Pac-Man',
      platform: 'Sega Genesis',
    })
    expect(parseVersionedLaunchIntent('I want to play the arcade version of Pac-Man')).toEqual({
      title: 'Pac-Man',
      platform: 'Arcade MAME',
    })
  })

  it('parses title-on-platform wording', () => {
    expect(parseVersionedLaunchIntent('Play Pac-Man on Genesis')).toEqual({
      title: 'Pac-Man',
      platform: 'Sega Genesis',
    })
    expect(parseVersionedLaunchIntent('Launch Castlevania for PSP')).toEqual({
      title: 'Castlevania',
      platform: 'Sony PSP',
    })
    expect(parseVersionedLaunchIntent('Play God of War PlayStation Portable')).toEqual({
      title: 'God of War',
      platform: 'Sony PSP',
    })
    expect(parseVersionedLaunchIntent('Launch History Ice Road Truckers PSP Minis')).toEqual({
      title: 'History Ice Road Truckers',
      platform: 'Sony PSP Minis',
    })
    expect(parseVersionedLaunchIntent('Launch Demon Attack from 2600')).toEqual({
      title: 'Demon Attack',
      platform: 'Atari 2600',
    })
    expect(extractLaunchPlatformSuffix('Pac-Man mega drive')).toEqual({
      title: 'Pac-Man',
      platform: 'Sega Genesis',
    })
    expect(extractLaunchPlatformSuffix('Castlevania PSP')).toEqual({
      title: 'Castlevania',
      platform: 'Sony PSP',
    })
    expect(extractLaunchPlatformSuffix('F-Zero GameCube')).toEqual({
      title: 'F-Zero',
      platform: 'Nintendo GameCube',
    })
    expect(parseVersionedLaunchIntent('Launch Sonic Adventure Dreamcast')).toEqual({
      title: 'Sonic Adventure',
      platform: 'Sega Dreamcast',
    })
    expect(parseVersionedLaunchIntent('Launch Crazy Taxi DC')).toEqual({
      title: 'Crazy Taxi',
      platform: 'Sega Dreamcast',
    })
    expect(extractLaunchPlatformSuffix('Soulcalibur Sega Dreamcast')).toEqual({
      title: 'Soulcalibur',
      platform: 'Sega Dreamcast',
    })
  })

  it('does not turn platform-only follow-ups into literal titles', () => {
    const suffix = extractLaunchPlatformSuffix('the arcade version')

    expect(isIncompletePlatformOnlyLaunchTitle(suffix.title, suffix.platform)).toBe(true)
    expect(parseVersionedLaunchIntent('Play the Atari version')).toBeNull()
  })
})
