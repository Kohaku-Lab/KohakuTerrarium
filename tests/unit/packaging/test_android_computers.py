"""The computers of the user in the Android app: none goes but by the user's hand.
``ComputerList.java`` runs here as it does there.
"""

import os
import subprocess
import sys

import pytest

from tests.helpers.jdk import has_jdk
from tests.helpers.scripts import ROOT

JAVA = ROOT / "packaging/android/template/app/src/main/java/org/kohaku/terrarium"
# One change in a line, its words apart by "|"; the names in their order in a line. The
# list is kept and read again after each, as the app does.
LIST = """package org.kohaku.terrarium;

public class Asked {
    public static void main(String[] all) {
        String kept = "";
        for (int at = 0; at < all.length; at++) {
            String[] one = all[at].split("[|]", -1);
            ComputerList list = new ComputerList(kept);
            switch (one[0]) {
                case "in": list.letsIn(one[1], at); break;
                case "tells": list.tells(one[1], one[2]); break;
                case "call": list.call(one[1], one[2]); break;
                case "adopt": list.adopt(one[1], one[2]); break;
                case "moves": list.moves(one[1], one[2]); break;
                default: list.remove(one[1]);
            }
            kept = list.kept();
            StringBuilder said = new StringBuilder();
            for (ComputerList.Computer computer : list.inOrder()) {
                said.append(said.length() == 0 ? "" : ", ").append(computer.name());
            }
            System.out.println(said);
        }
    }
}
"""
STEPS = [
    ("in|http://a:1", "a:1"),
    ("tells|http://a:1|Desk", "Desk"),
    # Each further one comes to the front, and none makes another go.
    ("in|http://b", "b, Desk"),
    ("in|https://c", "c, b, Desk"),
    ("in|http://a:1", "Desk, c, b"),
    ("tells|http://unknown|X", "Desk, c, b"),
    # What the user calls it stays, until it gets its own name again.
    ("call|http://b|My\tserver\n1", "Desk, c, My server 1"),
    ("tells|http://b|bee", "Desk, c, My server 1"),
    ("call|http://b|http://b", "Desk, c, bee"),
    # What an older app had: a name for one without, and further ones at the end.
    ("adopt|https://c|Sea", "Desk, Sea, bee"),
    ("adopt|https://c|", "Desk, Sea, bee"),
    ("adopt|http://d|http://d", "Desk, Sea, bee, d"),
    ("adopt|http://a:1|Desk", "Desk, Sea, bee, d"),
    ("tells|http://a:1|Office", "Office, Sea, bee, d"),
    # A name of before that is its own is not one that the user gave.
    ("tells|https://c|Sea", "Office, Sea, bee, d"),
    ("tells|https://c|Ocean", "Office, Ocean, bee, d"),
    ("moves|http://b|https://b", "Office, Ocean, bee, d"),
    ("moves|http://none|https://none", "Office, Ocean, bee, d"),
    ("remove|http://b", "Office, Ocean, bee, d"),
    ("remove|https://b", "Office, Ocean, d"),
]


def test_the_list_of_computers_from_one_day_to_the_next(tmp_path):
    if not has_jdk():
        if os.environ.get("GITHUB_ACTIONS") and sys.platform == "linux":
            pytest.fail("the runners of GitHub have a JDK; without it nothing is tried")
        pytest.skip("needs a JDK")
    (tmp_path / "Asked.java").write_text(LIST, encoding="utf-8")
    files = [JAVA / "ComputerList.java", tmp_path / "Asked.java"]
    command = ["javac", "-encoding", "UTF-8", "-d", tmp_path, *files]
    subprocess.run(command, check=True, timeout=120)
    asked = subprocess.run(
        ["java", "-cp", tmp_path, "org.kohaku.terrarium.Asked", *(s for s, _ in STEPS)],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    assert list(zip([s for s, _ in STEPS], asked.stdout.splitlines())) == STEPS
