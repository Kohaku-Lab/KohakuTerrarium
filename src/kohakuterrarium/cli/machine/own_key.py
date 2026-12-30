"""Putting a key at a server that wants a password, in the terminal of the user."""

import sys
from typing import Any

from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import wrapped
from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.place import parse_place
from kohakuterrarium.machines.by_ssh.own_key import (
    NOT_WRITTEN,
    OwnKey,
    give,
    key_for,
    make,
)
from kohakuterrarium.utils.wording.signs import signs_shown

_LINE = 78


def puts_key(server: dict[str, Any]) -> bool:
    """Say what is done, then have ``ssh`` ask for the password and add a key there;
    whether it lies there now."""
    place, why = parse_place(server["text"]).at(""), server["reason"]
    host = signs_shown(why.get("host") or server["text"])
    try:
        key = key_for(place)
        if key is None:
            taken = "Every key that ssh looks for here has a passphrase, and KT cannot type it. Give the key to your SSH agent (ssh-add), or name another file for {host} in your SSH settings (IdentityFile)."
            return _fails(say(taken, host=host))
        _print(_what_follows(key, host))
        if not key.public:
            key = make(key)
        only_password = not why.get("wants")
        done = give(place, key, only_password=only_password)
    except (LineError, OSError) as error:
        return _fails(say("No key could be made: {error}", error=error))
    if done == 0:
        print(say("The key is there. KT goes on."), flush=True)
        return True
    if done == NOT_WRITTEN:
        return _fails(say("{host} did not let the key be written there.", host=host))
    asks = "The login at {host} did not work, so no key is there. Whoever runs it can add this line to ~/.ssh/authorized_keys:"
    _fails(say(asks, host=host))
    print(f"\n    {key.public}\n", file=sys.stderr)
    return False


def _what_follows(key: OwnKey, host: str) -> str:
    if key.public:
        says = "{host} wants a password. KT logs in with a key, so this adds the public half of your key {file} to ~/.ssh/authorized_keys there."
    else:
        says = "{host} wants a password. KT logs in with a key, and there is none here that it can use. This makes one in {file}, without a passphrase, and adds its public half to ~/.ssh/authorized_keys there."
    asks = say("Now ssh asks for the password, once. KT does not see it.")
    return f"{say(says, host=host, file=key.file)} {asks}"


def _print(text: str) -> None:
    print("\n".join(wrapped(text, _LINE)), flush=True)


def _fails(text: str) -> bool:
    print("\n".join(wrapped(text, _LINE)), file=sys.stderr)
    return False


__all__ = ["puts_key"]
