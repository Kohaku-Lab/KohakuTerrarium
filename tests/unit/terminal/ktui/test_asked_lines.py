"""The files of a patch, of which a person may leave some out."""

import pytest

from kohakuterrarium.terminal.ktui.asked.lines import files_of

_GONE = """\
diff --git a/old.py b/old.py
deleted file mode 100644
--- a/old.py
+++ /dev/null
@@ -1 +0,0 @@
-x = 1
"""
_BY_DIFF = """\
--- src/a.py\t2026-12-01 10:00:00.000 +0100
+++ src/a.py\t2026-12-02 10:00:00.000 +0100
@@ -1 +1,2 @@
 x = 1
+++ no file
--- src/b.py\t2026-12-01 10:00:00.000 +0100
+++ /dev/null\t1970-01-01 01:00:00.000 +0100
@@ -1 +0,0 @@
-y = 1
"""
_WITHOUT_LINES = """\
diff --git a/was.png b/now.png
similarity index 100%
rename from was.png
rename to now.png
"""


@pytest.mark.parametrize(
    ("patch", "files"),
    [
        (_GONE, ["old.py"]),
        (_BY_DIFF, ["src/a.py", "src/b.py"]),
        (_WITHOUT_LINES + _GONE, ["now.png", "old.py"]),
    ],
    ids=["deleted", "of_diff_u", "renamed"],
)
def test_each_file_of_a_patch_is_named_once(patch, files):
    assert files_of(patch) == files
