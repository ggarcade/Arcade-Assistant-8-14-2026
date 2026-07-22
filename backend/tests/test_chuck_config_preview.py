from backend.services.chuck_config_preview import get_chuck_config_preview


def test_chuck_preview_resolves_real_model2_and_supermodel_cabinet_paths(tmp_path):
    model2_path = tmp_path / "Emulators" / "Sega Model 2" / "EMULATOR.INI"
    model2_path.parent.mkdir(parents=True, exist_ok=True)
    model2_path.write_text("[Input]\nJoyButton1=KEY_A\n", encoding="utf-8")

    supermodel_path = tmp_path / "Emulators" / "Super Model" / "Config" / "Supermodel.ini"
    supermodel_path.parent.mkdir(parents=True, exist_ok=True)
    supermodel_path.write_text("[Global]\nInputJoy1Button1=KEY_A\n", encoding="utf-8")

    model2_preview = get_chuck_config_preview(tmp_path, "model2")
    supermodel_preview = get_chuck_config_preview(tmp_path, "supermodel")

    assert model2_preview["status"] == "blocked"
    assert model2_preview["path"] == "Emulators/Sega Model 2/CFG/*.input"
    assert model2_preview["entry_count"] == 0
    assert "binary" in model2_preview["reason"]
    assert model2_preview["write_support"] is False

    assert supermodel_preview["status"] == "ready"
    assert supermodel_preview["path"] == "Emulators\\Super Model\\Config\\Supermodel.ini"
    assert supermodel_preview["entry_count"] >= 1
