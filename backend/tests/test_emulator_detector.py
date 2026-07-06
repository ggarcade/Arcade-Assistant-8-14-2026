import xml.etree.ElementTree as ET

from backend.services.emulator_detector import EmulatorDetector


def test_platform_mapping_parses_auto_extract_true():
    elem = ET.fromstring(
        """
<EmulatorPlatform>
  <Emulator>retroarch-controller-id</Emulator>
  <Platform>Nintendo DS</Platform>
  <CommandLine>-L "cores\\desmume_libretro.dll" -f</CommandLine>
  <Default>true</Default>
  <M3uDiscLoadEnabled>false</M3uDiscLoadEnabled>
  <AutoExtract>true</AutoExtract>
</EmulatorPlatform>
""".strip()
    )

    mapping = EmulatorDetector._parse_platform_mapping(elem)

    assert mapping is not None
    assert mapping.platform == "Nintendo DS"
    assert mapping.emulator_id == "retroarch-controller-id"
    assert mapping.command_line == '-L "cores\\desmume_libretro.dll" -f'
    assert mapping.is_default is True
    assert mapping.auto_extract is True


def test_platform_mapping_defaults_auto_extract_false_when_missing():
    elem = ET.fromstring(
        """
<EmulatorPlatform>
  <Emulator>retroarch-controller-id</Emulator>
  <Platform>Atari Jaguar</Platform>
  <CommandLine>-L "cores\\virtualjaguar_libretro.dll" -f</CommandLine>
  <Default>true</Default>
</EmulatorPlatform>
""".strip()
    )

    mapping = EmulatorDetector._parse_platform_mapping(elem)

    assert mapping is not None
    assert mapping.platform == "Atari Jaguar"
    assert mapping.auto_extract is False
