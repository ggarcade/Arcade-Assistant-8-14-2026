import { describe, expect, it } from '@jest/globals'
import {
  buildGalleryItemsFromResolveResult,
  isExplicitPlatformTitleRequest,
  isPlatformGameListRequest,
} from '../deweyMediaUtils.js'

describe('Dewey ready archive frontend contracts', () => {
  it('keeps ready archive platform browse requests out of media-card routing', () => {
    expect(isPlatformGameListRequest('Show me Philips CD-i games')).toBe(true)
    expect(isPlatformGameListRequest('Show me Sega ST-V games')).toBe(true)
    expect(isPlatformGameListRequest('Show me NEC SuperGrafx titles')).toBe(true)
    expect(isPlatformGameListRequest('Show me Future Pinball games')).toBe(true)
    expect(isPlatformGameListRequest('Show me FuturePinball titles')).toBe(true)
    expect(isPlatformGameListRequest('Show me GOG.com games')).toBe(true)
    expect(isPlatformGameListRequest('Show me GOG titles')).toBe(true)
    expect(isPlatformGameListRequest('Show me Good Old Games library')).toBe(true)
    expect(isPlatformGameListRequest('Show me DOS Box games')).toBe(true)
    expect(isPlatformGameListRequest('Show me DOSBox titles')).toBe(true)
    expect(isPlatformGameListRequest('Show me DOS Box')).toBe(true)
    expect(isPlatformGameListRequest('Show me Windows games')).toBe(true)
    expect(isPlatformGameListRequest('Show me Windows 10 titles')).toBe(true)
    expect(isPlatformGameListRequest('Show me Windows')).toBe(true)
    expect(isPlatformGameListRequest('Show me PC GAMES games')).toBe(true)
    expect(isPlatformGameListRequest('Show me PC Games library')).toBe(true)
    expect(isPlatformGameListRequest('Show me PCGames titles')).toBe(true)
    expect(isPlatformGameListRequest('Show me TeknoParrot games')).toBe(true)
    expect(isPlatformGameListRequest('Show me TeknoParrot Arcade titles')).toBe(true)
    expect(isPlatformGameListRequest('Show me TeknoParrot Gun Games library')).toBe(true)
    expect(isPlatformGameListRequest('Show me ScummVM games')).toBe(true)
    expect(isPlatformGameListRequest('Show me Scumm VM titles')).toBe(true)
    expect(isPlatformGameListRequest('Show me ScummVM')).toBe(true)
    expect(isPlatformGameListRequest('Show me Pinball FX games')).toBe(false)
    expect(isPlatformGameListRequest('Show me pinball games')).toBe(false)
    expect(isPlatformGameListRequest('Show me GOG Galaxy games')).toBe(false)
    expect(isPlatformGameListRequest('Show me Windows launcher games')).toBe(false)
    expect(isPlatformGameListRequest('Show me Windows store games')).toBe(false)
    expect(isPlatformGameListRequest('Show me DOS Box launcher games')).toBe(false)
    expect(isPlatformGameListRequest('Show me PC Games')).toBe(true)
    expect(isPlatformGameListRequest('Show me PC Gun Games')).toBe(false)
    expect(isPlatformGameListRequest('Show me PC GAMES launcher games')).toBe(false)
    expect(isPlatformGameListRequest('Show me TeknoParrot launcher games')).toBe(false)
    expect(isPlatformGameListRequest('Show me ScummVM launcher games')).toBe(false)
    expect(isPlatformGameListRequest('Show me SCUMM games')).toBe(false)
    expect(isPlatformGameListRequest('Show me VM games')).toBe(false)
    expect(isPlatformGameListRequest('Show me point and click games')).toBe(false)
    expect(isExplicitPlatformTitleRequest('Philips CD-i')).toBe(false)
    expect(isExplicitPlatformTitleRequest('Future Pinball')).toBe(false)
    expect(isExplicitPlatformTitleRequest('GOG.com')).toBe(false)
    expect(isExplicitPlatformTitleRequest('GOG')).toBe(false)
    expect(isExplicitPlatformTitleRequest('Good Old Games')).toBe(false)
    expect(isExplicitPlatformTitleRequest('DOS Box')).toBe(false)
    expect(isExplicitPlatformTitleRequest('DOSBox')).toBe(false)
    expect(isExplicitPlatformTitleRequest('Windows')).toBe(false)
    expect(isExplicitPlatformTitleRequest('PC GAMES')).toBe(false)
    expect(isExplicitPlatformTitleRequest('PCGames')).toBe(false)
    expect(isExplicitPlatformTitleRequest('TeknoParrot')).toBe(false)
    expect(isExplicitPlatformTitleRequest('TeknoParrot Arcade')).toBe(false)
    expect(isExplicitPlatformTitleRequest('ScummVM')).toBe(false)
    expect(isExplicitPlatformTitleRequest('Scumm VM')).toBe(false)
  })

  it('treats ready archive title plus platform wording as explicit title requests', () => {
    expect(isExplicitPlatformTitleRequest('The 7th Guest Philips CD-i')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Dai Makaimura NEC SuperGrafx')).toBe(true)
    expect(isExplicitPlatformTitleRequest('astrass Sega ST-V')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Black Pyramid Future Pinball')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Bad Cats FuturePinball')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Baldurs Gate GOG.com')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Arcanum GOG')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Beneath a Steel Sky Good Old Games')).toBe(true)
    expect(isExplicitPlatformTitleRequest('10th Frame DOS Box')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Abuse DOSBox')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Ben10 Windows')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Batman Arkham Asylum GOTY Edition Windows 10')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Devil May Cry 4 PC GAMES')).toBe(true)
    expect(isExplicitPlatformTitleRequest('GRID PC Games')).toBe(true)
    expect(isExplicitPlatformTitleRequest("Assassin's Creed PCGames")).toBe(true)
    expect(isExplicitPlatformTitleRequest('Blade Arcus from Shining TeknoParrot')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Battle Fantasia Tekno Parrot')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Aliens Armageddon TeknoParrot Arcade')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Ballistics TeknoParrot Gun Games')).toBe(true)
    expect(isExplicitPlatformTitleRequest('tentacle ScummVM')).toBe(true)
    expect(isExplicitPlatformTitleRequest('samnmax Scumm VM')).toBe(true)
    expect(isExplicitPlatformTitleRequest('3-D Ultra Pinball Windows 3.x')).toBe(true)
    expect(isExplicitPlatformTitleRequest('Pinball FX')).toBe(false)
    expect(isExplicitPlatformTitleRequest('GOG Galaxy')).toBe(false)
    expect(isExplicitPlatformTitleRequest('DOS Box launcher')).toBe(false)
    expect(isExplicitPlatformTitleRequest('Windows launcher')).toBe(false)
    expect(isExplicitPlatformTitleRequest('Windows store')).toBe(false)
    expect(isExplicitPlatformTitleRequest('PC Gun Games')).toBe(false)
    expect(isExplicitPlatformTitleRequest('PC GAMES launcher')).toBe(false)
    expect(isExplicitPlatformTitleRequest('TeknoParrot launcher')).toBe(false)
    expect(isExplicitPlatformTitleRequest('ScummVM launcher')).toBe(false)
    expect(isExplicitPlatformTitleRequest('SCUMM games')).toBe(false)
    expect(isExplicitPlatformTitleRequest('VM games')).toBe(false)
  })

  it('orders ready archive gallery cards by the shared platform media contract', () => {
    const gallery = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'The 7th Guest',
        platform: 'Philips CD-i',
      },
      contextMedia: [
        { kind: 'image', folder: 'Clear Logo', type: 'Clear Logo', url: '/logo.png' },
        { kind: 'image', folder: 'Screenshot - Game Title', type: 'Screenshot - Game Title', url: '/title.png' },
        { kind: 'video', folder: 'Video - Snap', type: 'Video - Snap', url: '/video.mp4', videoUrl: '/video.mp4' },
        { kind: 'image', folder: 'Box - Front', type: 'Box - Front', url: '/box.png' },
      ],
    }, 'show me The 7th Guest Philips CD-i')

    expect(gallery.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Game Title',
      'Clear Logo',
    ])
  })

  it('orders Future Pinball archive cards by box, video, then logo', () => {
    const gallery = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Black Pyramid',
        platform: 'Future Pinball',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
      contextMedia: [
        { kind: 'image', folder: 'Clear Logo', type: 'Clear Logo', url: '/logo.png' },
        { kind: 'video', folder: 'Video - Snap', type: 'Video - Snap', url: '/video.mp4', videoUrl: '/video.mp4' },
        { kind: 'image', folder: 'Box - Front', type: 'Box - Front', url: '/box.png' },
      ],
    }, 'show me Black Pyramid Future Pinball box art')

    expect(gallery.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ])
  })

  it('orders GOG.com archive cards by box, gameplay screenshot, then logo', () => {
    const gallery = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Baldurs Gate',
        platform: 'GOG.com',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
      contextMedia: [
        { kind: 'image', folder: 'Clear Logo', type: 'Clear Logo', url: '/logo.png' },
        { kind: 'image', folder: 'Screenshot - Gameplay', type: 'Screenshot - Gameplay', url: '/gameplay.png' },
        { kind: 'image', folder: 'Box - Front', type: 'Box - Front', url: '/box.png' },
      ],
    }, 'show me Baldurs Gate GOG.com box art')

    expect(gallery.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Screenshot - Gameplay',
      'Clear Logo',
    ])
  })

  it('orders DOS Box archive cards by video, then logo', () => {
    const gallery = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: '10th Frame',
        platform: 'DOS Box',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
      contextMedia: [
        { kind: 'image', folder: 'Clear Logo', type: 'Clear Logo', url: '/logo.png' },
        { kind: 'video', folder: 'Video - Snap', type: 'Video - Snap', url: '/video.flv', videoUrl: '/video.flv' },
      ],
    }, 'show me 10th Frame DOS Box')

    expect(gallery.map(item => item.mediaFolder)).toEqual([
      'Video - Snap',
      'Clear Logo',
    ])
  })

  it('orders ScummVM archive cards by box, video, then logo', () => {
    const gallery = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'tentacle',
        platform: 'ScummVM',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
      contextMedia: [
        { kind: 'image', folder: 'Clear Logo', type: 'Clear Logo', url: '/logo.png' },
        { kind: 'video', folder: 'Video - Snap', type: 'Video - Snap', url: '/video.mp4', videoUrl: '/video.mp4' },
        { kind: 'image', folder: 'Box - Front', type: 'Box - Front', url: '/box.png' },
      ],
    }, 'show me tentacle ScummVM box art')

    expect(gallery.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Clear Logo',
    ])
  })

  it('orders Windows archive cards by box, gameplay screenshot, title screen, logo, then disc', () => {
    const gallery = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Ben10',
        platform: 'Windows',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
      contextMedia: [
        { kind: 'image', folder: 'Disc', type: 'Disc', url: '/disc.png' },
        { kind: 'image', folder: 'Clear Logo', type: 'Clear Logo', url: '/logo.png' },
        { kind: 'image', folder: 'Screenshot - Game Title', type: 'Screenshot - Game Title', url: '/title.png' },
        { kind: 'image', folder: 'Screenshot - Gameplay', type: 'Screenshot - Gameplay', url: '/gameplay.png' },
        { kind: 'image', folder: 'Box - Front', type: 'Box - Front', url: '/box.png' },
      ],
    }, 'show me Ben10 Windows box art')

    expect(gallery.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Screenshot - Gameplay',
      'Screenshot - Game Title',
      'Clear Logo',
      'Disc',
    ])
  })

  it('orders PC GAMES archive cards by box, video, gameplay screenshot, title screen, then logo', () => {
    const gallery = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Devil May Cry 4',
        platform: 'PC GAMES',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
      contextMedia: [
        { kind: 'image', folder: 'Clear Logo', type: 'Clear Logo', url: '/logo.png' },
        { kind: 'image', folder: 'Screenshot - Game Title', type: 'Screenshot - Game Title', url: '/title.png' },
        { kind: 'image', folder: 'Screenshot - Gameplay', type: 'Screenshot - Gameplay', url: '/gameplay.png' },
        { kind: 'video', folder: 'Video - Snap', type: 'Video - Snap', url: '/video.mp4', videoUrl: '/video.mp4' },
        { kind: 'image', folder: 'Box - Front', type: 'Box - Front', url: '/box.png' },
      ],
    }, 'show me Devil May Cry 4 PC GAMES box art')

    expect(gallery.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Video - Snap',
      'Screenshot - Gameplay',
      'Screenshot - Game Title',
      'Clear Logo',
    ])
  })

  it('orders TeknoParrot archive cards by box, 3D box, video, screenshots, logo, and arcade media', () => {
    const gallery = buildGalleryItemsFromResolveResult({
      found: true,
      game: {
        title: 'Blade Arcus from Shining',
        platform: 'TeknoParrot',
        mediaOnlyArchiveMatch: true,
        playableMetadata: false,
      },
      contextMedia: [
        { kind: 'image', folder: 'Arcade - Marquee', type: 'Arcade - Marquee', url: '/marquee.png' },
        { kind: 'image', folder: 'Clear Logo', type: 'Clear Logo', url: '/logo.png' },
        { kind: 'image', folder: 'Screenshot - Gameplay', type: 'Screenshot - Gameplay', url: '/gameplay.png' },
        { kind: 'video', folder: 'Video - Snap', type: 'Video - Snap', url: '/video.mp4', videoUrl: '/video.mp4' },
        { kind: 'image', folder: 'Arcade - Cabinet', type: 'Arcade - Cabinet', url: '/cabinet.png' },
        { kind: 'image', folder: 'Box - 3D', type: 'Box - 3D', url: '/box3d.png' },
        { kind: 'image', folder: 'Box - Front', type: 'Box - Front', url: '/box.png' },
      ],
    }, 'show me Blade Arcus from Shining TeknoParrot box art')

    expect(gallery.map(item => item.mediaFolder)).toEqual([
      'Box - Front',
      'Box - 3D',
      'Video - Snap',
      'Screenshot - Gameplay',
      'Clear Logo',
      'Arcade - Cabinet',
      'Arcade - Marquee',
    ])
  })
})
