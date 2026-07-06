# CHUCK-1 R0 Native Config Evidence

Captured on 2026-06-11 for CHUCK-1 R0. These fixtures are evidence only.
They do not authorize R1/R2 renderer work by themselves.

## D7 Disposition (2026-06-11)

Greg ruled in D7 that Gunner owns all light-gun games and Gun Build is outside
Controller Chuck scope. CHUCK-2 therefore removes Chuck's Demul and
Flycast-arcade lanes instead of building the superseded CHUCK-1 R1/R2 native
renderers. These fixtures remain as evidence and future Gunner groundwork:
Demul/Gun Build evidence belongs with Gunner, while non-gun Naomi/Atomiswave
input remains in Wiz's RetroArch canonical-config machinery.

## Main Drive Target State

Checked the Chuck-domain target candidates on the main drive:

```text
missing: W:\Arcade Assistant Master Build\Emulators\Demul
missing: W:\Arcade Assistant Master Build\Emulators\Demul 0.7
missing: W:\Arcade Assistant Master Build\Emulators\Demul 0.7 CDI
missing: W:\Arcade Assistant Master Build\Emulators\Flycast
```

Because those targets are absent, Demul and Flycast native renderer work stays
pending advisor/Greg ruling. Gun Build and RetroArch/Wiz evidence below is not
treated as authoritative for Chuck writes.

## Captured Evidence Files

```text
source: W:\Arcade Assistant Master Build\Gun Build\Emulators\Demul\padDemul.ini
fixture: demul_gun_build_padDemul_input.ini
note: INI-style Demul input sections: JOY, JAMMA, GLOBAL.

source: W:\Arcade Assistant Master Build\Gun Build\Emulators\Flycast\emu.cfg
fixture: flycast_gun_build_emu_cfg_no_input.cfg
note: standalone Flycast cfg exists in Gun Build, but this observed file has window settings only and no input mappings.

source: W:\Arcade Assistant Master Build\Emulators\RetroArch\config\atomiswave_libretro.cfg
fixture: retroarch_flycast_atom_input_excerpt.cfg
note: physically installed RetroArch Flycast-core config contains RetroArch input_* keys.

source: W:\Arcade Assistant Master Build\Arcade Assistant Local\.aa\state\wiz\canonical_configs\sammy_atomiswave.cfg
source: W:\Arcade Assistant Master Build\Arcade Assistant Local\.aa\state\wiz\canonical_configs\sega_naomi.cfg
fixture: wiz_flycast_appendconfigs_sanitized.cfg
note: LaunchBox uses these Wiz-owned appendconfigs with RetroArch flycast_libretro for Naomi/Atomiswave.
```

## Launch Evidence

LaunchBox `Data\Emulators.xml` shows Naomi/Atomiswave platforms under the
RetroArch emulator entry using the Flycast libretro core:

```text
Sammy Atomiswave:
-L "cores\flycast_libretro.dll" -f --appendconfig "W:\Arcade Assistant Master Build\Arcade Assistant Local\.aa\state\wiz\canonical_configs\sammy_atomiswave.cfg"

Sega Naomi:
-L "cores\flycast_libretro.dll" -f --appendconfig "W:\Arcade Assistant Master Build\Arcade Assistant Local\.aa\state\wiz\canonical_configs\sega_naomi.cfg"

Sega Naomi 2:
-L "cores\flycast_libretro.dll" -f
```

LaunchBox also contains Demul entries pointing at absent main-drive paths:

```text
Demul Arcade: ..\Emulators\Demul 0.7\demul.exe
Demul CDI: ..\Emulators\Demul 0.7 CDI\demul.exe
Demul: ..\Emulators\Demul 0.7\demul.exe
```

## Adapter Evidence

`backend/services/adapters/flycast_adapter.py` resolves standalone `flycast`
through `find_emulator_exe("flycast")`.

`backend/services/adapters/retroarch_adapter.py` maps these platforms to
RetroArch Flycast:

```python
"Sega Naomi": {"instance": "retroarch", "core": "flycast_libretro.dll"}
"Sammy Atomiswave": {"instance": "retroarch", "core": "flycast_libretro.dll"}
```

## Existing Generic Patch Before State

This is what `_generic_patch` currently produces for the standard Chuck sample
mapping shape. These keys are the before-state gap: they are generic Chuck keys,
not proven Demul or Flycast-native grammar.

```text
P1_BUTTON1 = "JOY1_BUTTON1"
P1_BUTTON2 = "JOY1_BUTTON2"
P1_BUTTON3 = "JOY1_BUTTON3"
P1_COIN = "JOY1_BUTTON7"
P1_DOWN = "JOY1_YAXIS_POS"
P1_LEFT = "JOY1_XAXIS_NEG"
P1_RIGHT = "JOY1_XAXIS_POS"
P1_START = "JOY1_BUTTON8"
P1_UP = "JOY1_YAXIS_NEG"
P2_BUTTON1 = "JOY2_BUTTON1"
P2_BUTTON2 = "JOY2_BUTTON2"
P2_BUTTON3 = "JOY2_BUTTON3"
P2_COIN = "JOY2_BUTTON7"
P2_DOWN = "JOY2_YAXIS_POS"
P2_LEFT = "JOY2_XAXIS_NEG"
P2_RIGHT = "JOY2_XAXIS_POS"
P2_START = "JOY2_BUTTON8"
P2_UP = "JOY2_YAXIS_NEG"
```
