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
