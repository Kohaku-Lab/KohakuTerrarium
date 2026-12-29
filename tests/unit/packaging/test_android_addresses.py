"""The addresses of one computer in the Android app: which are kept, and in which order
they are tried. ``Addresses.java`` runs here as it does there.
"""

import os
import subprocess
import sys

import pytest

from tests.helpers.jdk import has_jdk
from tests.helpers.scripts import ROOT

ADDRESSES = (
    ROOT
    / "packaging/android/template/app/src/main/java/org/kohaku/terrarium/Addresses.java"
)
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


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not has_jdk():
        if os.environ.get("GITHUB_ACTIONS") and sys.platform == "linux":
            pytest.fail("the runners of GitHub have a JDK; without it nothing is tried")
        pytest.skip("needs a JDK")
    folder = tmp_path_factory.mktemp("java")
    (folder / "Asked.java").write_text(ASKED, encoding="utf-8")
    command = ["javac", "-encoding", "UTF-8", "-d", folder, ADDRESSES]
    subprocess.run([*command, folder / "Asked.java"], check=True, timeout=120)
    return folder


def test_the_addresses_of_a_computer_from_one_day_to_the_next(built):
    """Paired at home; outside it learns two more. A temporary one that is gone is dropped,
    a closed fixed one stays; one that forgot the app is asked for anew; a stranger's
    address is never used."""
    steps = [
        ("order", "http://home"),
        ("open http://home https://own https://words", "https://own https://words"),
        ("in https://own", ""),
        ("in https://words changes", ""),
        ("use https://words", ""),
        ("use https://stranger", ""),
        ("order", "http://home https://words https://own"),
        ("use http://home", ""),
        ("open", ""),
        ("order", "http://home https://own"),
        ("out http://home", ""),
        ("order", "https://own"),
        ("open http://home", "http://home"),
        ("out https://own", ""),
        ("order", "http://home"),
    ]
    command = ["java", "-cp", built, "org.kohaku.terrarium.Asked"]
    asked = subprocess.run(
        [*command, *(step for step, _ in steps)],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    said = asked.stdout.splitlines()
    assert list(zip([step for step, _ in steps], said)) == steps
