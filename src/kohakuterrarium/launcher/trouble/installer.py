"""What the one-line installers say once their Python is there, in the language of the system:
``python -m kohakuterrarium.launcher.trouble.installer start kt=kt "serve=kt serve start"``.
"""

import sys

import kohakuterrarium.launcher.trouble.words as words

SENTENCES = {
    "setup": words.FIRST_START,
    "start": words.START_WITH,
    "not-found": words.OPEN_ANOTHER,
    "path-added": words.PATH_ADDED,
    "path-here": words.THIS_TERMINAL,
    "path-line": words.PATH_LINE,
    "path-folder": words.PATH_FOLDER,
    "settings": words.KEEP_SETTINGS,
    "settings-file": words.KEEP_LINES,
}


def main(argv: list[str]) -> int:
    """Write the sentence ``argv[0]`` to stderr, filled in with the ``name=value`` after it."""
    name, *given = argv
    values = dict(one.split("=", 1) for one in given)
    print(words.say(SENTENCES[name], **values), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
