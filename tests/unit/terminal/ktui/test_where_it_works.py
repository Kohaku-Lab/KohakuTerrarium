"""The list of ``/at`` and the question about a server that is new."""

from types import SimpleNamespace

from kohakuterrarium.terminal.ktui.around.at.choosing import choose_place

NAME, KEY = "shed\u202egpj", "SHA256:ab\u202ecd"
BASE = "ssh://dev@sh\u202eed"


class _Server:
    """A KT with one place, whose server nobody has met yet."""

    session_id = "s"

    def __init__(self):
        self.asked = []

    async def get(self, path):
        place = {"name": NAME, "text": f"{BASE}:/w", "base": BASE, "kind": "ssh"}
        more = {"folder": "/w\u202e", "for_accounts": False}
        return {"places": [place | more], "callers": []}

    async def post(self, path, body, timeout=None):
        self.asked.append(body)
        if "key" in body:
            return {"ok": True, "about": {}}
        reason = {"code": "host_unknown", "message": "", "host": "sh\u202eed"}
        return {"ok": False, "reason": reason | {"key": KEY}}

    async def request(self, method, path, body, timeout):
        self.asked.append(body)
        now = {"label": NAME, "folder": "/w\u202e", "state": "connected"}
        return SimpleNamespace(json=lambda: {"works_at": now})

    async def refresh_creatures(self):
        pass


async def test_a_place_is_shown_with_its_hidden_signs_and_asked_for_as_it_is():
    server, seen = _Server(), []
    server.session = server

    async def panel(picker):
        seen.append(str((picker.title, picker.items)))
        return next(
            one["value"]
            for one in picker.items
            if one["value"] == KEY or one["value"].startswith("at:shed")
        )

    entry = SimpleNamespace(
        agent=SimpleNamespace(works_at=None),
        creature=SimpleNamespace(creature_id="c"),
        view=SimpleNamespace(name="ada"),
    )
    shell = SimpleNamespace(
        kt=server,
        focused=entry,
        is_busy=lambda _entry: False,
        panel=panel,
        refresh=lambda: None,
        app=SimpleNamespace(notify=lambda text, *_, **__: seen.append(text)),
    )
    await choose_place(shell)

    listed, _, question, *_, done = seen
    assert "'label': 'shed[U+202E]gpj'" in listed
    assert "dev@sh[U+202E]ed · /w[U+202E]" in listed
    assert "sh[U+202E]ed" in question and "SHA256:ab[U+202E]cd" in question
    assert "shed[U+202E]gpj:/w[U+202E]" in done and "\u202e" not in done
    text = {"text": NAME, "node": "_host"}
    assert server.asked == [text, text | {"key": KEY}, {"works_at": NAME}]
