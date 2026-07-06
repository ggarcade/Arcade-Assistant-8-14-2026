# Dewey Knowledge Base Handoff - 2026-06-28

## Source Of Truth

Dewey's knowledge coverage is based on:

`W:\Arcade Assistant Master Build\Dewey Images Artwork for Arcade Assistant General Questions`

LaunchBox XML remains the playable/install truth only. It must not be used as the completeness source for Dewey's historical knowledge coverage, because the installed ROM set is intentionally incomplete.

## What Was Completed

The archive-only Dewey contract pattern was applied across the classic computer, console, handheld, add-on, digital-store, and small-system shelves that were clean enough to wire directly.

Major platform families completed in this run included:

- Commodore 64, Commodore Amiga, Commodore Amiga CD32, Commodore CDTV.
- Microsoft MS-DOS, Microsoft Windows 3.x, Microsoft MSX, Microsoft MSX2, Microsoft MSX2+.
- Atari ST, Atari Jaguar, Atari 8-Bit, Atari 5200.
- Apple II, Sinclair ZX Spectrum, Amstrad CPC, Sharp X68000, Tandy TRS-80 Color Computer.
- NEC TurboGrafx-CD, NEC PC-FX, NEC SuperGrafx.
- Sega Master System, Game Gear, Sega CD, Sega Saturn, Sega SG-1000, Sega ST-V, Sega SC-3000.
- Nintendo 64, Nintendo 64 DD, Nintendo DS, Game Boy Color, Wii, WiiWare, Wii U Ware, Wii U VC, Switch, Famicom Disk System, Super Game Boy, Game & Watch, Virtual Boy, Pokemon Mini.
- Sony Playstation 3 Ware.
- Microsoft Xbox, Microsoft Xbox 360.
- ColecoVision, WonderSwan, WonderSwan Color, Mattel Intellivision, Panasonic 3DO, Philips CD-i, Magnavox Odyssey 2, GCE Vectrex, SNK Neo Geo CD, SNK Neo Geo Pocket, SNK Neo Geo Pocket Color, SNES CD, Watara Supervision, GamePark 32, Gamate, Taito Type X, Taito Type X2.

The final "remaining ready" batch added these 26 shelves in one shared contract pass:

- Philips CD-i
- Atari 8-Bit
- Atari 5200
- Magnavox Odyssey 2
- Nintendo Famicom Disk System
- GCE Vectrex
- SNK Neo Geo CD
- Sega SG-1000
- Nintendo Virtual Boy
- Sony Playstation 3 Ware
- Nintendo Super Game Boy
- Nintendo Game & Watch
- NEC PC-FX
- SNK Neo Geo Pocket Color
- Taito Type X
- Sega ST-V
- SNK Neo Geo Pocket
- SNES CD
- Commodore CDTV
- Watara Supervision
- Nintendo Pokemon Mini
- Taito Type X2
- GamePark 32
- Sega SC-3000
- Gamate
- NEC SuperGrafx

## How It Was Done

The repeated contract pattern was:

- Add strict aliases so user wording locks to the intended archive shelf.
- Preserve archive-only truth fields: `mediaOnlyArchiveMatch: true`, `playableMetadata: false`, `knowledgeStatus: archive_only`, and `playableStatus: not_installed`.
- Keep adjacent shelves separate with exclusions, especially for family overlaps like MSX/MSX2/MSX2+, Wii/WiiWare/Wii U Ware/Wii U VC, WonderSwan/WonderSwan Color, N64/64DD, Type X/Type X2, and Neo Geo Pocket/Neo Geo Pocket Color.
- Use each platform's actual media shape for broad gallery ordering.
- Honor explicit media requests only when that media type exists.
- Add title cleanup for region/year/disk suffixes, punctuation-heavy names, trailing articles, and archive naming variants.
- Add or extend audit scripts so each shelf can be checked directly against the Dewey archive index with `--archive-only`.

The final batch was consolidated through:

- `shared/deweyReadyArchivePlatforms.js`
- `gateway/services/deweyPlatformContracts.js`
- `gateway/services/deweySearchV2.js`
- `gateway/services/launchboxIndex.js`
- `frontend/src/panels/dewey/deweyMediaUtils.js`
- `frontend/src/panels/dewey/DeweyPanel.jsx`
- `scripts/audit-nes-media.js`
- `package.json`

Tests added or updated for the final batch:

- `gateway/tests/dewey_ready_archive_platform_contracts.spec.js`
- `gateway/tests/dewey_search_v2.spec.js`
- `frontend/src/panels/dewey/__tests__/deweyReadyArchiveContracts.test.js`

## Verification Already Run

Final batch verification passed:

- `node --check` on changed JS files.
- Targeted Jest over ready archive resolver/Search V2/frontend contracts: 3 suites passed, 55 ready-platform tests passed.
- `npm run build:frontend` passed.
- All 26 new final-batch `audit:*media` scripts passed.

Some audit warnings are expected where sample titles are generic or sparse. Those warnings showed Dewey refusing cross-platform fallback rather than borrowing media from the wrong platform.

## What Is Still Left

The clean archive-only system pass is effectively complete. The remaining folders are not the same kind of work.

High-value remaining platform work:

- `Sony PSP` - 3,641 archive files, LaunchBox XML exists. This should be a playable/XML-aware media hardening pass, not archive-only.
- `Nintendo Wii U` - 2,230 archive files, LaunchBox XML exists. This should be a playable/XML-aware media hardening pass.
- `Sony Playstation Minis` - 1,356 archive files. Needs a careful naming decision because the repo also has `Sony PSP Minis` behavior.

Deferred messy/runtime buckets:

- `Future Pinball`
- `GOG.com`
- `teknoparrot`
- `PC GAMES`
- `DOS Box`
- `Windows`
- `ScummVM`
- `OpenBOR`
- `Big Fish Games`

Playlist/filter buckets that need playlist-aware behavior instead of normal platform contracts:

- `MAME 4 Players`
- `MAME Kids`
- `HBMAME`
- `Arcade Shmups`

Arcade hardware or board-family shelves needing custom rules:

- `Capcom Play System`
- `Capcom Play System II`
- `Capcom Play System III`
- `Sega Model 1`
- `Sega Model 2`
- `Sega Model 3`
- `Sega Naomi`
- `Sammy Atomiswave`
- `Daphne`
- `American Laser Games`

Thin or low-priority shelves:

- `Sega Triforce`
- `Casio PV-2000`
- `SNK Neo Geo AES`
- `Konix Multi-System`
- tiny duplicate/naming shelves such as `PS3` and `Xbox 360`

## Recommended Next Order

1. Review and commit the current Dewey knowledge-base changes.
2. Run a short live UI smoke test on a few archive-only platforms from different families.
3. Decide whether the next phase is playable platform hardening or runtime-bucket support.
4. If continuing platform hardening, do `Sony PSP`, then `Nintendo Wii U`, then resolve `Sony Playstation Minis` versus `Sony PSP Minis`.
5. If moving to runtime buckets, start with `Future Pinball`, then `GOG.com`, then `teknoparrot`.

## Important Cautions

- Do not claim archive-only shelves are playable unless matching LaunchBox XML/install proof exists.
- Do not use LaunchBox as the completeness source for Dewey's historical knowledge.
- Do not rebuild generated indexes casually. The current work used the existing Dewey image index.
- The command to rebuild the Dewey image index from the artwork archive is:

```powershell
python tools/build_dewey_image_index.py
```

- `backend/data/dewey_knowledge_index.json` was not regenerated in the final batch.
- `npm run build:frontend` regenerated hashed files under `frontend/dist`; those should be reviewed intentionally during commit prep.
- The worktree had unrelated dirty files before this handoff. Do not blindly stage everything unless that is the explicit commit strategy.

## Quick Resume Commands

```powershell
git status --short
node --experimental-vm-modules node_modules/jest/bin/jest.js --runInBand gateway/tests/dewey_ready_archive_platform_contracts.spec.js gateway/tests/dewey_search_v2.spec.js frontend/src/panels/dewey/__tests__/deweyReadyArchiveContracts.test.js --testNamePattern "ready archive|filters ready"
npm run build:frontend
```
