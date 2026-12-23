"""``studio/node/operations.py``: the names offered for later are the ones defined."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
EACH = """
import importlib, json, sys
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.service.node import registry
before = {name for name in operations.LATER if name in sys.modules}
found = {}
for module in operations.LATER:
    old = [set(registry._operations), set(registry._streams)]
    importlib.import_module(module)
    new = [set(registry._operations) - old[0], set(registry._streams) - old[1]]
    found[module] = [sorted(names) for names in new]
offered = {k: [sorted(names) for names in v] for k, v in operations.LATER.items()}
print(json.dumps({"before": sorted(before), "found": found, "offered": offered}))
"""


def test_every_module_offered_later_defines_exactly_its_names():
    said = subprocess.run(
        [sys.executable, "-c", EACH],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=True,
    )
    told = json.loads(said.stdout)
    assert told["before"] == []
    assert told["found"] == told["offered"]
