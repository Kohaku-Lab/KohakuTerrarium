"""The id of a machine: kept, and different for computers with one settings folder."""

from kohakuterrarium.laboratory import machine_id as mod


def test_a_machine_keeps_its_id_and_shares_it_with_nobody(tmp_path, monkeypatch):
    system = tmp_path / "system-id"
    monkeypatch.setattr(mod, "_SYSTEM_ID", system)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "one"))
    first = mod.machine_id()
    assert first and mod.machine_id() == first
    # Another computer that uses the same folder over the network.
    system.write_text("other computer", encoding="utf-8")
    assert mod.machine_id() not in ("", first)
    system.unlink()
    assert mod.machine_id() == first
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "two"))
    assert mod.machine_id() not in ("", first)


def test_without_a_place_to_keep_it_there_is_no_id(tmp_path, monkeypatch):
    (tmp_path / "file").write_text("", encoding="utf-8")
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "file" / "below"))
    assert mod.machine_id() == ""
