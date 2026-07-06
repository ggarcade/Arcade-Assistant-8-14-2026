# LoRa Platform Launch Matrix

Generated: 2026-06-30

Purpose: production checklist for LoRa platform-by-platform launch verification. Counts and sample titles came from the live LaunchBox endpoints with `exclude_lora_specialized=true`. A row is not production-cleared until routing, launch, and visual/bezel state are verified on the cabinet.

## Acceptance Rules

- LoRa must canonicalize platform aliases before fuzzy title matching.
- A named platform must filter candidates before clarification.
- A platform-scoped single match or high-confidence fuzzy match should launch.
- Failures must be visible and specific; no silent fallback into the wrong emulator or LaunchBox shell.
- Visual/bezel/camera success is not claimed until the cabinet view confirms it.

## Matrix

| Pass | Platform | Games | Sample title | Expected lane | Alias focus | Verification status |
| --- | --- | ---: | --- | --- | --- | --- |
| 0 | Arcade MAME | 2607 | '88 Games | MAME direct | arcade, mame | Preserve known-good, re-check |
| 0 | Atari 2600 | 664 | 2005 MiniGame MultiCart | RetroArch direct | 2600, atari 2600, vcs | Preserve known-good, re-check |
| 0 | Atari 7800 | 60 | 32 in 1 | RetroArch direct | 7800, atari 7800 | Preserve known-good, re-check |
| 0 | Atari Jaguar | 54 | AirCars | RetroArch direct | jaguar, atari jaguar | Needs sampled verification |
| 0 | Atari Lynx | 75 | A.P.B.: All Points Bulletin | RetroArch direct | lynx, atari lynx | Needs sampled verification |
| 0 | NEC TurboGrafx-16 | 108 | Aero Blasters | RetroArch direct | tg16, pc engine | Needs sampled verification |
| 0 | Nintendo DS | 78 | 0026: Pokemon Dash | RetroArch/direct adapter | ds, nintendo ds | Needs sampled verification |
| 0 | Nintendo Entertainment System | 888 | 10-Yard Fight | RetroArch direct | nes, nintendo | Preserve known-good, re-check |
| 0 | Nintendo Game Boy | 860 | A-mazing Tater | RetroArch direct | game boy, gb | Needs sampled verification |
| 0 | Nintendo Game Boy Advance | 1069 | 007: NightFire | RetroArch direct | gba | Needs sampled verification |
| 0 | Sega 32X | 35 | After Burner | RetroArch direct | 32x, sega 32x | Needs sampled verification |
| 0 | Sega Genesis | 757 | 10 Super Jogos | RetroArch direct | genesis, mega drive | Preserve known-good, re-check |
| 0 | Super Nintendo Entertainment System | 768 | 2020 Super Baseball | RetroArch direct | snes, super nintendo | Preserve known-good, re-check |
| 1 | Nintendo GameCube | 51 | Animal Crossing | Dolphin direct | gamecube, game cube, gcn | First non-RetroArch lane |
| 2 | Sony PSP | 97 | Activision Hits Remixed | PPSSPP direct | psp, sony psp, playstation portable | First scale lane |
| 2 | Sony PSP Minis | 307 | 1000 Tiny Claws | PPSSPP direct | psp minis, playstation minis | Keep distinct from base PSP |
| 3 | Sony Playstation | 71 | Alundra | DuckStation/direct adapter | ps1, psx | Needs sampled verification |
| 3 | Sony Playstation 2 | 44 | Batman Begins | PCSX2 direct | ps2, playstation 2 | Existing direct-only guard, re-check |
| 3 | Sony Playstation 3 | 18 | Afro Samurai | RPCS3 direct | ps3, playstation 3 | Needs sampled verification |
| 3 | Nintendo Wii U | 21 | Bayonetta | Cemu direct | wii u, wiiu | Needs sampled verification |
| 3 | Sega Dreamcast | 333 | 18 Wheeler: American Pro Trucker | ReDream direct | dreamcast, sega dreamcast, dc | Parser/direct-only contract locked; needs live visual/bezel verification |
| 3 | Sega Naomi | 84 | 18 Wheeler: American Pro Trucker | Flycast/direct arcade adapter | naomi, sega naomi | Needs sampled verification |
| 3 | Sammy Atomiswave | 18 | Animal Basket | Flycast/direct arcade adapter | atomiswave | Needs sampled verification |
| 3 | Sega Model 2 | 23 | Cyber Troopers Virtual-On | Model 2 direct | model 2, sega model 2 | Needs sampled verification |
| 3 | Sega Model 3 | 17 | Daytona USA 2 | Supermodel direct | model 3, sega model 3 | Needs sampled verification |
| 4 | Nintendo Switch | 1 | Mario Kart 8 Deluxe | Ryujinx/Yuzu direct | switch, nintendo switch | Single-title lane |
| 4 | Pinball FX2 | 60 | Andromeda | Pinball FX lane | pinball fx2 | Needs launch-path verification |
| 4 | Pinball FX3 | 92 | Alien Isolation | Pinball FX lane | pinball fx3 | Needs launch-path verification |

## First Live Commands

- `Launch F-Zero GameCube`
- `Launch Tekken 6 PSP`
- `Launch God of War PlayStation Portable`
- `Launch History Ice Road Truckers PSP Minis`
- `Launch Sonic Adventure Dreamcast`
- `Launch Crazy Taxi DC`
- `Launch Soulcalibur Sega Dreamcast`
- After each launch: verify correct title, emulator process, visual output, bezel state, and LoRa post-launch context.
