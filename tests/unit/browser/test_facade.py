"""The public package ``kohakuterrarium.browser`` loads what is used, when it is used."""

import json
import subprocess
import sys

PROBE = """
import json, sys
import kohakuterrarium.browser as browser
loaded = sorted(m for m in sys.modules if m.startswith(("playwright", "kohakuterrarium.browser.")))
for name in browser.__all__:
    getattr(browser, name)
after = sorted(m for m in sys.modules if m.startswith("playwright"))
print(json.dumps({"loaded": loaded, "after": after}))
"""


def test_importing_the_package_loads_nothing_and_its_names_never_load_playwright():
    done = subprocess.run(
        [sys.executable, "-c", PROBE],
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    report = json.loads(done.stdout.strip().splitlines()[-1])
    assert report == {"loaded": [], "after": []}
