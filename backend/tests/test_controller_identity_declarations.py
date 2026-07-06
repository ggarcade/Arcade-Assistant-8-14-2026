import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import chuck_hardware, console
from backend.services import chuck_encoder_declarations, gamepad_preferences


def _console_client(drive_root):
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {"sanctioned_paths": ["state", "logs"]}
    app.include_router(console.router, prefix="/api/local/console")
    return TestClient(app)


def _chuck_client(drive_root):
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {"sanctioned_paths": ["state", "logs"]}
    app.state.writes_allowed = True
    app.include_router(chuck_hardware.router, prefix="/api/local/controller")
    return TestClient(app)


def _wizard_headers():
    return {
        "x-scope": "state",
        "x-panel": "console-wizard",
        "x-turn-mode": "chat",
        "x-device-id": "test-wizard",
    }


def _chuck_headers():
    return {
        "x-scope": "state",
        "x-panel": "controller-chuck",
        "x-turn-mode": "chat",
        "x-device-id": "test-chuck",
    }


def _xinput_device(device_id="xinput-1"):
    return {
        "device_id": device_id,
        "name": "Xbox 360 Controller",
        "manufacturer": "Microsoft",
        "vid": "045e",
        "pid": "028e",
        "interface": "xinput",
        "xinput": True,
    }


def test_wizard_cabinet_exclusion_is_per_user_and_per_device(tmp_path):
    client = _console_client(tmp_path)
    device = _xinput_device("pacto-endpoint-1")
    sibling = _xinput_device("real-xbox-controller")

    response = client.post(
        "/api/local/console/gamepad/cabinet-exclusions",
        headers=_wizard_headers(),
        json={
            "user_profile_id": "Dad",
            "action": "ignore_pacto_paxco",
            "device": device,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "saved"
    assert payload["user_profile_id"] == "dad"
    assert payload["label"] == "Ignored by Wizard: Pacto/Paxco Tech encoder board"

    tendency_path = tmp_path / "Arcade Assistant" / "profiles" / "dad" / "tendencies.json"
    saved = json.loads(tendency_path.read_text(encoding="utf-8"))
    panel = saved["panels"]["console_wizard"]
    entries = panel["cabinet_device_exclusions"]
    assert len(entries) == 1
    assert gamepad_preferences.wizard_device_is_excluded(device, entries)
    assert gamepad_preferences.wizard_device_is_excluded(sibling, entries) is None


def test_wizard_use_as_gamepad_clears_only_that_device(tmp_path):
    client = _console_client(tmp_path)
    device = _xinput_device("pacto-endpoint-1")

    client.post(
        "/api/local/console/gamepad/cabinet-exclusions",
        headers=_wizard_headers(),
        json={
            "user_profile_id": "dad",
            "action": "ignore_cabinet_encoder",
            "device": device,
        },
    )
    response = client.post(
        "/api/local/console/gamepad/cabinet-exclusions",
        headers=_wizard_headers(),
        json={
            "user_profile_id": "dad",
            "action": "use_gamepad",
            "device": device,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "cleared"
    assert payload["exclusions"] == []


def test_chuck_encoder_declaration_has_only_encoder_choices_and_is_per_device(tmp_path):
    client = _chuck_client(tmp_path)
    device = _xinput_device("pacto-4000t-endpoint-1")
    sibling = _xinput_device("real-xbox-controller")

    response = client.post(
        "/api/local/controller/encoder-declarations",
        headers=_chuck_headers(),
        json={
            "action": "pacto_paxco_4000t",
            "device": device,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "saved"
    assert payload["label"] == "Declared in Chuck: Pacto/Paxco Tech 4000T encoder board"
    choices = payload["declarations"]
    assert chuck_encoder_declarations.declaration_for_device(device, choices)
    assert chuck_encoder_declarations.declaration_for_device(sibling, choices) is None

    read_response = client.get(
        "/api/local/controller/encoder-declarations",
        headers=_chuck_headers(),
    )
    assert read_response.status_code == 200
    read_payload = read_response.json()
    labels = set(read_payload["choices"].values())
    assert "Not an encoder" in labels
    assert "Xbox 360 Controller" not in labels
    assert "8BitDo Pad" not in labels
    assert "Generic XInput Pad" not in labels


def test_chuck_not_encoder_clears_declaration(tmp_path):
    client = _chuck_client(tmp_path)
    device = _xinput_device("pacto-2000t-endpoint-1")

    client.post(
        "/api/local/controller/encoder-declarations",
        headers=_chuck_headers(),
        json={
            "action": "pacto_paxco_2000t",
            "device": device,
        },
    )
    response = client.post(
        "/api/local/controller/encoder-declarations",
        headers=_chuck_headers(),
        json={
            "action": "not_encoder",
            "device": device,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "cleared"
    assert payload["declarations"] == []


def test_every_encoder_declaration_grants_cabinet_authority():
    """Pacto declarations must unlock the learn gate exactly like the Brook path.

    Brook and Pacto boards both spoof XInput identities, so the registry gates
    them behind requires_operator_declaration. The declaration override has to
    treat every encoder action identically or a declared Pacto bench board
    would still have its captures rejected as not cabinet-authoritative.
    """
    for action in sorted(chuck_encoder_declarations.CHUCK_ENCODER_ACTIONS):
        board = {
            "vid": "0x045E",
            "pid": "0x028E",
            "detected": True,
            "requires_operator_declaration": True,
            "ready_for_input_learn": False,
            "authority_status": "unproven",
            "selected_authority": {"authority_status": "unproven"},
        }
        declarations = [{
            "action": action,
            "fingerprint": f"fp-{action}",
            "device": {"vid": "045e", "pid": "028e"},
        }]

        result = chuck_encoder_declarations.apply_operator_declared_authority(
            board, declarations
        )

        assert result["authority_status"] == "cabinet_authoritative", action
        assert result["cabinet_authoritative"] == "true", action
        assert result["requires_operator_declaration"] is False, action
        assert result["ready_for_input_learn"] is True, action
        assert result["selected_authority"]["cabinet_authoritative"] == "true", action
        assert result["operator_declaration"]["action"] == action
        # The shared detection cache serves these dicts; the override must not
        # mutate the original or the declaration would outlive a clear.
        assert board["authority_status"] == "unproven", action
        assert board["ready_for_input_learn"] is False, action
