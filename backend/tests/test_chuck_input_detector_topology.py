from dataclasses import dataclass

from backend.services import encoder_detector
from backend.services.chuck.input_detector import InputDetectionService


@dataclass
class FakePnpNode:
    DeviceID: str
    Name: str = "Xbox 360 Controller for Windows"
    Manufacturer: str = "Microsoft"


def _detect_through_chuck(monkeypatch, tmp_path, nodes):
    monkeypatch.setattr(encoder_detector, "_query_xinput_pnp_nodes", lambda: nodes)
    return InputDetectionService("generic", tmp_path).detect_pacto_topology()


def test_chuck_topology_keeps_extra_xinput_pad_separate(monkeypatch, tmp_path):
    nodes = [
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\C&3FF580F&0&00"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_01\C&3FF580F&0&01"),
        FakePnpNode(r"HID\VID_045E&PID_028E&IG_00\D&185F88E7&0&0000"),
        FakePnpNode(r"USB\VID_045E&PID_028E\05DAFF353246363043258234"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\E&AAAA111&0&00"),
    ]

    boards = _detect_through_chuck(monkeypatch, tmp_path, nodes)

    assert len(boards) == 2
    by_type = {board["board_type"]: board for board in boards}
    assert set(by_type) == {"Pacto_2000T", "Generic_XInput"}
    assert by_type["Pacto_2000T"]["xinput_interfaces"] == ["IG_00", "IG_01"]
    assert by_type["Pacto_2000T"]["authority_status"] == "cabinet_authoritative"
    assert by_type["Generic_XInput"]["players"] == 1
    assert by_type["Generic_XInput"]["vendor"] != "PactoTech"


def test_chuck_topology_keeps_two_standalone_pads_separate(monkeypatch, tmp_path):
    nodes = [
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\E&AAAA111&0&00"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\F&BBBB222&0&00"),
    ]

    boards = _detect_through_chuck(monkeypatch, tmp_path, nodes)

    assert len(boards) == 2
    assert all(board["board_type"] == "Generic_XInput" for board in boards)
    assert all(board["players"] == 1 for board in boards)
    assert all(board["xinput_interfaces"] == ["IG_00"] for board in boards)
    assert all(board["vendor"] != "PactoTech" for board in boards)


def test_chuck_topology_matches_canonical_live_basement_fixture(monkeypatch, tmp_path):
    nodes = [
        FakePnpNode(r"USB\VID_045E&PID_028E\05D2FF333555373143187036"),
        FakePnpNode(r"HID\VID_045E&PID_028E&IG_01\A&3A0061BE&0&0000"),
        FakePnpNode(r"HID\VID_045E&PID_028E&IG_00\A&FDF4A31&0&0000"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_00\9&26C9AADC&0&00"),
        FakePnpNode(r"USB\VID_045E&PID_028E&IG_01\9&26C9AADC&0&01"),
    ]
    canonical = encoder_detector._build_topology_boards_from_nodes(nodes)

    boards = _detect_through_chuck(monkeypatch, tmp_path, nodes)

    assert boards == canonical
    assert len(boards) == 1
    assert boards[0]["name"] == "PactoTech 2000T"
    assert boards[0]["board_type"] == "Pacto_2000T"
    assert boards[0]["players"] == 2
    assert boards[0]["xinput_interfaces"] == ["IG_00", "IG_01"]
    assert boards[0]["authority_status"] == "cabinet_authoritative"
