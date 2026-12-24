"""``kt extension new <name> [--ui]``: scaffold a package directory.

Without ``--ui`` it writes the package of the tutorial ``first-package.md``: a tool, a
plugin with a setting, a skill, a creature that uses them, and a test. With ``--ui`` it
writes a package-wide settings section and a plugin-owned chat side panel, both talking to
their owners through ``useOwner()``, plus the SDK test double and an optional Vite preset.
"""

import importlib.util
import shutil
from importlib import resources
from pathlib import Path

import kohakuterrarium
from kohakuterrarium.packages.locations import checked_new_name

# The creature of a new package without ``--ui``, and what to ask it.
CREATURE = "clerk"
FIRST_TASK = "Please reserve three ferns."

# template file -> path inside the new package ("{module}" is substituted)
PACKAGE_FILES: dict[str, str] = {
    "kohaku.yaml.tmpl": "kohaku.yaml",
    "reserve.py.tmpl": "{module}/tools/reserve.py",
    "order_limit.py.tmpl": "{module}/plugins/order_limit.py",
    "config.yaml.tmpl": f"creatures/{CREATURE}/config.yaml",
    "system.md.tmpl": f"creatures/{CREATURE}/prompts/system.md",
    "SKILL.md.tmpl": "skills/plant-care/SKILL.md",
    "test_clerk.py.tmpl": "tests/test_clerk.py",
    "gitignore.tmpl": ".gitignore",
}

UI_FILES: dict[str, str] = {
    "kohaku.yaml.tmpl": "kohaku.yaml",
    "README.md.tmpl": "README.md",
    "ui_owner.py.tmpl": "{module}/ui_owner.py",
    "plugin.py.tmpl": "{module}/plugin.py",
    "api.py.tmpl": "{module}/api.py",
    "index.js.tmpl": "ui/index.js",
    "style.css.tmpl": "ui/style.css",
    "en.json.tmpl": "ui/i18n/en.json",
    "index.test.js.tmpl": "ui/test/index.test.js",
    "vite.config.js.tmpl": "vite.config.js",
    "vitest.config.js.tmpl": "vitest.config.js",
    "package.json.tmpl": "package.json",
}


def _is_library(module: str) -> bool:
    """Whether Python finds code of that name already, which would hide the package's."""
    spec = importlib.util.find_spec(module)
    return spec is not None and spec.origin is not None


def module_name(name: str) -> str:
    """The folder of the package's Python code: a name that no library here has."""
    module = name.replace("-", "_")
    if module[0].isdigit():
        module = f"kt_{module}"
    return f"{module}_kt" if _is_library(module) else module


def sdk_testing_dir() -> Path:
    """Where the built dashboard keeps the SDK test double."""
    return Path(kohakuterrarium.__file__).parent / "web_dist" / "ext-shared" / "testing"


def _render(text: str, name: str, module: str) -> str:
    return text.replace("{{name}}", name).replace("{{module}}", module)


def scaffold_package(name: str, target_dir: Path, *, ui: bool) -> list[Path]:
    """Create ``target_dir/<name>``; return every written file.

    Raises:
        ValueError: ``name`` is not a valid package name.
        FileExistsError: the destination exists and is not empty.
    """
    checked_new_name(name)
    root = target_dir / name
    if root.exists() and any(root.iterdir()):
        raise FileExistsError(f"{root} already exists and is not empty")
    written: list[Path] = []

    def write(rel: str, text: str) -> None:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        written.append(path)

    folder, files = ("ui_extension", UI_FILES) if ui else ("package", PACKAGE_FILES)
    templates = resources.files("kohakuterrarium.cli") / "scaffold" / folder
    module = module_name(name)
    for template, rel in files.items():
        text = (templates / template).read_text(encoding="utf-8")
        write(rel.replace("{module}", module), _render(text, name, module))
    if not ui:
        return written
    write(f"{module}/__init__.py", "")
    testing = sdk_testing_dir()
    if testing.is_dir():
        for source in sorted(testing.iterdir()):
            dest = root / "ui" / "test" / "kt-sdk" / source.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            written.append(dest)
    return written
