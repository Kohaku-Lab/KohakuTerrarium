"""Everything Studio can ask of a node; importing this module makes it known.

What a start does not need is offered by name and loaded when it is first asked.
"""

from types import ModuleType

from kohakuterrarium.studio.node import (
    memory,
    owners,
    process,
    rights,
)
from kohakuterrarium.studio.node.at_place import files as place_files
from kohakuterrarium.studio.node.attach import (
    chat,
    events,
    file_watch,
)
from kohakuterrarium.studio.node.creature import left_running, runtime, times
from kohakuterrarium.studio.node.files import actions as file_actions
from kohakuterrarium.studio.node.files import undo
from kohakuterrarium.studio.node.sessions import (
    deleting,
    facts,
    handles,
    letting_go,
    names,
    parting,
    pearls,
    questions,
    reading,
    said,
    start,
    stopping,
)
from kohakuterrarium.studio.node.sessions.changing import editing
from kohakuterrarium.studio.node.sessions.changing import folder
from kohakuterrarium.studio.node.sessions.changing import members
from kohakuterrarium.studio.node.sessions.changing import moving
from kohakuterrarium.studio.node.sessions.changing import recipe
from kohakuterrarium.studio.persistence.resume import resume
from kohakuterrarium.studio.sessions.live import after_start
from kohakuterrarium.terrarium.multi_node.group import node as group_parts
from kohakuterrarium.terrarium.service.node.registry import let_last, offer_later

_MODULES: tuple[ModuleType, ...] = (
    chat,
    events,
    file_watch,
    file_actions,
    place_files,
    undo,
    memory,
    owners,
    process,
    rights,
    deleting,
    editing,
    facts,
    folder,
    handles,
    letting_go,
    members,
    moving,
    names,
    parting,
    pearls,
    questions,
    reading,
    start,
    recipe,
    said,
    stopping,
    left_running,
    runtime,
    times,
    group_parts,
    after_start,
    resume,
)

# By the module that defines them, its operations and its streams. A module that
# another one imports stands before it.
LATER: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "kohakuterrarium.studio.node.sessions.changing.budding": (
        (
            "sessions.bud",
            "sessions.bud_before",
            "sessions.copies_left",
            "sessions.give_back",
        ),
        (),
    ),
    "kohakuterrarium.studio.manage.point.pages": ((), ("manage.page",)),
    "kohakuterrarium.studio.manage.afar.there": (
        (
            "manage.answer",
            "manage.changed",
            "manage.graphs",
            "manage.heard",
            "manage.letter",
            "manage.ungate",
            "manage.write",
        ),
        (),
    ),
    "kohakuterrarium.studio.gems.ops": (
        (
            "gems.add_line",
            "gems.add_link",
            "gems.book",
            "gems.call",
            "gems.callable",
            "gems.calls",
            "gems.change",
            "gems.change_line",
            "gems.change_place",
            "gems.chat",
            "gems.chat_symbol_picture",
            "gems.chat_symbols",
            "gems.check_link",
            "gems.create",
            "gems.diary",
            "gems.happened",
            "gems.list",
            "gems.memory_model",
            "gems.month",
            "gems.named",
            "gems.open",
            "gems.options",
            "gems.remove",
            "gems.remove_line",
            "gems.remove_link",
            "gems.remove_look",
            "gems.remove_place",
            "gems.remove_work",
            "gems.rename_page",
            "gems.rest",
            "gems.restore_line",
            "gems.result_opened",
            "gems.results",
            "gems.set_work",
            "gems.show",
            "gems.stop",
            "gems.tend",
            "gems.used",
            "gems.user_answers",
            "gems.wake",
            "gems.work",
        ),
        (),
    ),
    "kohakuterrarium.studio.node.sessions.changing.rereading": (
        ("sessions.reread",),
        (),
    ),
    "kohakuterrarium.studio.node.sessions.changing.using_all": (
        ("sessions.allow_parts", "sessions.sealed_parts", "sessions.use_all_parts"),
        (),
    ),
    "kohakuterrarium.studio.raising.ops": (
        (
            "raising.add_creature",
            "raising.back_to_one",
            "raising.before",
            "raising.begun",
            "raising.compare",
            "raising.copied",
            "raising.end_comparison",
            "raising.faces",
            "raising.forget",
            "raising.given",
            "raising.generations",
            "raising.give",
            "raising.go_back",
            "raising.load_saved",
            "raising.look",
            "raising.looks",
            "raising.marks",
            "raising.open",
            "raising.picked_there",
            "raising.remember",
            "raising.remove_creature",
            "raising.rename",
            "raising.restore",
            "raising.say_to_both",
            "raising.show",
            "raising.start_over",
            "raising.wake",
            "raising.went_out",
            "raising.work_in",
        ),
        (),
    ),
    "kohakuterrarium.studio.raising.facts.ops": (
        (
            "raising.changed",
            "raising.sizes",
            "raising.skills",
            "raising.team",
            "raising.tool",
            "raising.use_tool",
        ),
        (),
    ),
    "kohakuterrarium.studio.raising.part.ops": (
        ("raising.part", "raising.write_part"),
        (),
    ),
    "kohakuterrarium.studio.raising.from_session": (
        ("raising.creature_from", "raising.save_team", "raising.team_of"),
        (),
    ),
    "kohakuterrarium.studio.symbionts.ops": (
        (
            "symbionts.call",
            "symbionts.callable",
            "symbionts.calls",
            "symbionts.dismiss",
            "symbionts.forget",
            "symbionts.list",
            "symbionts.named",
            "symbionts.request",
            "symbionts.seat",
            "symbionts.shown_file",
            "symbionts.stop",
            "symbionts.tend",
            "symbionts.timeline",
            "symbionts.user_answers",
            "symbionts.user_read",
            "symbionts.room_for",
            "symbionts.user_says",
            "symbionts.work",
        ),
        (),
    ),
    "kohakuterrarium.studio.setup.tutorial.ops": (
        (
            "tutorial.act",
            "tutorial.put_away",
            "tutorial.remove",
            "tutorial.start",
            "tutorial.view",
        ),
        (),
    ),
    "kohakuterrarium.studio.node.approvals": (
        ("approvals.team_join", "approvals.team_read"),
        (),
    ),
    "kohakuterrarium.studio.node.audit": (
        ("audit.ask", "audit.forget", "audit.look"),
        (),
    ),
    "kohakuterrarium.studio.node.browser": (
        (
            "browser.empty",
            "browser.remove",
            "browser.save",
            "browser.set_up",
            "browser.settings",
            "browser.sign_in",
            "browser.signed_in",
            "browser.use",
        ),
        (),
    ),
    "kohakuterrarium.studio.node.computer": (
        (
            "computer.clear",
            "computer.control",
            "computer.delete_desk",
            "computer.desks",
            "computer.licences",
            "computer.save",
            "computer.set_up",
            "computer.settings",
        ),
        (),
    ),
    "kohakuterrarium.studio.node.media": (
        ("media.remove", "media.set_up", "media.settings"),
        (),
    ),
    "kohakuterrarium.studio.node.plans": (
        ("plans.usage", "plans.use_reset_card"),
        (),
    ),
    "kohakuterrarium.studio.node.programs": (
        ("programs.look", "programs.prepare"),
        (),
    ),
    "kohakuterrarium.studio.node.creature.asking": (
        (
            "approvals.choose_for_one",
            "approvals.ended",
            "approvals.go_back",
            "approvals.of_one",
        ),
        (),
    ),
    "kohakuterrarium.studio.node.creature.keys": (
        ("keys.choose_for_one", "keys.of_one"),
        (),
    ),
    "kohakuterrarium.studio.node.creature.pictures": (
        ("pictures.choose_for_one", "pictures.of_one"),
        (),
    ),
    "kohakuterrarium.studio.node.creature.servers": (
        (
            "creatures.look_for_mcp",
            "creatures.mcp_entry",
            "creatures.mcp_place",
            "creatures.put_mcp_servers",
            "creatures.take_mcp_server",
            "team.mcp_join",
            "team.mcp_read",
        ),
        (),
    ),
    "kohakuterrarium.studio.node.creature.task": (("creatures.task",), ()),
    "kohakuterrarium.studio.node.project_servers": (
        (
            "projects.list_mcp",
            "projects.put_mcp",
            "projects.switch_mcp",
            "projects.take_mcp",
        ),
        (),
    ),
    "kohakuterrarium.studio.node.package_code": (("package.call",), ()),
    "kohakuterrarium.studio.node.losses": (("node.losses", "node.old_code"), ()),
    "kohakuterrarium.studio.node.staying": (("node.stays_for",), ()),
    "kohakuterrarium.studio.node.at_login": (
        ("login.renew_token", "login.state", "login.switch"),
        (),
    ),
    "kohakuterrarium.studio.node.at_place.places": (
        (
            "places.again",
            "places.account",
            "places.callers",
            "places.check",
            "places.clean",
            "places.containers",
            "places.know_host",
            "places.let_go",
            "places.let_package_tools",
            "places.new_container",
            "places.package_tools",
            "places.work_at",
        ),
        ("places.lend",),
    ),
    "kohakuterrarium.studio.node.attach.screen": (
        (),
        ("attach.screen", "attach.sign_in"),
    ),
    "kohakuterrarium.studio.node.attach.terminal": ((), ("attach.terminal",)),
    "kohakuterrarium.studio.node.attach.user_lines": (
        ("attach.read_line", "attach.run_line", "attach.stop_line"),
        (),
    ),
    "kohakuterrarium.studio.node.sessions.rooms": (
        (
            "rooms.attention_join",
            "rooms.attention_read",
            "rooms.decide",
            "rooms.decisions",
            "rooms.find",
            "rooms.read",
            "rooms.read_now",
            "rooms.states",
            "rooms.stop",
            "rooms.team_join",
            "rooms.team_read",
        ),
        (),
    ),
    "kohakuterrarium.studio.node.sessions.searching": (
        (
            "sessions.build_search_index",
            "sessions.prepare_search",
            "sessions.search_history",
            "sessions.search_status",
        ),
        (),
    ),
}

for _module, (_names, _streams) in LATER.items():
    offer_later(_module, operations=_names, streams=_streams)

# The lists a page begins with, and what only the process knows of an open session.
let_last(
    "approvals.ended",
    "approvals.of_one",
    "audit.look",
    "gems.list",
    "pictures.of_one",
    "rooms.states",
    "symbionts.list",
)


def load() -> tuple[str, ...]:
    """The modules whose operations and streams this process offers."""
    return (*(module.__name__ for module in _MODULES), *LATER)


__all__ = ["LATER", "load"]
