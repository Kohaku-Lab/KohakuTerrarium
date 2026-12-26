"""KT comes with a newer Python: the libraries that packages brought are there again."""

import asyncio
import shutil
import subprocess
import sys
import sysconfig
import venv
from contextlib import suppress
from pathlib import Path

import pytest

from kohakuterrarium import Agent
from kohakuterrarium.cli.doctor.doctor import doctor_cli
from kohakuterrarium.launcher import paths
from kohakuterrarium.launcher.package_install import PackageInstall
from kohakuterrarium.packages import manifest
from kohakuterrarium.packages.in_use import old_code
from kohakuterrarium.packages.install import install_package
from kohakuterrarium.packages.libraries import restore, state
from kohakuterrarium.packages.locations import get_package_root
from tests.helpers.packages.wheels import write_wheel

pytestmark = pytest.mark.timeout(120)

SOURCE = Path(manifest.__file__).resolve().parents[3]
TOOL = """
from demo_top import WORD
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult

class Word(BaseTool):
    tool_name = "word_of_the_library"
    description = "Say the word."

    async def _execute(self, args, **kwargs):
        return ToolResult(output=WORD)
"""


@pytest.fixture
def index(tmp_path, monkeypatch):
    """The only place pip and uv find anything; leaves the imports as they were."""
    folder = tmp_path / "index"
    folder.mkdir()
    for program in ("PIP", "UV"):
        monkeypatch.setenv(f"{program}_NO_INDEX", "1")
        monkeypatch.setenv(f"{program}_FIND_LINKS", str(folder))
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))
    monkeypatch.setattr(sys, "path", [*sys.path])
    yield folder
    for name in [name for name in sys.modules if name.startswith("demo_")]:
        del sys.modules[name]


def package(root: Path, name: str, needs: str, encoding: str = "utf-8") -> Path:
    folder = root / name
    creature = folder / "creatures" / "one"
    creature.mkdir(parents=True)
    (folder / "kohaku.yaml").write_text(f"name: {name}\nversion: 1.0.0\n")
    (folder / "requirements.txt").write_text(
        f"# for the tool\n{needs}\n", encoding=encoding
    )
    (folder / f"{name}_tool.py").write_text(TOOL)
    (creature / "config.yaml").write_text(
        f"name: one\nsystem_prompt: hi\ntools:\n  - name: word_of_the_library\n"
        f"    type: package\n    module: {name}_tool\n    class: Word\n"
    )
    return folder


async def test_the_libraries_come_again_with_a_newer_python(
    index, tmp_path, monkeypatch, capsys
):
    """Fault: KT moves to another Python, and creatures of packages no longer start."""
    apt = PackageInstall("apt", "kt", tmp_path / "usr-lib-kt")
    for module in (manifest, state):
        monkeypatch.setattr(module, "package_install", lambda: apt)
    # A home behind a link, where the system allows one.
    (tmp_path / "real").mkdir()
    with suppress(OSError):
        (tmp_path / "home").symlink_to(tmp_path / "real", target_is_directory=True)
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    # KT ran before there was any package.
    assert restore.bring_back() == {}
    deep = write_wheel(index, "demo-deep", "1.0.0", {"demo_deep.py": "WORD = 'hi'\n"})
    code = {"demo_top.py": "from demo_deep import WORD\n"}
    write_wheel(index, "demo-top", "1.0.0", code, requires=("demo-deep",))
    install_package(str(package(tmp_path, "extra", "demo-top>=1  # the word")))
    # as the console of Windows writes it
    install_package(str(package(tmp_path, "saved", "demo-deep", "utf-16")))
    # its user wants no libraries for this one
    install_package(str(package(tmp_path, "bare", "demo-nowhere")), deps="never")

    # The next KT looks where nothing is yet, and one library is out of reach.
    own = paths.package_deps_prefix()
    former = own.rename(own.with_name("cp30"))
    assert list(former.rglob("demo_deep.py"))
    before = [entry for entry in sys.path if not entry.startswith(str(own))]
    monkeypatch.setattr(sys, "path", before)
    for name in ("demo_top", "demo_deep", "extra_tool"):
        sys.modules.pop(name, None)
    away = deep.rename(tmp_path / deep.name)
    creature = "@extra/creatures/one"
    with pytest.raises(Exception, match="demo_top"):
        await Agent.build(creature)
    await asyncio.to_thread(doctor_cli)
    said = capsys.readouterr().out
    assert "extra: " in said and "saved: " in said and "bare: " not in said

    away.rename(deep)
    await asyncio.to_thread(doctor_cli)
    said = capsys.readouterr().out
    assert "extra: " not in said and "saved: " not in said
    assert "word_of_the_library" in (await Agent.build(creature)).tools
    assert former.is_dir()


async def test_a_library_that_another_kt_installed_is_there_for_a_running_one(
    index, tmp_path, monkeypatch
):
    """Fault: a package is installed in one process and another looks after its libraries;
    the running one with the creatures does not find them until it starts again."""
    apt = PackageInstall("apt", "kt", tmp_path / "usr-lib-kt")
    for module in (manifest, state):
        monkeypatch.setattr(module, "package_install", lambda: apt)
    write_wheel(index, "demo-top", "1.0.0", {"demo_top.py": "WORD = 'hi'\n"})
    here = [*sys.path]
    install_package(str(package(tmp_path, "extra", "demo-top")))
    assert restore.bring_back() == {}

    # This process has seen nothing of that, and nothing can be installed again.
    for wheel in index.glob("*.whl"):
        wheel.unlink()
    monkeypatch.setattr(sys, "path", here)
    for name in ("demo_top", "extra_tool"):
        sys.modules.pop(name, None)
    built = await Agent.build("@extra/creatures/one")
    assert "word_of_the_library" in built.tools
    assert old_code()["libraries"] == []

    # Another package needs a newer version of it: this process keeps the former one.
    write_wheel(index, "demo-top", "1.1.0", {"demo_top.py": "WORD = 'hello'\n"})
    [record] = paths.package_deps_prefix().rglob("demo_top-1.0.0.dist-info")
    shutil.copytree(record, tmp_path / "record")
    install_package(str(package(tmp_path, "newer", "demo-top>=1.1")))
    assert old_code()["libraries"] == ["demo-top"]
    assert not record.exists()
    # An older KT has left the record of the former version, which was asked first.
    shutil.copytree(tmp_path / "record", record)
    assert restore.lacking(get_package_root("newer")) == []


def test_what_only_the_former_python_loads_beside_it_is_replaced(
    index, tmp_path, monkeypatch
):
    """Fault: the Windows app gets a newer Python over the old one; pip takes the compiled
    libraries that stayed in its folder for installed."""
    home = tmp_path / "app"
    venv.create(home, with_pip=True)
    python = home / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    scheme = sysconfig.get_preferred_scheme("prefix")
    site = Path(sysconfig.get_path("purelib", scheme, {"base": str(home)}))
    monkeypatch.setenv("PYTHONPATH", str(SOURCE))
    for module in (manifest, state):
        monkeypatch.setattr(module, "is_launcher_install", lambda: True)
    for module in (manifest, restore):
        monkeypatch.setattr(module, "python_command", lambda: [str(python)])
    in_app = lambda prefix=None: paths.scheme_site_dirs(prefix) if prefix else [site]
    monkeypatch.setattr(restore, "scheme_site_dirs", in_app)
    monkeypatch.setattr(sys, "path", [*sys.path, str(site)])

    system = sysconfig.get_platform().replace("-", "_").replace(".", "_")
    own = f"cp{sys.version_info.major}{sys.version_info.minor}"
    code = {"demo_top.py": "import demo_built\n"}
    write_wheel(index, "demo-top", "1.0.0", code, requires=("demo-built",))
    built = {"demo_built.py": "FOR = 'this one'\n"}
    write_wheel(index, "demo-built", "1.0.0", built, tag=f"{own}-{own}-{system}")
    install_package(str(package(tmp_path, "extra", "demo-top")))
    ask = [str(python), "-c", "import demo_top; print(demo_top.demo_built.FOR)"]
    assert subprocess.check_output(ask, text=True).strip() == "this one"

    (site / "demo_built.py").write_text("raise ImportError('built for another')\n")
    record = site / "demo_built-1.0.0.dist-info" / "WHEEL"
    record.write_text(record.read_text().replace(own, "cp30"))
    assert restore.bring_back(again=True) == {}
    assert subprocess.check_output(ask, text=True).strip() == "this one"
