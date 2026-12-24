"""What is taken for a git address, a zip file or a folder, and which version is meant."""

import zipfile

import pytest

from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages.sources import kind_of, name_in, unpacked, with_version


@pytest.mark.parametrize(
    "source, kind, name",
    [
        ("@plants", "market", "plants"),
        ("@fork/plants@v1", "market", "plants"),
        ("https://example.com/me/plants", "git", "plants"),
        ("https://example.com/me/plants.git", "git", "plants"),
        ("https://example.com/me/plants.git@v1.0.0", "git", "plants"),
        ("https://me:secret@example.com/plants", "git", "plants"),
        ("git@example.com:me/plants.git", "git", "plants"),
        ("git@example.com:me/plants.git@v1", "git", "plants"),
        ("ssh://git@example.com:22/me/plants", "git", "plants"),
        ("https://example.com/plants.zip", "zip", "plants"),
        ("https://example.com/plants.ZIP?token=1", "zip", "plants"),
        ("plants", "", "plants"),
        ("C:/none/plants", "", "plants"),
    ],
)
def test_the_kind_and_the_name_of_a_source(source, kind, name):
    assert kind_of(source) == kind
    assert name_in(source) == name


@pytest.mark.parametrize(
    "address, bare, version",
    [
        ("https://x.test/a.git@v1.0", "https://x.test/a.git", "v1.0"),
        ("git@x.test:me/a@main", "git@x.test:me/a", "main"),
        ("git@x.test:me/a.git", "git@x.test:me/a.git", None),
        ("ssh://git@x.test/a", "ssh://git@x.test/a", None),
        ("https://me:pw@x.test/a", "https://me:pw@x.test/a", None),
    ],
)
def test_the_version_behind_an_address(address, bare, version):
    assert with_version(address) == (bare, version)


@pytest.mark.parametrize(
    "files, found",
    [
        (["kohaku.yaml"], ""),
        (["plants-main/kohaku.yaml", "__MACOSX/plants-main/._x"], "plants-main"),
        (["out/plants/creatures/bob/config.yaml"], "out/plants"),
        (["a/kohaku.yaml", "b/kohaku.yaml"], "several packages"),
        (None, "cannot be unpacked"),
    ],
)
def test_the_package_in_a_zip_file(tmp_path, files, found):
    path = tmp_path / "plants.zip"
    if files is None:
        path.write_bytes(b"not a zip file")
    else:
        with zipfile.ZipFile(path, "w") as archive:
            for name in files:
                archive.writestr(name, "name: plants\n")
    if found and " " in found:
        with pytest.raises(PackageError, match=found), unpacked(str(path)):
            pass
        return
    with unpacked(str(path)) as folder:
        inside = folder.as_posix()
        assert inside.endswith(f"/{found}") if found else (folder / files[0]).is_file()
    assert not folder.exists()
