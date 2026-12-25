"""Build the .deb and .rpm packages of KT for apt and dnf.

``kt``               the terminal and server commands, from the terminal runtime
                     (``packaging/terminal/build_runtime.py``) and a release tree
``kohakuterrarium``  the desktop app, from the .deb Tauri built (its window, icons and
                     desktop entry) and the same release tree

Both hold their Python, the launcher and the release unpacked and compiled, and
``installed-by.json``, which makes the launcher run exactly this release and leave updates
to the package manager (``launcher/package_install.py``). Their one script, ``before-removal.sh``,
ends the server in the background when the package is removed; no file outside their own is
touched, least of all in ``~/.kohakuterrarium``.

Usage, on Linux with dpkg-deb and rpmbuild, on the processor the packages are for::

    python packaging/linux/build_packages.py kt --version 3.0.0 --arch x64 \\
        --release-tree release-tree/ --runtime kt-runtime-linux-x64.tar.gz --out dist/
    python packaging/linux/build_packages.py kohakuterrarium --version 3.0.0 --arch x64 \\
        --release-tree release-tree/ --desktop-deb KohakuTerrarium_3.0.0_amd64.deb --out dist/
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TAURI_CONF = REPO_ROOT / "packaging/desktop/src-tauri/tauri.conf.json"
MARK = "installed-by.json"
BEFORE_REMOVAL = Path(__file__).with_name("before-removal.sh")
HOMEPAGE = "https://terrarium.kohaku-lab.org"
MAINTAINER = "Kohaku-Lab <https://github.com/Kohaku-Lab/KohakuTerrarium/issues>"
GLIBC = "2.28"  # GLIBC_FLOOR in scripts/build_release_tree.py

DEB_ARCH = {"x64": "amd64", "arm64": "arm64"}
RPM_ARCH = {"x64": "x86_64", "arm64": "aarch64"}


@dataclass(frozen=True)
class Package:
    """What the two package formats say about one package."""

    name: str
    home: str  # its folder under /usr/lib
    deb_file: str
    rpm_file: str
    summary: str
    description: str
    deb_depends: tuple[str, ...]
    rpm_requires: tuple[str, ...]
    replaces: str = ""


KT = Package(
    name="kt",
    home="kt",
    deb_file="kt_{version}_{arch}.deb",
    rpm_file="kt-{version}-1.{arch}.rpm",
    summary="KohakuTerrarium in the terminal and as a server",
    description=(
        "Build and run teams of AI agents: kt-ui opens the terminal interface, "
        "kt serve the web interface, and kt runs and manages creatures."
    ),
    deb_depends=(f"libc6 (>= {GLIBC})", "ca-certificates"),
    rpm_requires=(f"glibc >= {GLIBC}", "ca-certificates"),
)
DESKTOP = Package(
    name="kohakuterrarium",
    home="KohakuTerrarium",
    deb_file="KohakuTerrarium_{version}_{arch}.deb",
    rpm_file="KohakuTerrarium-{version}-1.{arch}.rpm",
    summary="KohakuTerrarium as a desktop app",
    description="Build and run teams of AI agents in a desktop app.",
    deb_depends=(
        f"libc6 (>= {GLIBC})",
        "ca-certificates",
        "libayatana-appindicator3-1",
        "libwebkit2gtk-4.1-0",
        "libgtk-3-0t64 | libgtk-3-0",
    ),
    rpm_requires=(
        f"glibc >= {GLIBC}",
        "ca-certificates",
        "libayatana-appindicator3.so.1()(64bit)",
        "libgtk-3.so.0()(64bit)",
        "libwebkit2gtk-4.1.so.0()(64bit)",
    ),
    replaces="kohaku-terrarium",  # the name Tauri gives its packages
)
PACKAGES = {package.name: package for package in (KT, DESKTOP)}


def package_version(version: str) -> str:
    """A PEP 440 version as both formats sort it: ``3.0.0rc1`` comes before ``3.0.0``."""
    return re.sub(r"\.?(dev|a|b|rc)(\d+)", r"~\1\2", version)


def run(*command: object, **options) -> str:
    done = subprocess.run(
        [str(part) for part in command],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        **options,
    )
    return done.stdout


def find_tree(folder: Path, arch: str) -> Path:
    found = sorted(folder.glob(f"kohakuterrarium-*-linux-{arch}-py*.tar.*"))
    archives = [path for path in found if not path.name.endswith(".json")]
    if len(archives) != 1:
        raise SystemExit(f"expected one release tree in {folder}, found {archives}")
    return archives[0]


def fill_kt(root: Path, home: Path, runtime: Path) -> None:
    """The terminal runtime and the commands in /usr/bin."""
    run("tar", "-xzf", runtime, "-C", home, "--strip-components=1")


def session_type() -> str:
    """What tells a Linux desktop which files are sessions, so that they open in the app."""
    kind = json.loads(TAURI_CONF.read_text())["bundle"]["fileAssociations"][0]
    globs = "".join(f'    <glob pattern="*.{end}"/>\n' for end in kind["ext"])
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">\n'
        f'  <mime-type type="{kind["mimeType"]}">\n'
        f'    <comment>{kind["description"]}</comment>\n'
        '    <sub-class-of type="application/vnd.sqlite3"/>\n'
        f'    <icon name="{DESKTOP.name}"/>\n'
        f"{globs}"
        "  </mime-type>\n"
        "</mime-info>\n"
    )


def fill_desktop(root: Path, home: Path, desktop_deb: Path) -> None:
    """What Tauri packed, without the packed release, and the type of the session files."""
    run("dpkg-deb", "-x", desktop_deb, root)
    shutil.rmtree(home / "bundled-release")
    types = root / "usr/share/mime/packages" / f"{DESKTOP.name}.xml"
    types.parent.mkdir(parents=True)
    types.write_text(session_type())


def add_release(package: Package, home: Path, tree: Path) -> None:
    release = home / "release"
    release.mkdir()
    run("tar", "-xf", tree, "-C", release)
    python = json.loads((release / "manifest.json").read_text())["py_abi"]
    if not (home / f"python/lib/python3.{python.removeprefix('cp3')}").exists():
        raise SystemExit(f"{tree.name} is for another Python than the runtime's")
    for folder in (home / "python" / "lib", home / "bootstrap", release):
        # checked by nobody at run time: the package manager guards the files, and a
        # source that Python 2 or a template wrote may fail to compile
        subprocess.run(
            [home / "python/bin/python3", "-m", "compileall", "-qq", "-f", "-j0"]
            + ["--invalidation-mode", "unchecked-hash", folder],
            stdout=subprocess.DEVNULL,
        )


def add_commands(root: Path, home: Path) -> None:
    """``kt`` and its companions, written by the release's own ``kt shims``."""
    code = (
        "import sys; from pathlib import Path\n"
        "from kohakuterrarium.hosting.installs.shims import apply_plan, build_plan\n"
        "home, folder = sys.argv[1:]\n"
        "runtime = (home + '/python/bin/python3', home + '/bootstrap')\n"
        "plan = build_plan(system='Linux', target_dir=Path(folder), runtime=runtime)\n"
        "print('\\n'.join(apply_plan(plan)))"
    )
    commands = root / "usr" / "bin"
    final = "/" + home.relative_to(root).as_posix()
    print(
        run(
            home / "python/bin/python3",
            *("-c", code, final, commands),
            env={
                "PYTHONPATH": str(home / "release/site-packages"),
                "PYTHONDONTWRITEBYTECODE": "1",
                "HOME": str(root.parent),
            },
        )
    )


def tidy(root: Path) -> None:
    """The same permissions on every machine, and nothing a build left behind."""
    for path in [root, *root.rglob("*")]:
        if path.is_symlink():
            continue
        runs = path.is_dir() or path.stat().st_mode & 0o100
        path.chmod(0o755 if runs else 0o644)


def before_removal(package: Package) -> str:
    """The script that dpkg and rpm run before they delete the files of ``package``."""
    return BEFORE_REMOVAL.read_text(encoding="utf-8").replace("@HOME@", package.home)


def files_of(root: Path) -> list[Path]:
    return [path for path in root.rglob("*") if path.is_file() or path.is_symlink()]


def build_deb(package: Package, root: Path, version: str, arch: str, out: Path) -> Path:
    (root / "usr/lib" / package.home / MARK).write_text(
        json.dumps({"manager": "apt", "package": package.name}) + "\n"
    )
    control = root / "DEBIAN"
    control.mkdir()
    files = [path for path in files_of(root) if not path.is_symlink()]
    fields = {
        "Package": package.name,
        "Version": package_version(version),
        "Architecture": DEB_ARCH[arch],
        "Maintainer": MAINTAINER,
        "Installed-Size": sum(path.stat().st_size for path in files) // 1024,
        "Depends": ", ".join(package.deb_depends),
        **(
            {field: package.replaces for field in ("Conflicts", "Replaces")}
            if package.replaces
            else {}
        ),
        "Section": "devel",
        "Priority": "optional",
        "Homepage": HOMEPAGE,
        "Description": f"{package.summary}\n {package.description}",
    }
    (control / "control").write_text(
        "".join(f"{name}: {value}\n" for name, value in fields.items())
    )
    (control / "md5sums").write_text(
        "".join(
            f"{hashlib.md5(path.read_bytes()).hexdigest()}  {path.relative_to(root)}\n"
            for path in files
        )
    )
    (control / "prerm").write_text(before_removal(package))
    (control / "prerm").chmod(0o755)
    target = out / package.deb_file.format(version=version, arch=DEB_ARCH[arch])
    run("dpkg-deb", "--root-owner-group", "-Zxz", "--build", root, target)
    shutil.rmtree(control)
    return target


SPEC = """\
%global debug_package %{{nil}}
%global __os_install_post %{{nil}}
%global _build_id_links none
%define _binary_payload w19T0.zstdio
Name: {name}
Version: {version}
Release: 1
Summary: {summary}
License: LicenseRef-KohakuTerrarium-1.0
URL: {homepage}
Vendor: Kohaku-Lab
AutoReqProv: no
{relations}
%description
{description}
%install
cp -a {root}/. %{{buildroot}}/
%preun
{before_removal}
%files
%defattr(-,root,root,-)
{files}
"""


def build_rpm(package: Package, root: Path, version: str, arch: str, out: Path) -> Path:
    home = root / "usr/lib" / package.home
    (home / MARK).write_text(
        json.dumps({"manager": "dnf", "package": package.name}) + "\n"
    )
    outside = [path for path in files_of(root) if home not in path.parents]
    relations = [f"Requires: {need}" for need in package.rpm_requires]
    if package.replaces:
        relations.append(f"Obsoletes: {package.replaces} < %{{version}}-%{{release}}")
        relations.append(f"Provides: {package.replaces} = %{{version}}-%{{release}}")
    spec = SPEC.format(
        name=package.name,
        version=package_version(version),
        summary=package.summary,
        description=package.description,
        homepage=HOMEPAGE,
        relations="\n".join(relations),
        root=root,
        before_removal=before_removal(package).replace("%", "%%"),
        files="\n".join(
            [f"/usr/lib/{package.home}"]
            + [f'"/{path.relative_to(root)}"' for path in outside]
        ),
    )
    with tempfile.TemporaryDirectory(dir=root.parent) as top:
        spec_file = Path(top) / f"{package.name}.spec"
        spec_file.write_text(spec)
        run(
            *("rpmbuild", "-bb", "--quiet", "--define", f"_topdir {top}"),
            *("--target", RPM_ARCH[arch], spec_file),
        )
        built = next(Path(top).glob("RPMS/*/*.rpm"))
        target = out / package.rpm_file.format(version=version, arch=RPM_ARCH[arch])
        shutil.move(built, target)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("package", choices=PACKAGES)
    parser.add_argument("--version", required=True, help="PEP 440 version of KT.")
    parser.add_argument("--arch", required=True, choices=DEB_ARCH)
    parser.add_argument("--release-tree", type=Path, required=True, help="Its folder.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--runtime", type=Path, help="kt: kt-runtime-*.tar.gz")
    source.add_argument("--desktop-deb", type=Path, help="kohakuterrarium: Tauri's")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    package = PACKAGES[args.package]
    if (package is KT) != (args.runtime is not None):
        parser.error("kt takes --runtime, kohakuterrarium takes --desktop-deb")
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch) / "root"
        home = root / "usr/lib" / package.home
        home.mkdir(parents=True)
        if package is KT:
            fill_kt(root, home, args.runtime)
        else:
            fill_desktop(root, home, args.desktop_deb)
        add_release(package, home, find_tree(args.release_tree, args.arch))
        if package is KT:
            add_commands(root, home)
        licence = root / "usr/share/doc" / package.name / "copyright"
        licence.parent.mkdir(parents=True)
        shutil.copyfile(REPO_ROOT / "LICENSE", licence)
        tidy(root)
        for build in (build_deb, build_rpm):
            built = build(package, root, args.version, args.arch, args.out)
            print(f"{built} ({built.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
