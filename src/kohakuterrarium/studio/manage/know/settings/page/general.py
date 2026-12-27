"""Settings of the page itself, and of using KT from other devices."""

from typing import Any

from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.studio.identity.llm.voice import words_of
from kohakuterrarium.studio.manage.know.settings.entry import (
    ACCESS,
    NOT_KNOWN,
    Here,
    counted,
    on_off,
    setting,
)
from kohakuterrarium.studio.manage.know.settings.write import page, system, voice

WAYS = {
    "home": "home network",
    "cloudflare_quick": "Cloudflare, temporary address",
    "cloudflare_fixed": "Cloudflare, fixed address",
    "ngrok": "ngrok",
}


def _look(here: Here) -> str:
    language = here.prefs.get("kt-locale") or "not chosen (English)"
    return f"theme {here.prefs.get('theme')}, language {language}"


def _display(here: Here) -> str:
    prefs = here.prefs
    size = prefs.get("kt-reading-size")
    zoom = f"zoom {float(prefs.get('kt-desktop-zoom') or 1):.0%} on a computer"
    zoom += f", {float(prefs.get('kt-mobile-zoom') or 1):.0%} on a phone"
    return zoom + (f", text size {size}" if size else "")


def _voice(here: Here) -> str:
    read = here.prefs.get(voice.READ_KEY) or "spoken"
    words = len(words_of(here.reach.user_id))
    return f"words of the user: {words}; answers read aloud: {read}"


def _text_size(here: Here) -> str:
    return "each device keeps its own sizes"


def _open_file(here: Here) -> str:
    return on_off(here.prefs.get(page.OPEN_FILE_KEY, "1") != "0")


def _pictures(here: Here) -> str:
    if here.prefs.get(page.PICTURES_KEY, "1") == "0":
        return "off"
    size = here.prefs.get(page.PICTURES_SIZE_KEY) or "small"
    chat = "no figure" if size == "none" else size
    faces = "" if here.prefs.get(page.PICTURES_FACES_KEY, "1") != "0" else "no "
    still = (
        "" if here.prefs.get(page.PICTURES_MOVES_KEY, "1") != "0" else ", not moving"
    )
    return f"on, {chat} in the chat, {faces}faces in lists{still}"


def _attention(here: Here) -> str:
    def chosen(name: str) -> bool:
        return bool(here.prefs.get(f"kt.attention.{name}"))

    def when(name: str, waiting: str, done: str) -> str:
        cases = {"when a creature waits": waiting, "when a turn is done": done}
        on = [case for case, key in cases.items() if chosen(key)]
        return " and ".join(on) if chosen(name) and on else "off"

    badges = ("dynamicTitle", "completionBadge", "inputRequiredBadge", "faviconBadge")
    shown = sum(chosen(name) for name in badges)
    system = when("systemNotifications", "notifyWaiting", "notifyCompletion")
    sound = when("attentionSound", "soundWaiting", "soundCompletion")
    return (
        f"notifications {system}; sound {sound}; {shown} of {len(badges)} badges on, "
        f"window asks for attention {on_off(chosen('desktopAttention'))}"
    )


def _desktop(here: Here) -> str:
    place = "system keychain" if secret_store.active() else "key file"
    if variable := secret_store.locked_by():
        place += f" (set by {variable} in the environment of KT, so not on the page)"
    told = any(key.startswith(page.DESKTOP_KEY) for key in here.prefs)
    rest = "the app has told its values" if told else "the app has not told its values"
    return f"API keys are in the {place}; {rest}"


def _desktop_values(here: Here) -> list[str]:
    return [
        "Where API keys are kept is set by the user on the page. For `kt` in a terminal: "
        "`kt shims install`, `kt shims uninstall`. Updates of the window, a restart of "
        "the server and the diagnostics are buttons there."
    ]


def _start(here: Here) -> dict[str, Any]:
    """The state of the start at login; empty for a KT that no such server runs."""
    server = here.reach.own_server()
    now = server.state() if server is not None else {}
    return now if now.get("supported") else {}


def _at_login(here: Here) -> str:
    if not (now := _start(here)):
        return "not possible in this KT"
    return on_off(now["on"]) + (", but it points to nothing" if now["gone"] else "")


def _about_the_start(here: Here) -> list[str]:
    now = _start(here)
    lines = []
    if now.get("gone"):
        lines.append(
            f"{now['gone']} is gone; switched off and on again it is repaired."
        )
    if command := now.get("to_outlive_logout"):
        lines.append(
            "KT ends when its user logs out of the computer. To keep it running, they "
            f"type once in a terminal there: {command}"
        )
    return lines


def _outside(here: Here) -> str:
    remote = here.server.get("remote")
    if remote is None:
        return NOT_KNOWN
    if remote["state"] != "open":
        return f"{remote['state']}: only this computer reaches KT this way"
    way = WAYS.get(remote["way"], remote["way"])
    return f"open over {way}, address {remote['address']}"


def _on_the_phone(here: Here) -> str:
    return "each phone keeps its own"


def _devices(here: Here) -> str:
    remote = here.server.get("remote")
    if remote is None:
        return NOT_KNOWN
    return counted(remote["devices"]) or "none paired"


def _agents(here: Here) -> str:
    remote = here.server.get("remote")
    if remote is None:
        return NOT_KNOWN
    agents = remote["agents"]
    known = counted(agents["names"]) or "no agent allowed yet"
    if agents["state"] != "open":
        return f"{agents['state']}; {known}"
    way = WAYS.get(agents["way"], agents["way"])
    return f"open over {way}, address {agents['address']}; {known}"


def _agent_folders(here: Here) -> list[str]:
    folders = here.server.get("remote", {}).get("agents", {}).get("folders", [])
    return [f"folder: {path}" for path in folders]


def _public(here: Here) -> str:
    remote = here.server.get("remote")
    if remote is None:
        return NOT_KNOWN
    return "let in" if remote["public"] else "refused without a login"


ENTRIES = (
    setting(
        "appearance",
        "look",
        "Light or dark theme, which each device has for itself, and the language of the "
        "page. The theme named here is that of the computer KT runs on.",
        _look,
        "settings",
        host=False,
        words=("dark", "light", "translation"),
        write=page.LOOK,
        own=True,
    ),
    setting(
        "appearance",
        "display",
        "How large the whole page and its text are, on each device its own; named here are "
        "those of the computer KT runs on. The layout for a "
        "computer, a tablet (the list on the left, what is open beside it) or a phone is there "
        "too, and whether Enter sends a message: by itself it does from a real keyboard and begins "
        "a line on the one on the screen, Ctrl+Enter always sends. On a phone or tablet "
        "the messages of a channel have the face beside the name or in a column of its own. The "
        "user chooses these on each device.",
        _display,
        "settings",
        host=False,
        words=("font", "bigger", "smaller", "compact", "tablet", "enter", "channel"),
        write=page.DISPLAY,
        own=True,
    ),
    setting(
        "appearance",
        "text-size",
        "How large the text of single places is: the chat, the chat and the details in "
        "the graph, the file tree, the content of files, documents on the canvas.",
        _text_size,
        "settings",
        host=False,
        words=("font", "bigger", "smaller", "code"),
        own=True,
        by_user="Each device keeps these sizes itself, so the user sets them there: in "
        "this list, with the button at the top of the pane, or with Ctrl and the mouse "
        "wheel over it.",
    ),
    setting(
        "appearance",
        "pictures",
        "The small dragon girls that show in the chat and in the graph what a creature "
        "is doing, whether the one in the chat (the desk pet) is there and how large, and "
        "whether lists show their faces. A creature gets one at random; "
        "for a Gems the user chooses one, or gives files they drew. Windows of packages that "
        "float over KT are beside them.",
        _pictures,
        "settings",
        host=False,
        words=("figure", "character", "avatar", "look", "desk pet", "face"),
        cards=("overlays",),
        write=page.PICTURES,
        own=True,
    ),
    setting(
        "runtime",
        "open-file",
        "Whether a message tells the creature which file and marked lines are open "
        "beside the chat.",
        _open_file,
        "settings",
        host=False,
        words=("workspace", "editor", "selection", "lines"),
        write=page.OPEN_FILE,
        own=True,
    ),
    setting(
        "notifications",
        "notifications",
        "What tells you that a creature is done or needs you: badges, notifications of "
        "the system, also on a phone while KT is closed, sounds.",
        _attention,
        "settings",
        host=False,
        words=("sound", "alert", "badge", "ring", "push", "phone"),
        cards=("badges", "badge-kinds", "sound", "window-attention"),
        write=page.NOTIFICATIONS,
        own=True,
    ),
    setting(
        "voice",
        "voice",
        "Names the user says often, for the microphone of a message box, which answers "
        "are read aloud, and talking by voice in both directions, which is "
        "experimental. The model is voice-model.",
        _voice,
        "voice",
        host=False,
        words=(
            *("speech", "microphone", "dictate", "speak", "names", "read aloud"),
            *("listen", "spoken"),
        ),
        cards=("voice-reading", "voice-talk"),
        write=voice.VOICE,
        own=True,
    ),
    setting(
        "desktop",
        "tray",
        "The desktop app: tray, start at login, a key that brings it to the front, "
        "updates of its window, `kt` in the terminal, where API keys are kept.",
        _desktop,
        "desktop-app",
        host=False,
        words=("autostart", "hotkey", "shortcut", "keychain", "awake"),
        more=_desktop_values,
        cards=("startup", "shortcuts", "app-updates", "backend", "integration"),
        write=page.DESKTOP,
        own=True,
    ),
    setting(
        "startup",
        "at-login",
        "Whether the KT server starts by itself when its user logs in to the computer "
        "it runs on, so that Gems and Drives go on after a restart. Off at first; the "
        "desktop app has its own in tray.",
        _at_login,
        "serving",
        more=_about_the_start,
        words=("autostart", "boot", "restart"),
        there=lambda here: bool(_start(here)),
        write=system.AT_LOGIN,
    ),
    setting(
        "remote",
        "ways",
        "Use this KT in the browser or the KT app of a phone, or on another computer; the "
        "creatures stay here. Opens an address, a QR code pairs. In the app of a phone it "
        "also says whether KT runs there or on a computer, and changes that.",
        _outside,
        "use-from-outside",
        matters_in=("laboratory", "concepts/laboratory"),
        words=(
            "second computer",
            "phone",
            "mobile",
            "tablet",
            "remote",
            "tunnel",
            "cloudflare",
            "ngrok",
        ),
        cards=("app-place", "pairing", "own-phone", "own-phones"),
        by_user=ACCESS,
    ),
    setting(
        "remote",
        "at-hand",
        "Only in the KT app of an Android phone: creatures, a widget and a tile outside "
        "the app, places and NFC tags with names that wake who waits for them, whether the "
        "phone works for this computer as one of its machines, and what Android lets KT use.",
        _on_the_phone,
        "use-from-outside",
        words=("android", "widget", "nfc", "tag", "place", "permission", "machine"),
        cards=("phone-member", "phone-permits"),
        by_user="It is set in the app on the phone itself.",
    ),
    setting(
        "remote",
        "devices",
        "The phones and computers that were paired; each can be removed.",
        _devices,
        "use-from-outside",
        words=("phone", "paired"),
        cards=("this-device",),
        by_user=ACCESS,
    ),
    setting(
        "remote",
        "agents",
        "Lets an agent elsewhere, such as ChatGPT or Claude, use files and commands of "
        "this computer: folders, an address, the agents that were allowed.",
        _agents,
        "use-from-outside",
        more=_agent_folders,
        matters_in=("mcp-server",),
        words=("chatgpt", "claude", "connector", "mcp server"),
        cards=(
            "agents-requests",
            "agents-address",
            "agents-folders",
            "agents-ways",
            "agents-add",
            "agents-list",
        ),
        by_user=ACCESS,
    ),
    setting(
        "remote",
        "public-requests",
        "Whether requests from the internet, or a KT page of another address, get in.",
        _public,
        "use-from-outside",
        words=("security",),
        cards=("other-pages",),
        by_user=ACCESS,
    ),
)

__all__ = ["ENTRIES"]
