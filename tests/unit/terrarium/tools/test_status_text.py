"""The text report ``group_status`` returns."""

from datetime import datetime

from kohakuterrarium.terrarium.spawn.budget import Room
from kohakuterrarium.terrarium.tools.status_text import render_group_status


def _member(cid, **over):
    base = {
        "creature_id": cid,
        "name": cid,
        "status": "idle",
        "paused": False,
        "killed": False,
        "is_privileged": False,
        "parent_id": None,
        "graph_id": "g1",
        "listen_channels": [],
        "send_channels": [],
    }
    return {**base, **over}


def _snapshot(**over):
    base = {
        "graph_id": "g1",
        "self": {"creature_id": "root", "name": "root", "is_privileged": True},
        "creatures": [_member("root", is_privileged=True)],
        "channels": [],
        "output_edges": [],
        "team": Room(0, None, None),
        "max_creatures": 0,
    }
    return {**base, **over}


def test_a_lone_member_reports_only_what_is_set():
    assert render_group_status(_snapshot()) == (
        "Group g1. You are root (privileged). Creatures below you: 0.\n\n"
        "## Members (1)\n"
        "- root (you): idle, privileged\n"
        "    listens: (none) | sends: (none)\n\n"
        "## Channels (0)\n"
        "(none)"
    )


def test_member_lines_carry_flags_parents_ids_and_machines():
    text = render_group_status(
        _snapshot(
            creatures=[
                _member("root", is_privileged=True, send_channels=["tasks"]),
                _member("lead", send_channels=["tasks"]),
                _member(
                    "c_1",
                    name="coder",
                    status="busy",
                    parent_id="root",
                    listen_channels=["tasks", "chat"],
                ),
                _member("rev", paused=True, killed=True, parent_id="c_1"),
                _member("far", machine="box2", graph_id="g2", parent_id="gone"),
            ],
            channels=[{"name": "tasks", "senders": ["root"], "listeners": ["c_1"]}],
        )
    )
    assert "## Members (5)" in text
    root = "- root (you): idle, privileged\n    listens: (none) | sends: every channel"
    assert root in text
    assert "- lead: idle\n    listens: (none) | sends: tasks" in text
    assert "- coder [c_1]: busy, child of you\n    listens: tasks, chat" in text
    assert "- rev: idle, paused, killed, child of coder [c_1]" in text
    assert "- far: idle, child of gone, on box2" in text


def test_an_unprivileged_caller_is_not_called_privileged():
    text = render_group_status(
        _snapshot(self={"creature_id": "root", "name": "root", "is_privileged": False})
    )
    assert text.startswith("Group g1. You are root. Creatures below you: 0.")


def test_channels_name_their_members_and_description():
    text = render_group_status(
        _snapshot(
            creatures=[_member("root"), _member("c_1", name="coder")],
            channels=[
                {
                    "name": "tasks",
                    "description": "Work items.",
                    "senders": ["root"],
                    "listeners": ["c_1", "left"],
                },
                {"name": "idle", "description": "", "senders": [], "listeners": []},
            ],
        )
    )
    assert (
        "## Channels (2)\n"
        "- tasks: root → coder [c_1], left\n"
        "    Work items.\n"
        "- idle: (none) → (none)"
    ) in text
    # No history was asked for, so the section is absent rather than empty.
    assert "## Recent messages" not in text


def test_output_wiring_lists_options_and_the_id_removal_needs():
    edges = [
        {"from": "root", "to": "bob", "with_content": True, "id": "wire_1"},
        {
            "from": "bob",
            "to": "root",
            "with_content": False,
            "allow_self_trigger": True,
            "prompt": "x",
        },
    ]
    text = render_group_status(_snapshot(output_edges=edges))
    assert (
        "## Output wiring (2)\n"
        "- root → bob (with content) [wire_1]\n"
        "- bob → root (ping only, self-trigger, custom prompt)"
    ) in text
    assert "## Output wiring" not in render_group_status(_snapshot())


def test_messages_keep_their_text_and_show_short_ids():
    channel = {
        "name": "chat",
        "description": "",
        "senders": [],
        "listeners": [],
        "history_total": 14,
        "history": [
            {
                "message_id": "msg_0a1b2c3d4e5f",
                "sender": "root",
                "content": "第一行\n第二行",
            },
            {
                "message_id": "m2",
                "sender": "bob",
                "content": "ok",
                "reply_to": "msg_0a1b2c3d4e5f",
            },
            {"message_id": "m3", "sender": "bob", "content": {"k": "值"}},
        ],
    }
    empty = {**channel, "name": "quiet", "history": [], "history_total": 0}
    text = render_group_status(_snapshot(channels=[channel, empty]))
    assert (
        "## Recent messages\n"
        "### chat (last 3 of 14)\n"
        "[root #0a1b2c] 第一行\n"
        "  第二行\n"
        "[bob #m2, reply to #0a1b2c] ok\n"
        '[bob #m3] {"k": "值"}\n'
        "### quiet (last 0 of 0)\n"
        "(none)"
    ) in text


def test_spawnable_is_listed_by_the_ref_a_spawn_takes():
    text = render_group_status(
        _snapshot(
            spawnable=[
                {"ref": "@pkg/creatures/swe", "name": "swe", "description": "Codes."},
                {"ref": "", "name": "bare", "description": ""},
            ]
        )
    )
    assert text.endswith("## Spawnable (2)\n- @pkg/creatures/swe: Codes.\n- bare")
    assert render_group_status(_snapshot(spawnable=[])).endswith(
        "## Spawnable (0)\n(none)"
    )
    assert "## Spawnable" not in render_group_status(_snapshot())


def test_room_limits_and_channel_owner_are_told():
    text = render_group_status(
        _snapshot(
            creatures=[
                _member("root", is_privileged=True),
                _member("a", spawn_limit=1),
                _member("b", spawn_limit=0),
                _member("far", machine="box2", graph_id="g2"),
            ],
            channels=[
                {
                    "name": "inbox",
                    "senders": [],
                    "listeners": ["a"],
                    "creator": "a",
                    "closed": True,
                }
            ],
            team=Room(3, 8, 2),
            max_creatures=3,
        )
    )
    assert (
        "below you: 3 of 8. Those above you leave room for 2 more. "
        "The recipe plans for 3 creatures; there are 4."
    ) in text
    assert Room(5, 3, 0).in_words == "5, with a limit of 3"
    assert "- a: idle, at most 1 below it\n" in text
    assert "- b: idle, cannot spawn\n" in text
    assert "- inbox (closed, made by a): (none) → a" in text


def test_names_outside_the_group_only_when_there_are_any():
    assert "Outside" not in render_group_status(_snapshot(outside=[]))
    text = render_group_status(_snapshot(outside=["Ruby", "Opal"]))
    assert text.endswith("## Outside the group, group_send reaches\n- Ruby\n- Opal")


def test_machines_that_gave_no_list_are_told_before_the_members():
    text = render_group_status(
        _snapshot(
            unseen={"_host": ["tasks"], "box2": ["review", "tasks"]},
            in_cluster=True,
            output_edges=[
                {"from": "root", "to": "bravo"},
                {"from": "root", "to": "root"},
            ],
        )
    )
    missing, members = text.index("INCOMPLETE"), text.index("## Members")
    assert missing < members
    assert "on the host (channels: tasks); machine box2 (channels: review, tasks)" in (
        text[missing:members]
    )
    assert "but not listed: bravo.\n" in text[missing:members]


def test_the_machines_of_a_group_come_with_the_time_they_left():
    now = datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    before = datetime(2020, 5, 4, 10, 32)
    text = render_group_status(
        _snapshot(
            machines=[
                {"machine": "box1"},
                {"machine": "box2", "away_since": today.timestamp()},
                {"machine": "box3", "away_since": before.timestamp()},
                {"machine": "box4", "away_since": 0.0},
                {"machine": "box5", "silent": True},
                {"machine": "box6"},
                {"machine": "box6"},
            ]
        )
    )
    assert (
        "several machines: box1 (yours), box2 (away since 00:00), box3 (away since "
        "2020-05-04 10:32), box4 (away), box5 (no answer), box6.\n"
    ) in text
    assert "INCOMPLETE" not in text


def test_a_group_on_one_machine_says_nothing_of_machines():
    edges = [{"from": "root", "to": "gone"}]
    alone = render_group_status(_snapshot(output_edges=edges, machines=[{}]))
    member = render_group_status(_snapshot(machines=[{}], in_cluster=True))
    for text in (alone, member):
        assert "INCOMPLETE" not in text and "machine" not in text
