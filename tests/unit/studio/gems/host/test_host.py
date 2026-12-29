"""``studio/gems/host/host.py``."""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
)
from kohakuterrarium.studio.chat.record import ChatRecord, Link
from kohakuterrarium.studio.gems import view
from kohakuterrarium.studio.gems.host import session
from kohakuterrarium.studio.gems.host.host import GemHost
from kohakuterrarium.studio.manage.caller import Reach

from tests.helpers.managers.gem_life import CREATURE, HOUR, MONDAY, call


async def test_a_wrong_description_makes_nothing(life, ruby, tmp_path):
    wrong = [
        {},
        {"name": " "},
        {"name": "x" * 61},
        {"name": "Opal", "looks_after": ["relative"]},
        {"name": "Opal", "looks_after": [str(tmp_path / "missing")]},
        {"name": "Opal", "purpose": 3},
        {"name": "Opal", "settings": {"rhythm": "off"}},
    ]
    for values in wrong:
        with pytest.raises(InvalidRequestError):
            await life.host.create(values)
    with pytest.raises(ConflictError):
        await life.host.create({"name": "ruby"})
    with pytest.raises(InvalidRequestError):
        await life.host.change("ruby", {"purpose": "new", "settings": {"slots": ["x"]}})
    assert ruby.gem.purpose == ""
    assert life.host.living() == [ruby]
    assert [p.name for p in ruby.folder.path.parent.iterdir()] == ["ruby"]


async def test_one_whose_bots_cannot_be_read_waits_and_keeps_them(
    life, ruby, monkeypatch
):
    door, read = ruby.folder.path / "chat" / "door.json", Path.open
    await life.end()
    record = ChatRecord.load(door)
    record.links.append(Link("a", "discord"))
    record.save()

    def held(self, *args, **kwargs):
        if self == door:
            raise PermissionError(13, "in use", str(self))
        return read(self, *args, **kwargs)

    with monkeypatch.context() as while_held:
        while_held.setattr(Path, "open", held)
        await life.begin()
        assert life.host.living() == [] == life.host.elsewhere()
    await life.host.tend()
    assert [link.id for link in life.ruby.places.door.record.links] == ["a"]


async def test_a_result_rings_only_where_the_user_wants_it(life, ruby):
    assert view.row(ruby)["ringing"] == []
    drawn = 'done\n<ui><button send="Go">Go on</button></ui>'
    ruby.folder.results.add(drawn, now=ruby.now(), settings=ruby.gem.settings)
    now = ruby.now()
    [due] = view.row(ruby)["ringing"]
    assert (due["id"], due["at"], due["ring_at"]) == ("r1", now, now)
    # A notice has words for what only a page can draw.
    assert "Go on" in due["text"] and "<" not in due["text"]
    await life.host.change("ruby", {"settings": {"app_notices": False}})
    assert view.row(ruby)["ringing"] == []
    assert view.row(ruby)["unopened_results"] == 1


async def test_without_a_folder_it_reads_every_project(life, tmp_path):
    """Also as a creature that is told what lies outside its working folder."""
    reader = life.folder / "reader"
    reader.mkdir()
    config = CREATURE.format(name="reader").replace('pwd_guard: "off"\n', "")
    for tool in ("read", "grep"):
        config = config.replace("tools:\n", f"tools:\n  - {{name: {tool}}}\n")
    (reader / "config.yaml").write_text(config, encoding="utf-8")
    project = tmp_path / "elsewhere"
    project.mkdir()
    (project / "note.txt").write_text("the kettle is blue", encoding="utf-8")
    life.minds.gem = [
        call("read", path=str(project / "note.txt"))
        + call("grep", pattern="kettle", path=str(project)),
        "Read.",
    ]
    gem = await life.host.create({"name": "Opal", "creature": str(reader)})
    await life.settled()
    messages = gem.session.creature.agent.controller.conversation.snapshot_messages()
    said = str(messages[1:])
    assert said.count("the kettle is blue") == 2
    assert "outside the working directory" not in said
    assert gem.gem.looks_after == []


async def test_two_at_once_with_one_name(life):
    made = await asyncio.gather(
        *(life.host.create({"name": "琥珀"}) for _ in range(2)), return_exceptions=True
    )
    assert sorted(type(m).__name__ for m in made) == ["ConflictError", "LivingGem"]
    other = await life.host.create({"name": "翡翠"})
    assert [g.gem.id for g in life.host.living()] == ["gem", "gem-2"]
    assert life.host.get("翡翠") is other
    await life.settled()


async def test_a_change_holds_at_once_and_is_stored(life, ruby):
    await life.host.change("Ruby", {"name": "Rubin", "settings": {"slots": ["12:00"]}})
    assert ruby.next().at == MONDAY + 12 * HOUR
    assert ruby.folder.load().name == "Rubin"
    await life.pass_time(2 * 3600)
    assert "You are Rubin, the personal assistant" in life.minds.read[-1]


async def test_one_process_at_a_time_lets_it_live(life, ruby):
    second = GemHost(
        life.service, Reach(session_dir=life.folder / "sessions"), life.clock
    )
    await second.tend()
    assert second.living() == []
    assert [gem.name for gem in second.elsewhere()] == ["Ruby"]
    with pytest.raises(ConflictError):
        second.get("ruby")
    with pytest.raises(ConflictError):
        await second.create({"name": "ruby"})
    # What is said of Ruby, now Opal, never reaches another one that is called Ruby.
    await life.host.change("ruby", {"name": "Opal"})
    other = await second.create({"name": "Ruby"})
    await life.settled()
    for name in ("ruby", "opal"):
        with pytest.raises(ConflictError):
            second.get(name)
    with pytest.raises(ConflictError):
        await second.remove("ruby")
    assert second.get("ruby-2") is second.get("RUBY") is other
    await second.remove("ruby-2")

    await life.host.stop()
    await second.tend()
    assert [g.name for g in second.living()] == ["Opal"] and not second.elsewhere()
    await life.host.tend()
    assert [gem.name for gem in life.host.elsewhere()] == ["Opal"]
    folder = second.get("Opal").folder.path
    await second.remove("Opal")
    assert not folder.exists(), "nothing of it stays"
    await life.host.tend()
    assert life.host.elsewhere() == []
    await second.stop()


async def test_after_a_start_a_few_load_at_a_time_and_a_slow_one_holds_up_nobody(
    life, tmp_path, monkeypatch
):
    names = ["Agate", "Beryl", "Onyx", "Opal"]
    for name in names:
        await life.host.create({"name": name, "creature": str(tmp_path / "jewel")})
    await life.settled()
    await life.end()
    resume, begun, loading, most = session.resume_session, [], set(), 0
    others_are_in = asyncio.Event()

    async def watched(service, path, **options):
        nonlocal most
        begun.append(path)
        loading.add(path)
        most = max(most, len(loading))
        if len(begun) == 1:
            await asyncio.wait_for(others_are_in.wait(), 30)
        found = await resume(service, path, **options)
        loading.discard(path)
        if len(begun) == len(names) and len(loading) == 1:
            others_are_in.set()
        return found

    monkeypatch.setattr(session, "resume_session", watched)
    await life.begin()
    await life.settled()
    assert len(set(begun)) == len(names) and most == 2
    assert all(gem.session.creature.is_running for gem in life.host.living())


async def test_a_gem_from_before_the_accounts_lives_beside_one_of_the_same_name(
    life, ruby
):
    """Somebody made it again, because it slept: both live, each in its own folder."""
    await life.host.stop()
    before, own = life.folder / "sessions", life.folder / "users" / "1" / "sessions"
    alone = GemHost(life.service, Reach(session_dir=own), life.clock)
    made = await alone.create({"name": "Ruby"})
    await life.settled()
    await alone.stop()
    host = GemHost(
        life.service, Reach(session_dir=own, earlier_dirs=(before,)), life.clock
    )
    await host.start()
    places = {gem.gem.id: gem.folder.path for gem in host.living()}
    assert places == {"ruby": made.folder.path, "ruby-2": ruby.folder.path}
    await host.change("ruby-2", {"name": "Rubin"})
    await host.tend()
    assert len(host.living()) == 2
    await host.stop()
    await life.host.start()
    assert [gem.name for gem in life.host.living()] == ["Rubin"]


async def test_a_broken_file_does_not_stop_the_others(life, ruby):
    broken = ruby.folder.path.parent / "opal"
    broken.mkdir()
    (broken / "gem.json").write_text("{", encoding="utf-8")
    await life.host.stop()
    await life.host.start()
    assert [g.name for g in life.host.living()] == ["Ruby"]
    with pytest.raises(NotFoundError):
        life.host.get("opal")
    assert (broken / "gem.json").read_text(encoding="utf-8") == "{"
