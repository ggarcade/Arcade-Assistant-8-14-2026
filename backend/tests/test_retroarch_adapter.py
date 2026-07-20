from types import SimpleNamespace
from pathlib import Path
import zipfile

from backend.services.adapters import retroarch_adapter


def test_nintendo_entertainment_system_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "nestopia_libretro.dll"
    rom = (
        tmp_path
        / "Console ROMs"
        / "Nintendo Entertainment System"
        / "roms"
        / "Super Mario Bros. (World).zip"
    )
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Nintendo Entertainment System",
        application_path=r"..\Console ROMs\Nintendo Entertainment System\roms\Super Mario Bros. (World).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["args"][-1] == str(rom)
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]
    assert not (tmp_path / "state").exists()


def test_game_boy_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "gambatte_libretro.dll"
    rom = tmp_path / "Console ROMs" / "Nintendo Game Boy" / "roms" / "DuckTales (USA).zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Nintendo Game Boy",
        application_path=r"..\Console ROMs\Nintendo Game Boy\roms\DuckTales (USA).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    # Handhelds are overlay-disabled (Greg, 2026-07-19): launches append a
    # clearing override so instance/core-saved bezels cannot occlude the game.
    append_index = resolved["args"].index("--appendconfig")
    platform_cfg = Path(resolved["args"][append_index + 1])
    assert platform_cfg == tmp_path / "state" / "wiz" / "canonical_configs" / "nintendo_game_boy.cfg"
    content = platform_cfg.read_text(encoding="utf-8")
    assert 'input_overlay = ""' in content
    assert 'input_overlay_enable = "false"' in content
    assert 'input_overlay_enable = "true"' not in content


def test_game_boy_advance_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "vba_next_libretro.dll"
    rom = (
        tmp_path
        / "Console ROMs"
        / "Nintendo Game Boy Advance"
        / "roms"
        / "Pokemon - Emerald Version (USA, Europe).zip"
    )
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Nintendo Game Boy Advance",
        application_path=(
            r"..\Console ROMs\Nintendo Game Boy Advance\roms"
            r"\Pokemon - Emerald Version (USA, Europe).zip"
        ),
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert resolved["args"][-1] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert resolved["extracted_root"] is None
    append_index = resolved["args"].index("--appendconfig")
    platform_cfg = Path(resolved["args"][append_index + 1])
    assert platform_cfg == tmp_path / "state" / "wiz" / "canonical_configs" / "nintendo_game_boy_advance.cfg"
    content = platform_cfg.read_text(encoding="utf-8")
    assert 'input_overlay = ""' in content
    assert 'input_overlay_enable = "false"' in content


def test_game_boy_color_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "gambatte_libretro.dll"
    rom = tmp_path / "Console ROMs" / "Nintendo Game Boy Color" / "roms" / "Test Game.gbc"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Nintendo Game Boy Color",
        application_path=r"..\Console ROMs\Nintendo Game Boy Color\roms\Test Game.gbc",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    append_index = resolved["args"].index("--appendconfig")
    platform_cfg = Path(resolved["args"][append_index + 1])
    assert platform_cfg == tmp_path / "state" / "wiz" / "canonical_configs" / "nintendo_game_boy_color.cfg"
    content = platform_cfg.read_text(encoding="utf-8")
    assert 'input_overlay = ""' in content
    assert 'input_overlay_enable = "false"' in content


def test_atari_2600_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "stella_libretro.dll"
    rom = tmp_path / "Console ROMs" / "Atari 2600" / "roms" / "Adventure (USA).zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Atari 2600",
        application_path=r"..\Console ROMs\Atari 2600\roms\Adventure (USA).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]
    assert not (tmp_path / "state").exists()


def test_atari_7800_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "prosystem_libretro.dll"
    rom = tmp_path / "Console ROMs" / "Atari 7800" / "roms" / "Impossible Mission (USA).7z"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Atari 7800",
        application_path=r"..\Console ROMs\Atari 7800\roms\Impossible Mission (USA).7z",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]
    assert not (tmp_path / "state").exists()


def test_atari_jaguar_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "virtualjaguar_libretro.dll"
    rom = tmp_path / "Console ROMs" / "Atari Jaguar" / "roms" / "Doom (World).zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Atari Jaguar",
        application_path=r"..\Console ROMs\Atari Jaguar\roms\Doom (World).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]
    assert not (tmp_path / "state").exists()


def test_nintendo_ds_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "desmume_libretro.dll"
    rom = tmp_path / "Console ROMs" / "nds" / "Nostalgia (USA).zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Nintendo DS",
        application_path=r"..\Console ROMs\nds\Nostalgia (USA).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    append_index = resolved["args"].index("--appendconfig")
    platform_cfg = Path(resolved["args"][append_index + 1])
    assert platform_cfg == tmp_path / "state" / "wiz" / "canonical_configs" / "nintendo_ds.cfg"
    content = platform_cfg.read_text(encoding="utf-8")
    assert 'input_overlay = ""' in content
    assert 'input_overlay_enable = "false"' in content


def test_nintendo_ds_autoextract_uses_extracted_nds_from_launchbox_mapping(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("AA_TMP_DIR", str(tmp_path / "aa_tmp"))

    launchbox = tmp_path / "LaunchBox"
    exe = (
        launchbox
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "desmume_libretro.dll"
    rom = tmp_path / "Console ROMs" / "nds" / "Nostalgia (USA).zip"
    data_dir = launchbox / "Data"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    data_dir.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    with zipfile.ZipFile(rom, "w") as archive:
        archive.writestr("Nostalgia (USA).nds", b"nds")
    (data_dir / "Emulators.xml").write_text(
        """
<LaunchBox>
  <EmulatorPlatform>
    <Emulator>retroarch-controller-id</Emulator>
    <Platform>Nintendo DS</Platform>
    <CommandLine>-L "cores\\desmume_libretro.dll" -f</CommandLine>
    <Default>true</Default>
    <M3uDiscLoadEnabled>false</M3uDiscLoadEnabled>
    <AutoExtract>true</AutoExtract>
  </EmulatorPlatform>
  <Emulator>
    <ApplicationPath>Emulators\\RetroArch\\RetroArch-Controller\\retroarch.exe</ApplicationPath>
    <CommandLine />
    <ID>retroarch-controller-id</ID>
    <Title>Retroarch-Controller</Title>
    <AutoExtract>false</AutoExtract>
  </Emulator>
</LaunchBox>
""".strip(),
        encoding="utf-8",
    )

    game = SimpleNamespace(
        platform="Nintendo DS",
        application_path=r"..\Console ROMs\nds\Nostalgia (USA).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    extracted_root = resolved["extracted_root"]
    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["romfile"].endswith("Nostalgia (USA).nds")
    assert resolved["romfile"] != str(rom.resolve())
    assert extracted_root
    assert str(extracted_root).startswith(str(tmp_path / "aa_tmp"))
    assert resolved["args"][-1] == resolved["romfile"]
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    append_index = resolved["args"].index("--appendconfig")
    platform_cfg = Path(resolved["args"][append_index + 1])
    assert platform_cfg == tmp_path / "state" / "wiz" / "canonical_configs" / "nintendo_ds.cfg"
    content = platform_cfg.read_text(encoding="utf-8")
    assert 'input_overlay = ""' in content
    assert 'input_overlay_enable = "false"' in content


def test_nec_turbografx_16_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "mednafen_pce_fast_libretro.dll"
    rom = tmp_path / "Console ROMs" / "NEC TurboGrafx-16" / "roms" / "Blazing Lazers (USA).zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="NEC TurboGrafx-16",
        application_path=r"..\Console ROMs\NEC TurboGrafx-16\roms\Blazing Lazers (USA).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]
    assert not (tmp_path / "state").exists()


def test_sega_genesis_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "genesis_plus_gx_libretro.dll"
    rom = tmp_path / "Console ROMs" / "megadrive" / "Sonic The Hedgehog (USA, Europe).zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Sega Genesis",
        application_path=r"..\Console ROMs\megadrive\Sonic The Hedgehog (USA, Europe).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]
    assert not (tmp_path / "state").exists()


def test_non_ds_retroarch_platform_keeps_zip_with_launchbox_autoextract_mapping(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("AA_TMP_DIR", str(tmp_path / "aa_tmp"))

    launchbox = tmp_path / "LaunchBox"
    exe = (
        launchbox
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "genesis_plus_gx_libretro.dll"
    rom = tmp_path / "Console ROMs" / "megadrive" / "Sonic The Hedgehog (USA, Europe).zip"
    data_dir = launchbox / "Data"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    data_dir.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")
    (data_dir / "Emulators.xml").write_text(
        """
<LaunchBox>
  <EmulatorPlatform>
    <Emulator>retroarch-controller-id</Emulator>
    <Platform>Sega Genesis</Platform>
    <CommandLine>-L "cores\\genesis_plus_gx_libretro.dll" -f</CommandLine>
    <Default>true</Default>
    <AutoExtract>true</AutoExtract>
  </EmulatorPlatform>
  <Emulator>
    <ApplicationPath>Emulators\\RetroArch\\RetroArch-Controller\\retroarch.exe</ApplicationPath>
    <ID>retroarch-controller-id</ID>
    <Title>Retroarch-Controller</Title>
  </Emulator>
</LaunchBox>
""".strip(),
        encoding="utf-8",
    )

    game = SimpleNamespace(
        platform="Sega Genesis",
        application_path=r"..\Console ROMs\megadrive\Sonic The Hedgehog (USA, Europe).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["romfile"] == str(rom.resolve())
    assert resolved["args"][-1] == str(rom.resolve())
    assert resolved["extracted_root"] is None
    assert not (tmp_path / "aa_tmp").exists()
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]


def test_sega_master_system_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "genesis_plus_gx_libretro.dll"
    rom = tmp_path / "Console ROMs" / "Sega Master System" / "roms" / "Test Game.zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Sega Master System",
        application_path=r"..\Console ROMs\Sega Master System\roms\Test Game.zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]
    assert not (tmp_path / "state").exists()


def test_sega_32x_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "picodrive_libretro.dll"
    rom = tmp_path / "Console ROMs" / "Sega 32X" / "roms" / "Mortal Kombat II (Japan, USA).zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Sega 32X",
        application_path=r"..\Console ROMs\Sega 32X\roms\Mortal Kombat II (Japan, USA).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]
    assert not (tmp_path / "state").exists()


def test_sega_naomi_uses_retroarch_flycast_with_zipped_rom_and_overlay(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = tmp_path / "Emulators" / "RetroArch" / "retroarch.exe"
    core = exe.parent / "cores" / "flycast_libretro.dll"
    overlay = exe.parent / "overlays" / "Naomi.cfg"
    rom = tmp_path / "LaunchBox" / "Games" / "Sega Naomi" / "mvsc2.zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    overlay.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    overlay.write_text("overlays = 1\n", encoding="utf-8")
    rom.write_text("fake zipped Naomi ROM", encoding="utf-8")
    monkeypatch.setattr(retroarch_adapter.EmulatorPaths, "retroarch", staticmethod(lambda: exe))

    game = SimpleNamespace(
        platform="Sega Naomi",
        application_path=r"Games\Sega Naomi\mvsc2.zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert resolved["args"][-1] == str(rom.resolve())
    assert "-L" in resolved["args"]
    assert str(core) in resolved["args"]
    assert "-f" in resolved["args"]
    assert resolved["extracted_root"] is None
    assert "--appendconfig" in resolved["args"]
    append_index = resolved["args"].index("--appendconfig")
    append_cfg = Path(resolved["args"][append_index + 1])
    assert append_cfg.exists()
    content = append_cfg.read_text(encoding="utf-8")
    overlay_text = str(overlay).replace("\\", "/")
    assert f'input_overlay = "{overlay_text}"' in content


def test_super_nintendo_uses_canonical_retroarch_controller_stack(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "snes9x_libretro.dll"
    rom = tmp_path / "Console ROMs" / "snes" / "MLBPA Baseball (USA).zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Super Nintendo Entertainment System",
        application_path=r"..\Console ROMs\snes\MLBPA Baseball (USA).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert resolved["cwd"] == str(exe.parent)
    assert resolved["romfile"] == str(rom.resolve())
    assert "-f" in resolved["args"]
    assert "--config" not in resolved["args"]
    assert "--appendconfig" not in resolved["args"]
    assert not (tmp_path / "state").exists()


def test_super_nintendo_canonical_stack_appends_existing_platform_overlay(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    monkeypatch.delenv("LAUNCHBOX_ROOT", raising=False)
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))

    exe = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "RetroArch"
        / "RetroArch-Controller"
        / "retroarch.exe"
    )
    core = exe.parent / "cores" / "snes9x_libretro.dll"
    overlay = exe.parent / "overlays" / "Super-Nintendo-Entertainment-System.cfg"
    rom = tmp_path / "Console ROMs" / "snes" / "Super Mario World (USA).zip"
    exe.parent.mkdir(parents=True)
    core.parent.mkdir(parents=True)
    overlay.parent.mkdir(parents=True)
    rom.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    core.write_text("", encoding="utf-8")
    overlay.write_text("overlays = 1\n", encoding="utf-8")
    rom.write_text("", encoding="utf-8")

    game = SimpleNamespace(
        platform="Super Nintendo Entertainment System",
        application_path=r"..\Console ROMs\snes\Super Mario World (USA).zip",
    )
    manifest = {"emulators": {"retroarch": {"flags": ["-f"]}}}

    resolved = retroarch_adapter.resolve(game, manifest)

    assert resolved["exe"] == str(exe)
    assert resolved["core"] == str(core)
    assert "--config" not in resolved["args"]
    append_index = resolved["args"].index("--appendconfig")
    platform_cfg = Path(resolved["args"][append_index + 1])
    assert platform_cfg == tmp_path / "state" / "wiz" / "canonical_configs" / "super_nintendo_entertainment_system.cfg"
    assert resolved["args"][-1] == str(rom.resolve())

    content = platform_cfg.read_text(encoding="utf-8")
    overlay_text = str(overlay).replace("\\", "/")
    assert f'input_overlay = "{overlay_text}"' in content
    assert 'input_overlay_enable = "true"' in content
