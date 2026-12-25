"""Creatures and modules of the open workspace, made and changed over HTTP."""

import pytest

from kohakuterrarium.core.config.words import in_all_languages

BAD = "%2e%2e%2fescape.md"


@pytest.mark.parametrize(
    "asked, status, code",
    [
        ("GET creatures/ghost", 404, "not_found"),
        ("GET creatures/.hidden", 400, "unsafe_path"),
        ("GET creatures/broken", 400, "invalid_config"),
        ("PUT creatures/broken config={'name':'x'}", 400, "invalid_config"),
        ("GET creatures/ghost/prompts/system.md", 404, "not_found"),
        (f"GET creatures/there/prompts/{BAD}", 400, "unsafe_path"),
        (f"PUT creatures/there/prompts/{BAD} content=x", 400, "unsafe_path"),
        ("PUT creatures/there prompts={'../evil.md':'x'}", 400, "unsafe_path"),
        ("POST creatures name=there", 409, "name_exists"),
        ("POST creatures name=.dotted", 400, "invalid_name"),
        ("POST creatures name=x starter=nope", 400, "unknown_starter"),
        ("POST creatures name=x fork_from=@ghost/x", 404, "source_not_found"),
        ("DELETE creatures/there", 428, "confirm_required"),
        ("DELETE creatures/ghost?confirm=true", 404, "not_found"),
        ("DELETE creatures/.dotted?confirm=true", 400, "invalid_name"),
        ("GET modules/no-kind", 400, "unknown_kind"),
        ("GET modules/no-kind/x/wiring", 400, "unknown_kind"),
        ("POST modules/no-kind name=x", 400, "unknown_kind"),
        ("PUT modules/no-kind/x mode=simple", 400, "unknown_kind"),
        ("GET modules/tools/ghost", 404, "not_found"),
        ("GET modules/tools/ghost/doc", 404, "not_found"),
        ("PUT modules/tools/ghost/doc content=x", 404, "not_found"),
        ("GET modules/plugins/ghost/wiring", 404, "not_found"),
        ("POST modules/triggers/ghost/check a=1", 404, "not_found"),
        ("POST modules/tools/ghost/try a=1", 404, "not_found"),
        ("POST modules/tools/.bad/try a=1", 400, "invalid_name"),
        ("POST modules/tools/tool/plug creatures=['ghost']", 404, "not_found"),
        ("GET modules/tools/.bad", 400, "invalid_name"),
        ("GET modules/tools/.bad/doc", 400, "invalid_name"),
        ("PUT modules/tools/.bad/doc content=x", 400, "invalid_name"),
        ("POST modules/tools name=.bad", 400, "invalid_name"),
        ("POST modules/tools name=tool", 409, "name_exists"),
        ("POST modules/tools name=t template=nope", 400, "unknown_starter"),
        ("POST modules/tools name=t plug_into=['ghost']", 404, "creature_not_found"),
        ("PUT modules/tools/tool mode=raw", 400, "invalid_input"),
        ("PUT modules/tools/tool mode=nonsense", 400, "invalid_input"),
        ("DELETE modules/tools/tool", 428, "confirm_required"),
        ("DELETE modules/tools/ghost?confirm=true", 404, "not_found"),
        ("DELETE modules/tools/.bad?confirm=true", 400, "invalid_name"),
        ("POST manifest/sync kind=no-kind name=x", 400, "unknown_kind"),
        ("POST manifest/sync kind=tools name=ghost", 404, "not_found"),
        ("POST manifest/sync kind=tools name=.bad", 400, "invalid_name"),
    ],
)
async def test_what_is_refused_says_why_and_changes_nothing(shelf, asked, status, code):
    for name in ("there", "broken"):
        shelf.ws.scaffold_creature(name, None)
    broken = shelf.root / "creatures" / "broken" / "config.yaml"
    broken.write_text("name: [", encoding="utf-8")
    await shelf.ask("POST", "/modules/tools", 201, name="tool")
    before = {p: p.read_bytes() for p in shelf.home.rglob("*") if p.is_file()}
    method, url, *words = asked.split(" ")
    body = {}
    for word in words:
        name, value = word.split("=", 1)
        body[name] = eval(value) if value[0] in "[{" else value
    answer = await shelf.ask(method, f"/{url}", status, **body)
    assert answer["detail"]["code"] == code
    after = {p: p.read_bytes() for p in shelf.home.rglob("*") if p.is_file()}
    assert after == before


async def test_a_config_nobody_can_read_says_where_without_the_folder(shelf):
    shelf.ws.scaffold_creature("broken", None)
    config = shelf.root / "creatures" / "broken" / "config.yaml"
    config.write_text("name: [", encoding="utf-8")
    answer = await shelf.ask("GET", "/creatures/broken", 400)
    message = answer["detail"]["message"]
    assert message.startswith("not valid YAML at line ")
    assert "config.yaml" not in message and in_all_languages(message)


async def test_a_creature_from_its_starter_to_its_removal(shelf):
    ask = shelf.ask
    made = await ask(
        "POST",
        "/creatures",
        201,
        name="dev",
        starter="researcher",
        description="finds things",
        purpose="Tracks papers.",
        model="m1",
    )
    config = made["config"]
    assert (config["description"], config["controller"]["llm"]) == (
        "finds things",
        "m1",
    )
    assert "web_search" in [tool["name"] for tool in config["tools"]]
    assert "Tracks papers." in made["prompts"]["prompts/system.md"]

    await ask("PUT", "/creatures/dev/prompts/system.md", content="be terse")
    read = await ask("GET", "/creatures/dev/prompts/system.md")
    assert read["content"] == "be terse"
    changed = {**config, "description": "updated"}
    await ask("PUT", "/creatures/dev", config=changed, prompts={})

    source = str(shelf.root / "creatures" / "dev")
    fork = await ask("POST", "/creatures", 201, name="dev2", fork_from=source)
    assert fork["config"]["name"] == "dev2"
    assert fork["config"]["description"] == "updated"
    assert fork["config"]["tools"] == config["tools"]

    # What is saved under a new name is made.
    await ask("PUT", "/creatures/new", config={"name": "new"}, prompts={})
    await ask("DELETE", "/creatures/dev?confirm=true")
    left = {row["name"] for row in await ask("GET", "/creatures")}
    assert left == {"dev2", "new"}


async def test_a_module_from_its_starter_to_its_removal(shelf):
    ask, url = shelf.ask, "/modules/plugins/guard"
    for name in ("a", "b"):
        shelf.ws.scaffold_creature(name, None)
    made = await ask(
        "POST",
        "/modules/plugins",
        201,
        name="guard",
        template="tool_guard",
        plug_into=["a"],
    )
    file = shelf.root / "modules" / "plugins" / "guard.py"
    assert made["raw_source"] == file.read_text(encoding="utf-8")
    wiring = await ask("GET", f"{url}/wiring")
    assert wiring["users"] == ["a"] and wiring["ref"] == str(file.resolve())
    plugged = await ask("POST", f"{url}/plug", creatures=["a", "b"])
    assert plugged == {"changed": ["b"], "users": ["a", "b"]}
    unplugged = await ask("POST", f"{url}/unplug", creatures=["a"])
    assert unplugged == {"changed": ["a"], "users": ["b"]}
    assert shelf.ws.load_creature("a")["config"].get("plugins") == []

    assert (await ask("GET", f"{url}/doc"))["content"] == ""
    await ask("PUT", f"{url}/doc", content="# How")
    assert (await ask("GET", f"{url}/doc"))["content"] == "# How"
    first = await ask("POST", "/manifest/sync", kind="plugins", name="guard")
    again = await ask("POST", "/manifest/sync", kind="plugins", name="guard")
    assert (first["added"], again["added"]) == (True, False)
    await ask("DELETE", f"{url}?confirm=true")
    assert await ask("GET", "/modules/plugins") == []


async def test_a_module_that_does_not_load_or_cannot_be_changed_by_a_form(shelf):
    ask = shelf.ask
    await ask("POST", "/modules/triggers", 201, name="tick")
    well = await ask("POST", "/modules/triggers/tick/check")
    assert well == {"ok": True, "errors": [], "loaded": "TickTrigger"}
    file = shelf.root / "modules" / "triggers" / "tick.py"
    file.write_text("class TickTrigger:\n    pass\n", encoding="utf-8")
    ill = await ask("POST", "/modules/triggers/tick/check")
    assert ill["errors"][0]["code"] == "wrong_type"

    said = 'Reads """notes""" in C:\\new and says "so"'
    made = await ask("POST", "/modules/tools", 201, name="tool", description=said)
    assert made["form"]["description"] == said
    tried = await ask("POST", "/modules/tools/tool/try", args={"text": "hi"})
    assert (tried["ok"], tried["output"]) == (True, "hi")
    file = shelf.root / "modules" / "tools" / "tool.py"
    file.write_text("# no class here\n", encoding="utf-8")
    form = {"class_name": "Tool", "tool_name": "tool", "description": "d"}
    answer = await ask(
        "PUT",
        "/modules/tools/tool",
        422,
        mode="simple",
        form={**form, "execution_mode": "direct"},
        execute_body="return None",
    )
    assert answer["detail"]["code"] == "roundtrip_failed"
    assert file.read_text(encoding="utf-8") == "# no class here\n"


async def test_a_skill_is_switched_off_and_on(shelf):
    folder = shelf.root / ".kt" / "skills" / "flip"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: flip\ndescription: d\n---\nbody")
    for enabled in (True, False, True):
        found = {row["name"]: row for row in await shelf.ask("GET", "/skills")}
        assert (found["flip"]["origin"], found["flip"]["enabled"]) == (
            "project",
            enabled,
        )
        turned = await shelf.ask("POST", "/skills/flip/toggle")
        assert turned == {"name": "flip", "enabled": not enabled}
    await shelf.ask("POST", "/skills/ghost/toggle", 404)


async def test_what_is_opened_says_how_its_parts_are_named(shelf):
    ask = shelf.ask
    module = shelf.packages / "kit" / "modules" / "tools" / "t.py"
    module.parent.mkdir(parents=True)
    module.write_text("x = 1\n")
    project = await ask("GET", "/workspace/project")
    assert (project["ref"], project["exists"]) == ("@", False)
    opened = await ask("POST", "/workspace/open", path="@")
    assert (opened["ref_prefix"], opened["is_project"]) == ("@", True)
    assert (await ask("GET", "/workspace/project"))["exists"]

    await ask("POST", "/creatures", 201, name="helper")
    await ask("POST", "/modules/tools", 201, name="mine")
    body = await ask("GET", "/workspace")
    assert [c["ref"] for c in body["creatures"]] == ["@/creatures/helper"]
    assert "@/modules/tools/mine.py" in [m["ref"] for m in body["modules"]["tools"]]
    # Where a session starts it is found at once, and gone at once.
    found = [row["path"] for row in await ask("GET", "/found")]
    assert "@/creatures/helper" in found
    await ask("DELETE", "/creatures/helper?confirm=true")
    assert "@/creatures/helper" not in [r["path"] for r in await ask("GET", "/found")]

    kit = await ask("POST", "/workspace/open", path="@kit")
    assert (kit["ref_prefix"], kit["is_project"]) == ("@kit", False)
    assert "@kit/modules/tools/t.py" in [m["ref"] for m in kit["modules"]["tools"]]

    for path in ("@ghost", str(module), str(shelf.home / "none")):
        await ask("POST", "/workspace/open", 400, path=path)
    await ask("POST", "/workspace/close", 204)
    await ask("GET", "/workspace", 409)
