"""The distributed extension contains safe assets and usable entry points."""

from pathlib import Path

import yaml

from kohakuterrarium.llm.profiles.resolve import (
    resolve_controller_llm,
    set_default_model,
)

PACKAGE = Path(__file__).parents[3] / "examples/packages/live2d_pet"


def test_the_package_holds_no_private_model():
    private = (".moc3", ".cmo3", ".psd", ".model3.json", ".exp3.json", ".motion3.json")
    ui = PACKAGE / "ui"
    files = [path for path in ui.rglob("*") if path.is_file()]
    assert files and not (ui / "model").exists()
    assert not [p for p in files if p.name.endswith((*private, ".webp", ".png"))]


def test_the_companion_runs_on_the_model_the_user_chose():
    path = PACKAGE / "creatures/companion/config.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    set_default_model("glm-coding/glm-5.3-flash")
    profile = resolve_controller_llm(config)
    assert (profile.provider, profile.name) == ("glm-coding", "glm-5.3-flash")
