"""A path that a document names is there, so that files that move take their documents along."""

import pytest

from tests.unit.docs.paths import reading

DOCUMENTS = [name for name in reading.documents() if reading.named_paths(name)]


@pytest.mark.parametrize("document", DOCUMENTS)
def test_the_paths_of_a_document_are_there(document):
    assert reading.wrong_paths(document) == []


# What stands in a document, where, and whether it is told as wrong.
CASES = {
    "from the root": ("docs/en/dev/x.md", "src/kohakuterrarium/core/", False),
    "from the package": ("docs/en/dev/x.md", "core/loader.py", False),
    "from the page": ("docs/en/dev/x.md", "features/session/", False),
    "from the tests": ("docs/en/dev/x.md", "unit/docs/paths/reading.py", False),
    "beside the document": ("src/kohakuterrarium/core/README.md", "../llm/", False),
    "a module without its ending": ("docs/en/dev/x.md", "core/loader", False),
    "a name in a module": ("docs/en/dev/x.md", "core/loader.Part", False),
    "below a README": (
        "src/kohakuterrarium/README.md",
        "drive/service/calls.py",
        False,
    ),
    "elsewhere": ("docs/en/dev/x.md", "drive/service/calls.py", True),
    "moved": ("docs/en/dev/x.md", "core/nowhere/loader.py", True),
    "moved, beside": ("src/kohakuterrarium/core/README.md", "../nowhere/", True),
    "moved, in a guide": ("docs/en/guides/x.md", "src/kohakuterrarium/no.py", True),
    "of the reader": ("docs/en/guides/x.md", "plugins/no.py", False),
    "of a build": ("docs/en/dev/x.md", "web_dist/assets/x.js", False),
    "no path": ("docs/en/dev/x.md", "try/except", False),
}


@pytest.mark.parametrize("case", CASES)
def test_which_paths_are_told(case):
    document, path, wrong = CASES[case]
    told = reading.wrong_in(f"Look at `{path}` first.", document)
    assert told == ([path] if wrong else [])
