"""Which pictures a copy for another person brings, and under which path it has them."""

import asyncio
from contextlib import closing
from urllib.parse import quote

import pytest

from kohakuterrarium.session.pearls.record import EVENT_TYPE, new_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    carried_file,
)
from kohakuterrarium.studio.persistence.giving.copies import Receiver, give_session
from kohakuterrarium.studio.sessions.giving.along import files_along_session
from kohakuterrarium.studio.sessions.giving.reach import Reach
from kohakuterrarium.studio.sessions.giving.shown import files_shown
from kohakuterrarium.studio.sessions.pearls.giving import give_pearl
from kohakuterrarium.terrarium.graph.manifest import (
    MANIFEST_KEY,
    GraphManifest,
    ManifestCreature,
    manifest_to_dict,
)

PNG = b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize(
    "kind, text, data, paths",
    [
        ("doc", "![a](<my fern.png>) ![b](old%20fern.png)", None, ["my", "old"]),
        ("doc", "`![a](no.png)` ![b](https://x.org/a.png) ![c](#top)", None, []),
        ("doc", "![a][one]\n\n[one]: my%20fern.png", None, ["my"]),
        ("page", "<img src='my fern.png'><a href=\"//x.org/a.png\">", None, ["my"]),
        ("page", "", {"rows": [{"at": "my fern.png"}, "a word"]}, ["my"]),
        ("code", "![a](no.png)", None, []),
    ],
)
def test_the_pictures_of_a_pearl_are_told_from_the_rest(kind, text, data, paths):
    found = [one.path for one in files_shown(kind, text, data)]
    assert found == [f"{name} fern.png" for name in paths]


@pytest.mark.parametrize("path", ["C:\\ferns\\a b.png", "/home/mia/a b.png"])
def test_a_whole_path_is_found_however_it_is_written(path):
    """As it is, quoted, as an address, and in what a page was given."""
    address = "file:///" + path.replace("\\", "/").lstrip("/").replace(" ", "%20")
    for kind, text, data in (
        ("doc", f"![a](<{path}>)", None),
        ("page", f"<img src='{path}'>", None),
        ("page", "", {"at": path}),
    ):
        assert [one.path for one in files_shown(kind, text, data)] == [path]
    (one,) = files_shown("doc", f"![a]({address})")
    assert one.path == path.replace("\\", "/")


def test_two_creatures_with_a_picture_of_one_name_keep_each_their_own(tmp_path):
    """Each works in a folder of its own; the copy says neither, and shows both."""
    path = tmp_path / "team.kohakutr"
    store = SessionStore(str(path))
    store.init_meta("team", "terrarium", "", str(tmp_path), ["ann", "bob"])
    members = []
    for name in ("ann", "bob"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "a.png").write_bytes(PNG + name.encode())
        members.append(
            ManifestCreature(name, name, {"name": name}, None, str(folder), True, None)
        )
        whole = (folder / "a.png").as_posix()
        text = f"![a](a.png) ![b](<{whole}>) ![c](gone.png)".encode()
        store.write_artifact(f"pearls/{name}.md", text)
        kind = {"media_type": "text/markdown", "size": len(text)}
        made = new_version(name, "doc", "Plan", f"pearls/{name}.md", **kind)
        store.append_event(name, "user_message", {"content": "hi"}, turn_index=1)
        store.append_event(name, EVENT_TYPE, made)
    graph = GraphManifest("team", tuple(members), (), (), ())
    store.meta[MANIFEST_KEY] = manifest_to_dict(graph)
    store.close(update_status=False)

    # Also when it is given on, by somebody whose creatures share one folder.
    for by, person in (("mia", "tom"), ("tom", "eve")):
        taken = asyncio.run(files_along_session(None, path, Reach()))
        assert (taken.missing, taken.away) == (["gone.png"], "")
        to = Receiver(tmp_path / person, tmp_path / f"work of {person}")
        made = give_session(path, to, by, files=taken.files)
        (path,) = to.sessions.glob(f"{made.session}.kohakutr*[0-9r]")
        kept = artifacts_folder(path)
        for name in ("ann", "bob"):
            text = (kept / f"pearls/{name}.md").read_text("utf-8")
            assert text == "![a](a.png) ![b](<a.png>) ![c](gone.png)"
            found = carried_file(kept, "a.png", name)
            assert found.read_bytes() == PNG + name.encode()


@pytest.mark.parametrize("escaped", [False, True])
def test_a_picture_that_only_the_data_of_a_page_names_comes_along(tmp_path, escaped):
    """The copy names it by its place, in a session with every version and alone."""
    folder, path = tmp_path / "shed", tmp_path / "shed.kohakutr"
    folder.mkdir()
    (folder / "my a.png").write_bytes(PNG)
    whole = (folder / "my a.png").as_posix()
    whole, place = (quote(whole), "my%20a.png") if escaped else (whole, "my a.png")
    gone = f"{folder.as_posix()}/gone.png"
    data = {"pics": [{"at": whole}, f"see '{whole}'", gone], "n": 1}
    store = SessionStore(str(path))
    store.init_meta("shed", "agent", "", str(folder), ["ann"])
    store.write_artifact("apps/docs/p.html", b"<p>Album</p>")
    kind = {"media_type": "text/html", "size": 12, "data": data}
    made = new_version("p", "page", "Album", "apps/docs/p.html", **kind)
    store.append_event("ann", "user_message", {"content": "hi"}, turn_index=1)
    spec = {"sha256": "p", "document_url": "/x", "data": data}
    page = {"widget_id": "p", "renderer": "kt.app", "title": "Album", "spec": spec}
    store.append_event("ann", "widget", page)
    store.append_event("ann", EVENT_TYPE, made)
    store.close(update_status=False)

    taken = asyncio.run(files_along_session(None, path, Reach()))
    assert taken.missing == [gone]
    to = Receiver(tmp_path / "tom", tmp_path / "work")
    coming = {"files": taken.files, "places": taken.places}
    session = give_session(path, to, "mia", **coming)
    alone = asyncio.run(give_pearl(None, path, "ann", "p", to.sessions, "mia", Reach()))
    assert alone.pictures == (gone,)
    told = {"pics": [{"at": place}, f"see '{place}'", gone], "n": 1}
    for copy in (session, alone):
        (file,) = to.sessions.glob(f"{copy.session}.kohakutr*[0-9r]")
        found = carried_file(artifacts_folder(file), "my a.png", "ann")
        assert found.read_bytes() == PNG
        with closing(SessionStore.open_readonly(file)) as store:
            events = {one["type"]: one for one in store.get_events("ann")}
        assert events["widget"]["spec"]["data"] == told
        assert events[EVENT_TYPE]["data"] == told
