from dataclasses import dataclass

from backend.services.encoder_detector import _build_topology_boards_from_nodes


@dataclass
class FakePnpNode:
    DeviceID: str
    Name: str = "Xbox 360 Controller for Windows"
    Manufacturer: str = "Microsoft"


def test_two_xinput_interfaces_promote_pactotech_2000t():
    nodes = [
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\C&3FF580F&0&00"),
        FakePnpNode(r"HID\VID_045E&PID_028E&IG_00\D&185F88E7&0&0000"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_01\C&3FF580F&0&01"),
        FakePnpNode(r"HID\VID_045E&PID_028E&IG_01\D&35A06C2C&0&0000"),
        FakePnpNode(r"USB\VID_045E&PID_028E\05DAFF353246363043258234"),
    ]

    boards = _build_topology_boards_from_nodes(nodes)

    assert len(boards) == 1
    board = boards[0]
    assert board["name"] == "PactoTech 2000T"
    assert board["board_type"] == "Pacto_2000T"
    assert board["players"] == 2
    assert board["vid_pid"] == "045e:028e"
    assert board["xinput_interfaces"] == ["IG_00", "IG_01"]
    assert board["confidence"] == 0.98
    assert board["detection_source"] == "windows_pnp_xinput_topology"
    assert board["usb_descriptor"]["product_string"] == "Xbox 360 Controller for Windows"
    assert board["usb_descriptor"]["windows_descriptor"] == "Xbox 360 Controller for Windows"


def test_four_xinput_interfaces_promote_pactotech_4000t():
    nodes = [
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\C&777777&0&00"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_01\C&777777&0&01"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_02\C&777777&0&02"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_03\C&777777&0&03"),
    ]

    boards = _build_topology_boards_from_nodes(nodes)

    assert len(boards) == 1
    assert boards[0]["name"] == "PactoTech 4000T"
    assert boards[0]["board_type"] == "Pacto_4000T"
    assert boards[0]["players"] == 4


def test_single_xinput_interface_is_generic_not_pactotech():
    nodes = [
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\C&777777&0&00"),
    ]

    boards = _build_topology_boards_from_nodes(nodes)

    assert len(boards) == 1
    board = boards[0]
    # A lone XInput interface is NOT a multi-player PactoTech topology, so it
    # must fall back to a generic XInput identity built from the Windows
    # descriptor -- never a fabricated PactoTech board. (VID 045E / PID 028E is
    # shared by every XInput-mode device: 8BitDo, Brook, Xbox pads, PactoTech.)
    assert board["board_type"] == "Generic_XInput"
    assert board["players"] == 1
    assert board["name"] == "Xbox 360 Controller for Windows"
    assert board["vendor"] != "PactoTech"
    assert board["manufacturer"] != "PactoTech"


def test_extra_xinput_pad_does_not_merge_into_cabinet_board():
    # A spare Xbox-style pad shares the encoder's spoofed VID/PID but lives on
    # its own USB container. It must surface as its own generic device instead
    # of polluting the cabinet board's interface topology.
    nodes = [
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\C&3FF580F&0&00"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_01\C&3FF580F&0&01"),
        FakePnpNode(r"HID\VID_045E&PID_028E&IG_00\D&185F88E7&0&0000"),
        FakePnpNode(r"USB\VID_045E&PID_028E\05DAFF353246363043258234"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\E&AAAA111&0&00"),
    ]

    boards = _build_topology_boards_from_nodes(nodes)

    assert len(boards) == 2
    by_type = {board["board_type"]: board for board in boards}
    assert set(by_type) == {"Pacto_2000T", "Generic_XInput"}

    cabinet = by_type["Pacto_2000T"]
    assert cabinet["name"] == "PactoTech 2000T"
    assert cabinet["players"] == 2
    assert cabinet["xinput_interfaces"] == ["IG_00", "IG_01"]
    assert cabinet["authority_status"] == "cabinet_authoritative"

    pad = by_type["Generic_XInput"]
    assert pad["players"] == 1
    assert pad["xinput_interfaces"] == ["IG_00"]
    assert pad["vendor"] != "PactoTech"


def test_two_standalone_pads_stay_separate_boards():
    nodes = [
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\E&AAAA111&0&00"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\F&BBBB222&0&00"),
    ]

    boards = _build_topology_boards_from_nodes(nodes)

    assert len(boards) == 2
    for board in boards:
        assert board["board_type"] == "Generic_XInput"
        assert board["players"] == 1
        assert board["xinput_interfaces"] == ["IG_00"]


def test_live_basement_cabinet_fixture_shape_is_stable():
    # Exact PnP node set captured from the running basement cabinet on
    # 2026-07-20 via GET /api/hardware/arcade/boards. Single-anchor grouping
    # must keep this record byte-compatible with the proven live detection.
    nodes = [
        FakePnpNode(r"USB\VID_045E&PID_028E\05D2FF333555373143187036"),
        FakePnpNode(r"HID\VID_045E&PID_028E&IG_01\A&3A0061BE&0&0000"),
        FakePnpNode(r"HID\VID_045E&PID_028E&IG_00\A&FDF4A31&0&0000"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\9&26C9AADC&0&00"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_01\9&26C9AADC&0&01"),
    ]

    boards = _build_topology_boards_from_nodes(nodes)

    assert len(boards) == 1
    board = boards[0]
    assert board["name"] == "PactoTech 2000T"
    assert board["board_type"] == "Pacto_2000T"
    assert board["players"] == 2
    assert board["xinput_interfaces"] == ["IG_00", "IG_01"]
    assert board["xinput_nodes"] == 5
    assert board["confidence"] == 0.98
    assert board["authority_status"] == "cabinet_authoritative"
    assert board["parent_hub"] == "045e:028e:9&26C9AADC"
    assert board["registry_id"] == "pactotech_2000t"
