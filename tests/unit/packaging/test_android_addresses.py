"""The addresses of one computer in the Android app: which are kept, and in which order
they are tried. ``Addresses.java`` runs here as it does there.
"""

import os
import subprocess
import sys

import pytest

from tests.helpers.jdk import has_jdk
from tests.helpers.scripts import ROOT

JAVA = ROOT / "packaging/android/template/app/src/main/java/org/kohaku/terrarium"
# One change in a line, its words apart by spaces; the answer in a line. It is kept and
# read again after each, as the app does.
ASKED = """package org.kohaku.terrarium;

import java.util.*;

public class Asked {
    public static void main(String[] all) {
        String kept = "";
        for (String line : all) {
            List<String> one = new ArrayList<>(Arrays.asList(line.split(" ")));
            Addresses known = new Addresses("http://home", kept);
            String what = one.remove(0), said = "";
            switch (what) {
                case "in": known.letsIn(one.get(0), one.size() == 1); break;
                case "use": known.use(one.get(0)); break;
                case "met": said = "" + known.trusts(
                    one.get(0), Proof.Result.valueOf(one.get(1))); break;
                case "out": known.refuses(one.get(0)); break;
                case "open": said = String.join(" ", known.missing(one)); break;
                default: said = String.join(" ", known.inOrder());
            }
            kept = known.kept();
            System.out.println(said);
        }
    }
}
"""
# The same for two computers, the second of which the app was paired at last.
BOTH = """package org.kohaku.terrarium;

import java.util.*;

public class Both {
    public static void main(String[] all) {
        Map<String, String> kept = new LinkedHashMap<>();
        kept.put("https://tunnel", "https://tunnel\\nstays https://tunnel\\nstays http://home");
        kept.put("http://home", "");
        for (String line : all) {
            String[] one = line.split(" ");
            Computers known = new Computers(kept);
            String said = "";
            switch (one[0]) {
                case "whose": said = known.ownerOf(one[1]); break;
                case "shows": said = "" + known.mayShow(one[1]); break;
                case "left": said = "" + known.isLeft(one[1], one[2]); break;
                case "code": known.pairsAnew(one[1]); break;
                default: said = "" + known.trusts(
                    one[0], one[1], Proof.Result.valueOf(one[2]));
            }
            kept = known.kept();
            System.out.println(said);
        }
    }
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not has_jdk():
        if os.environ.get("GITHUB_ACTIONS") and sys.platform == "linux":
            pytest.fail("the runners of GitHub have a JDK; without it nothing is tried")
        pytest.skip("needs a JDK")
    folder = tmp_path_factory.mktemp("java")
    (folder / "Asked.java").write_text(ASKED, encoding="utf-8")
    command = ["javac", "-encoding", "UTF-8", "-d", folder]
    command += [JAVA / f"{name}.java" for name in ("Addresses", "Computers", "Proof")]
    (folder / "Both.java").write_text(BOTH, encoding="utf-8")
    command += [folder / "Asked.java", folder / "Both.java"]
    subprocess.run(command, check=True, timeout=120)
    return folder


def test_the_addresses_of_a_computer_from_one_day_to_the_next(built):
    """Paired at home; outside it learns two more. A temporary one that is gone is dropped,
    a closed fixed one stays; one that forgot the app is asked for anew; an unknown
    address is never used. Home has to prove itself once it did, and gets a new login when
    it does not."""
    steps = [
        ("order", "http://home"),
        ("open http://home https://own https://words", "https://own https://words"),
        ("in https://own", ""),
        ("in https://words changes", ""),
        ("use https://words", ""),
        ("use https://unknown", ""),
        ("order", "http://home https://words https://own"),
        ("use http://home", ""),
        ("open", ""),
        ("order", "http://home https://own"),
        ("met http://home WRONG", "true"),
        ("met http://home PROVEN", "true"),
        ("met http://home SILENT", "false"),
        ("open http://home", ""),
        ("met http://home WRONG", "false"),
        ("open http://home", "http://home"),
        ("in http://home", ""),
        ("open http://home", ""),
        ("out http://home", ""),
        ("order", "https://own"),
        ("open http://home", "http://home"),
        ("out https://own", ""),
        ("order", "http://home"),
    ]
    assert _said(built, "Asked", steps) == steps


def test_a_code_the_user_reads_begins_anew_for_every_computer(built):
    """The app learned the home address from the page of a tunnel, and home proves itself →
    the phone is removed at the computer → the user reads the code of the home address:
    its page may open → with the first proof it has to prove itself for both again."""
    steps = [
        ("whose http://home", "https://tunnel"),
        ("whose http://unknown", ""),
        ("https://tunnel http://home PROVEN", "true"),
        ("http://home http://home WRONG", "false"),
        ("shows http://home", "false"),
        ("code http://home", ""),
        ("shows http://home", "true"),
        ("http://home http://home WRONG", "true"),
        ("http://home http://home PROVEN", "true"),
        ("https://tunnel http://home WRONG", "false"),
        ("shows http://home", "false"),
    ]
    assert _said(built, "Both", steps) == steps


def test_the_page_a_server_sends_to_with_https_is_not_one_that_was_left(built):
    """A page that comes late from another known computer is not what the user waits for;
    the one a typed http address leads to is, also where the app knows it already."""
    steps = [
        ("left http://home https://tunnel", "true"),
        ("left https://tunnel http://home", "true"),
        ("left http://tunnel https://tunnel", "false"),
        ("left http://tunnel:8001 https://tunnel", "false"),
        ("left http://home:8001 http://home", "true"),
        ("left http://home http://home", "false"),
        ("left http://home https://unknown", "false"),
    ]
    assert _said(built, "Both", steps) == steps


def _said(built, program: str, steps: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The steps with what the program answered to each."""
    asked = subprocess.run(
        [
            "java",
            "-cp",
            built,
            f"org.kohaku.terrarium.{program}",
            *(s for s, _ in steps),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    said = asked.stdout.split("\n")[:-1]
    return list(zip([step for step, _ in steps], said, strict=True))
