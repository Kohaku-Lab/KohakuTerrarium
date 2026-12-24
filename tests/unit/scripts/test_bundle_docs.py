"""``scripts/bundle_docs.py``: the documentation that goes into the wheel."""

from tests.helpers.scripts import ROOT, load_script


def test_every_language_is_copied_without_dev_and_old_pages_go(tmp_path):
    docs, target = tmp_path / "docs", tmp_path / "bundled"
    for name in ("en/guides/a.md", "en/concepts/x/b.md", "zh-TW/guides/a.md"):
        (docs / name).parent.mkdir(parents=True, exist_ok=True)
        (docs / name).write_text(name, encoding="utf-8")
    (docs / "en/dev").mkdir()
    (docs / "en/dev/c.md").write_text("no")
    (docs / "en/guides/picture.png").write_text("no")
    (target / "en/guides").mkdir(parents=True)
    (target / "en/guides/gone.md").write_text("old")

    load_script("scripts/bundle_docs.py").bundle(docs, target)

    found = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
    assert found == {"en/guides/a.md", "en/concepts/x/b.md", "zh-TW/guides/a.md"}


def test_the_wheel_takes_them():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"bundled_docs/**/*"' in text
