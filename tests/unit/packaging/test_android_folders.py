"""Which files the Android app gives to other apps: the folders creatures write in, and
never a key, a login or a session beside them. ``Shown.java`` runs here as it does there.
"""

import asyncio
import os
import shutil
import subprocess
import sys

import pytest

from kohakuterrarium.studio.attach.workspace.files import get_file_tree
from tests.helpers.scripts import ROOT

SHOWN = (
    ROOT
    / "packaging/android/template/app/src/main/java/org/kohaku/terrarium/Shown.java"
)
# One request in a line, its words apart by tabs; the answer in a line, or REFUSED.
ASKED = """package org.kohaku.terrarium;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

public class Asked {
    public static void main(String[] all) throws IOException {
        Shown shown = new Shown(new File(all[0]), new File(all[1]));
        PrintStream out = new PrintStream(System.out, true, "UTF-8");
        for (String line : new String(System.in.readAllBytes(), StandardCharsets.UTF_8).split("\\n")) {
            String[] one = line.split("\\t", -1);
            String said;
            try {
                said = answer(shown, one);
            } catch (IOException e) {
                said = "REFUSED";
            }
            out.println(said);
        }
    }

    static String answer(Shown shown, String[] one) throws IOException {
        switch (one[0]) {
            case "inside": return String.join("\\t", shown.inside(one[1]));
            case "read": return new String(
                Files.readAllBytes(shown.file(one[1]).toPath()), StandardCharsets.UTF_8);
            case "write":
                Files.write(shown.file(one[1]).toPath(), "written".getBytes());
                return "written";
            case "make": return shown.make(one[1], one[2], false);
            case "folder": return shown.make(one[1], one[2], true);
            case "rename": return shown.rename(one[1], one[2]);
            case "delete": shown.delete(one[1]); return "deleted";
            case "below": return String.valueOf(shown.isBelow(one[1], one[2]));
            case "above": return shown.above(one[1]);
            case "id": return String.valueOf(shown.idOf(new File(one[1])));
            default: throw new IllegalArgumentException(one[0]);
        }
    }
}
"""


def _runs(program: str) -> bool:
    """Whether the program is there; macOS without Java has one that only says so."""
    if (found := shutil.which(program)) is None:
        return False
    asked = subprocess.run([found, "-version"], capture_output=True, timeout=120)
    return asked.returncode == 0


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not (_runs("javac") and _runs("java")):
        if os.environ.get("GITHUB_ACTIONS") and sys.platform == "linux":
            pytest.fail("the runners of GitHub have a JDK; without it nothing is tried")
        pytest.skip("needs a JDK")
    folder = tmp_path_factory.mktemp("java")
    (folder / "Asked.java").write_text(ASKED, encoding="utf-8")
    command = ["javac", "-encoding", "UTF-8", "-d", folder, SHOWN]
    subprocess.run([*command, folder / "Asked.java"], check=True, timeout=120)
    return folder


@pytest.fixture
def phone(tmp_path):
    """The private folder of the app with everything KT keeps in it."""
    files = {
        "kt/work/notes.md": "notes",
        "kt/work/tea-shop/menu.md": "tea",
        "kt/work/tea-shop/.env": "PORT=1",
        "kt/work/tea-shop/a:b/c.txt": "colon",
        "kt/work/tea-shop/node_modules/x.js": "x",
        "kt/project/creatures/ann/config.yaml": "name: ann",
        "kt/buds/shop-1/leaf/menu.md": "bud",
        "kt/gems/nori/gem.json": '{"id": "nori"}',
        "kt/gems/nori/diary.jsonl": "private",
        "kt/gems/nori/home/found.md": "found",
        "kt/api_keys.yaml": "SECRET",
        "kt/codex-auth.json": "SECRET",
        "kt/sessions/a.kohakutr": "SECRET",
        "kt/workshop/key": "SECRET",
        "member/buds/far/a.txt": "far",
        "member/host-token": "SECRET",
        "programs/key": "SECRET",
    }
    if os.name == "nt":
        del files["kt/work/tea-shop/a:b/c.txt"]
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def ask(built, phone, *requests) -> list[str]:
    done = subprocess.run(
        ["java", "-cp", built, "org.kohaku.terrarium.Asked", "kt", "member"],
        input="\n".join("\t".join(map(str, one)) for one in requests).encode(),
        capture_output=True,
        cwd=phone,
        # Java names files in the letters of the language; Android's are always UTF-8.
        env=os.environ | {"LC_ALL": "C.UTF-8"},
        check=True,
        timeout=60,
    )
    return done.stdout.decode().splitlines()


def everything(built, phone) -> list[str]:
    """Every file another app can come to by opening one folder after another."""
    folders, files = ["work:"], []
    while folders:
        listed = ask(built, phone, *(("inside", one) for one in folders))
        inside = [
            i for row in listed for i in row.split("\t") if i and row != "REFUSED"
        ]
        kinds = (
            ask(built, phone, *(("inside", one) for one in inside)) if inside else []
        )
        folders = [i for i, kind in zip(inside, kinds) if kind != "REFUSED"]
        files += [i for i, kind in zip(inside, kinds) if kind == "REFUSED"]
    return files


def test_other_apps_reach_what_creatures_write_and_nothing_else(built, phone):
    found = everything(built, phone)
    texts = ask(built, phone, *(("read", one) for one in found))
    wanted = {"notes", "tea", "PORT=1", "name: ann", "bud", "found", "far"}
    assert set(texts) - {"colon"} == wanted
    assert os.name == "nt" or "colon" in texts

    outside = [
        "work:../api_keys.yaml",
        "work:tea-shop/../../api_keys.yaml",
        "work:/../codex-auth.json",
        # A letter of a drive is no name on Windows, and there is none on a phone.
        f"work:{phone.as_posix().rpartition(':')[2]}/kt/api_keys.yaml",
        "work:./notes.md",
        "work:tea-shop//menu.md",
        "sessions:a.kohakutr",
        "gems:nori/gem.json",
        "gems:nori/diary.jsonl",
        "gems:../api_keys.yaml",
        "gems:../sessions/a.kohakutr",
        "gems:nori/home/../diary.jsonl",
        "member:../host-token",
        "api_keys.yaml",
        ":api_keys.yaml",
        "",
    ]
    for act in (("read",), ("inside",), ("rename", "x"), ("delete",)):
        asked = [(act[0], one, *act[1:]) for one in outside]
        assert ask(built, phone, *asked) == ["REFUSED"] * len(outside), act
    made = [("make", one, "x") for one in outside]
    assert set(ask(built, phone, *made)) == {"REFUSED"}
    # The folders themselves stay: they are KT's.
    bases = ["work:", "project:", "buds:", "member:", "gems:", "gems:nori/home"]
    assert set(ask(built, phone, *(("delete", one) for one in bases))) == {"REFUSED"}
    assert set(ask(built, phone, *(("rename", one, "x") for one in bases))) == {
        "REFUSED"
    }
    assert (phone / "kt/work/notes.md").read_text() == "notes"


@pytest.mark.skipif(os.name == "nt", reason="links need a right of their own there")
def test_a_link_leads_nowhere_a_folder_does_not(built, phone):
    """A creature may link what it likes; the app reads with the rights of KT itself."""
    kt, shop = phone / "kt", phone / "kt/work/tea-shop"
    (shop / "key").symlink_to(kt / "api_keys.yaml")
    (shop / "all").symlink_to(kt)
    (shop / "up").symlink_to("../..")
    (shop / "gone").symlink_to("nothing")
    (shop / "later").symlink_to(kt / "config.toml")
    (shop / "hooks").symlink_to(".git/hooks")
    (shop / ".git/hooks").mkdir(parents=True)
    (shop / ".git/hooks/pre-commit").write_text("hook")
    (shop / "leaf").symlink_to(kt / "buds/shop-1/leaf")
    names = ask(built, phone, ("inside", "work:tea-shop"))[0].split("\t")
    assert {n.removeprefix("work:tea-shop/") for n in names} == {
        ".env",
        "a:b",
        "leaf",
        "menu.md",
    }
    through = [
        "work:tea-shop/key",
        "work:tea-shop/all/api_keys.yaml",
        "work:tea-shop/all/sessions/a.kohakutr",
        "work:tea-shop/up/codex-auth.json",
        # A file KT makes only later, and what the listing leaves out: git runs its hooks.
        "work:tea-shop/later",
        "work:tea-shop/up/config.toml",
        "work:tea-shop/.git/hooks/pre-commit",
        "work:tea-shop/hooks/pre-commit",
    ]
    for act in ("read", "write"):
        asked = [(act, one) for one in through]
        assert ask(built, phone, *asked) == ["REFUSED"] * len(through), act
    assert not (kt / "config.toml").exists()
    assert (shop / ".git/hooks/pre-commit").read_text() == "hook"
    assert ask(
        built,
        phone,
        ("make", "work:tea-shop/all", "new"),
        ("make", "work:tea-shop/up", "new"),
        ("delete", "work:tea-shop/all/sessions"),
        ("rename", "work:tea-shop/key", "k"),
        ("folder", "work:", ".git"),
        ("rename", "work:tea-shop/menu.md", ".git"),
        ("write", "work:tea-shop/new.md"),
        # One within the folders is followed, but an app that got the shop did not get it.
        ("read", "work:tea-shop/leaf/menu.md"),
        ("below", "work:tea-shop", "work:tea-shop/menu.md"),
        ("below", "work:tea-shop", "work:tea-shop/leaf/menu.md"),
        ("below", "work:tea", "work:tea-shop/menu.md"),
        ("below", "work:", "gems:nori/home/found.md"),
    ) == [*["REFUSED"] * 6, "written", "bud", "true", "false", "false", "true"]
    # What a link leads to stays when the link, or the folder it lies in, is deleted.
    assert (
        ask(built, phone, ("delete", "work:tea-shop/leaf"), ("delete", "work:tea-shop"))
        == ["deleted"] * 2
    )
    assert not shop.exists()
    assert (kt / "buds/shop-1/leaf/menu.md").read_text() == "bud"
    assert (kt / "api_keys.yaml").read_text() == "SECRET"

    # Even the folder itself may have been put in another place.
    shutil.rmtree(kt / "buds")
    (kt / "buds").symlink_to(kt / "sessions")
    shutil.rmtree(kt / "work")
    (kt / "work").symlink_to(kt)
    assert set(
        ask(
            built,
            phone,
            ("inside", "work:"),
            ("inside", "buds:"),
            ("read", "work:api_keys.yaml"),
            ("read", "buds:a.kohakutr"),
        )
    ) == {"REFUSED"}


def test_files_are_made_renamed_and_deleted(built, phone):
    said = ask(
        built,
        phone,
        ("make", "work:tea-shop", "menu.md"),
        ("make", "work:", "../out.md"),
        ("folder", "gems:nori/home", "茶"),
        ("make", "gems:nori/home/茶", "a.md"),
        ("rename", "work:notes.md", "tea-shop"),
        ("rename", "work:notes.md", "../sessions/x"),
        ("rename", "work:tea-shop/menu.md", "Menu 2.md"),
        ("delete", "gems:nori/home/茶"),
        ("above", "work:tea-shop/menu.md"),
        ("above", "gems:nori/home/a"),
        ("id", phone / "kt/work/tea-shop/Menu 2.md"),
        ("id", phone / "kt/gems/nori/home"),
        ("id", phone / "kt/api_keys.yaml"),
        ("id", phone / "kt/workshop/key"),
    )
    assert said == [
        "work:tea-shop/menu (1).md",
        "work:.._out.md",
        "gems:nori/home/茶",
        "gems:nori/home/茶/a.md",
        "REFUSED",
        "work:.._sessions_x",
        "work:tea-shop/Menu 2.md",
        "deleted",
        "work:tea-shop",
        "gems:nori/home",
        "work:tea-shop/Menu 2.md",
        "gems:nori/home",
        "null",
        "null",
    ]
    assert (phone / "kt/work/tea-shop/Menu 2.md").read_text() == "tea"
    assert (phone / "kt/work/.._sessions_x").read_text() == "notes"
    assert not (phone / "kt/gems/nori/home/茶").exists()


def test_the_files_app_leaves_out_what_the_file_view_of_kt_does(built, phone):
    shop = phone / "kt/work/tea-shop"
    source = SHOWN.read_text(encoding="utf-8").partition("LEFT_OUT =")[2]
    named = [part for part in source.partition("));")[0].split('"')[1::2]]
    for name in [*named, "node_modules", ".git", "tea.egg-info", ".github", "build"]:
        (shop / name).mkdir(exist_ok=True)
    tree = asyncio.run(get_file_tree(str(shop)))
    ours = {one["name"] for one in tree["children"]}
    listed = ask(built, phone, ("inside", "work:tea-shop"))[0].split("\t")
    assert {one.rpartition("/")[2] for one in listed} == ours
    assert {".env", ".github", "build"} <= ours and not {".git", *named} & ours
