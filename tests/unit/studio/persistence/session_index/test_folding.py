"""Which row of the list a session is found in, for merges and teams no journey makes."""

import pytest

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.session.store.team.steps import note_step
from kohakuterrarium.studio.persistence.session_index import SessionIndex
from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.studio.persistence.session_index.reconcile import reconcile
from kohakuterrarium.studio.persistence.session_index.removed import mark_removed


def _entry(name: str, into: str, day: int, **more) -> SessionIndexEntry:
    return SessionIndexEntry(
        filename=f"{name}.kohakutr",
        name=name,
        file_mtime=1.0,
        file_size=1,
        preview=f"words of {name}",
        config_path="",
        agents=[],
        pwd=f"/{name}",
        config_type="agent",
        status="completed" if into else "running",
        last_active=f"2026-01-{day:02d}T00:00:00",
        created_at="2026-01-01T00:00:00",
        format_version=3,
        node_id="",
        merged_into=into,
        **more,
    )


@pytest.fixture
def index(tmp_path):
    index = SessionIndex(tmp_path / "index.kv")
    yield index
    index.close()


@pytest.mark.parametrize(
    ("into", "found_as"),
    [
        ({"a": "b", "b": "c", "c": ""}, {"a": "c", "b": "c", "c": "c"}),
        ({"a": "gone", "b": "a"}, {"a": "a", "b": "a"}),
        ({"a": "b", "b": "a"}, {"a": "a", "b": "b"}),
        ({"a": "a"}, {"a": "a"}),
    ],
    ids=["a chain", "its successor was deleted", "a loop", "itself"],
)
def test_a_merged_session_is_found_as_the_last_one_there(index, into, found_as):
    index.upsert_many(
        _entry(name, target, day) for day, (name, target) in enumerate(into.items(), 1)
    )
    listed = sorted(set(found_as.values()))
    page = index.list(limit=1, sort="name", order="asc")
    assert (page.rows[0]["name"], page.total) == (listed[0], len(listed))
    for name, home in found_as.items():
        rows = index.list(search=f'"words of {name}"').rows
        assert [row["name"] for row in rows] == [home]
        # The folder it was in still has it, under the one it went into.
        place = ("", f"/{name}")
        rows = index.list(locations={place}).rows
        assert [row["name"] for row in rows] == [home]
        assert index.location_counts()[place][0] == 1
        under = [row["name"] for row in index.merged_under(home)]
        assert (name in under) is (name != home)
    assert len(index.matching(every_file=True)) == len(into)


@pytest.mark.parametrize(
    ("teams", "into", "rows"),
    [
        ({"a": "ab", "b": "ab"}, {}, {"a": "ab"}),
        ({"a": "abc", "b": "abc", "c": "ac"}, {}, {"a": "abc"}),
        ({"a": "ab", "b": ""}, {}, {"a": "", "b": ""}),
        ({"a": "ab"}, {}, {"a": ""}),
        ({"a": "ab", "b": "ab", "c": "", "d": ""}, {"c": "b"}, {"a": "ab", "d": ""}),
        ({"a": "ac", "b": "bc", "c": "bc"}, {"a": "c"}, {"b": "bc"}),
    ],
    ids=[
        "a team",
        "joined one after the other",
        "one left it",
        "one was deleted",
        "a session was merged into the second",
        "the first one was merged into another",
    ],
)
def test_a_team_on_several_machines_is_one_row(index, teams, into, rows):
    index.upsert_many(
        _entry(
            name,
            into.get(name, ""),
            day,
            team={} if name in into else {one: f"w-{one}" for one in named},
        )
        for day, (name, named) in enumerate(teams.items(), 1)
    )
    page = index.list(sort="name", order="asc")
    assert page.total == len(rows)
    parts = {row["name"]: "".join(p["name"] for p in row["parts"]) for row in page.rows}
    assert parts == rows
    for name in teams:
        (row,) = index.list(search=f'"words of {name}"').rows
        home = into.get(name, name)
        assert home == row["name"] or home in parts[row["name"]]
    # A team is in the folder of one part; what was merged keeps its own.
    counts = index.location_counts()
    others = {one for lead, team in rows.items() for one in team if one != lead}
    assert {pwd: n for (_, pwd), (n, _) in counts.items()} == {
        f"/{name}": 1 for name in teams if name not in others
    }


def test_the_row_of_a_team_tells_what_its_parts_say(index):
    talk = {"last_user": "hi", "last_reply": "hello", "turn_count": 2}
    one, two = (
        _entry(name, "", day, team={"a": "_host", "b": "w1"}, **more)
        for name, day, more in (("a", 1, {}), ("b", 2, {"title": "Ours", **talk}))
    )
    one.agents, two.agents, two.node_id = ["mika"], ["ren"], "w1"
    one.creatures, two.creatures = ["Mika"], ["ren"]
    index.upsert_many([one, two])
    (row,) = index.list(node_id="w1").rows
    assert (row["name"], row["node_id"], row["agents"]) == ("a", "", ["mika", "ren"])
    assert row["creatures"] == ["Mika", "ren"]
    assert (row["title"], row["last_active"][:10]) == ("Ours", "2026-01-02")
    assert {key: row[key] for key in talk} == talk


@pytest.mark.parametrize(
    ("here", "there", "shown"),
    [
        ({"title": "Ours"}, {"summary": "Bread"}, ("Ours", "Bread", "")),
        ({}, {"title": "Ours", "summary": "Bread"}, ("Ours", "Bread", "")),
        ({"summary": "Rye"}, {"summary": "Bread"}, ("", "Rye", "")),
        (
            {"kt_name": "ren"},
            {"summary": "Bread", "kt_name": "ren"},
            ("", "Bread", "ren"),
        ),
        ({"kt_name": "ren"}, {"preview": "Hello"}, ("", "Hello", "ren")),
        ({"kt_name": "ren"}, {}, ("", "", "ren")),
    ],
)
def test_a_team_is_called_the_same_whichever_part_leads(index, here, there, shown):
    """Fault: a team had the name of a creature as its title, and another one as soon as
    the machine of its first part was away."""
    for lead, machine in (("a", ("_host", "w1")), ("b", ("w1", "_host"))):
        parts = [here, there] if lead == "a" else [there, here]
        team = {"a": machine[0], "b": machine[1]}
        entries = [
            _entry(name, "", day, team=team) for name, day in (("a", 1), ("b", 2))
        ]
        for entry, node, more in zip(entries, machine, parts):
            said = {"preview": "", **more}
            for key, value in {"node_id": node, **said}.items():
                setattr(entry, key, value)
        index.upsert_many(entries)
        (row,) = index.list(sort="name").rows
        said = row["title"], row["summary"] or row["preview"]
        assert said == (shown[0], shown[1]), lead
        assert row["kt_name"] == shown[2]


@pytest.mark.parametrize(
    ("nodes", "began", "home", "listed"),
    [
        (("w1", ""), ("1", "2"), "b", "ab"),
        (("w1", ""), ("2", "1"), "b", "b"),
        (("", "w1"), ("2", "1"), "a", "ab"),
        (("w1", "w2"), ("2", "1"), "b", "b"),
        (("w1", "w2"), ("1", "2"), "a", "a"),
    ],
    ids=[
        "the second is here and joined",
        "the second is here and began",
        "the first is here and joined",
        "older second",
        "older first",
    ],
)
def test_a_team_is_in_the_folder_of_its_part_here_and_where_it_was_begun(
    index, nodes, began, home, listed
):
    parts = [_entry(name, "", 1, team={"a": "x", "b": "y"}) for name in "ab"]
    for part, node, at in zip(parts, nodes, began):
        part.node_id, part.created_at = node, f"2026-01-0{at}T00:00:00"
    index.upsert_many(parts)
    places = {name: (node, f"/{name}") for name, node in zip("ab", nodes)}
    (row,) = index.list().rows
    assert (row["name"], (row["node_id"], row["pwd"])) == ("a", places[home])
    assert index.location_counts().keys() == {places[name] for name in listed}
    for name in "ab":
        assert index.home_of(name)["name"] == home


@pytest.mark.parametrize(
    ("words", "names"),
    [
        ("invoices", ["a"]),
        ("設定", ["a"]),
        ("mail", ["a", "c"]),
        ("invoices 設定", ["a"]),
        ("設定 mail inv", ["a"]),
        ("invoices calendar", []),
        ('"mail invoices"', []),
    ],
)
def test_a_team_is_found_once_by_what_any_of_its_parts_say(index, words, names):
    team = {"a": "_host", "b": "w1"}
    said = [
        ("a", team, "invoices from the mail"),
        ("b", team, "請把設定頁面與 mail 整理一下"),
        ("c", {}, "the calendar and the mail"),
    ]
    entries = [_entry(name, "", 1, team=named) for name, named, _ in said]
    for entry, (_, _, text) in zip(entries, said):
        entry.preview = text
    index.upsert_many(entries)
    page = index.list(search=words, sort="name", order="asc")
    assert ([row["name"] for row in page.rows], page.total) == (names, len(names))


@pytest.mark.parametrize("first", ["home", "far"])
def test_a_team_stays_in_the_folder_it_was_begun_in(index, first):
    """A creature at home that joined would take the project of the far one away."""
    parts = [_entry(name, "", 1, team={"far": "w1", "home": "_host"}) for name in "ab"]
    for one, name in zip(parts, ("home", "far")):
        one.name, one.pwd, one.filename = name, f"/{name}", f"{name}.kohakutr"
        one.node_id = "w1" if name == "far" else ""
        one.created_at = f"2026-01-0{1 if name == first else 2}T00:00:00"
    index.upsert_many(parts)
    far = {("w1", "/far"): 1} if first == "far" else {}
    counts = index.location_counts()
    assert {at: n for at, (n, _) in counts.items()} == {("", "/home"): 1, **far}
    assert index.list(locations={("w1", "/far")}).total == len(far)


_TEAM = [{"on_node": "_host", "sid": "lead"}, {"on_node": "w1", "sid": "part"}]
_GONE = [{"on_node": "w2", "sid": "gone"}, {"on_node": "w1", "sid": "part"}]


@pytest.mark.parametrize(
    ("people", "left", "again", "team", "is_removed"),
    [
        ("a", "a", False, _TEAM, True),
        ("a", "", False, _TEAM, False),
        ("ab", "b", False, _TEAM, False),
        ("a", "a", True, _TEAM, False),
        ("a", "a", False, [], False),
        ("a", "a", False, _GONE, False),
    ],
    ids=["removed", "stopped", "one is left", "runs again", "split off", "team gone"],
)
def test_a_file_that_only_its_record_tells_as_removed(
    index, tmp_path, people, left, again, team, is_removed
):
    """A file without the mark is put into its team, and only when it is sure."""
    for name, members in (("lead", []), ("part", team)):
        store = SessionStore(tmp_path / f"{name}.kohakutr")
        store.init_meta(name, "agent", "", str(tmp_path), list(people))
        store.meta["cluster_members"] = members
        if name == "part":
            creatures = [{"name": one, "creature_id": one} for one in people]
            graph = {"graph_id": name, "creatures": creatures}
            stay = [one for one in creatures if one["name"] not in left]
            # The copy of it keeps the last graph that had somebody.
            store.meta[MANIFEST_KEY] = {**graph, "creatures": stay or creatures}
            note_step(store, name, {**graph, "creatures": stay}, graph)
        run_state.set_lifecycle(store, live=again)
        store.close(update_status=False)
    reconcile(index, tmp_path)
    assert mark_removed(index) == is_removed
    names = [row["name"] for row in index.list(sort="name", order="asc").rows]
    assert names == ["lead", "part"][: 1 if is_removed else 2]
