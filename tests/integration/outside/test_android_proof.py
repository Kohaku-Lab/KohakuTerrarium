"""An address proves that it is the computer before the Android app uses its login there.

``Proof.java`` and ``Addresses.java`` run here as they do on the phone, against the real
entrance.
"""

import asyncio
import json
import os
import socketserver
import subprocess
import sys
import threading

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.ways.home import HomeWay
from tests.helpers.jdk import has_jdk
from tests.helpers.network.kt.tunnel import Way
from tests.helpers.scripts import ROOT

JAVA = ROOT / "packaging/android/template/app/src/main/java/org/kohaku/terrarium"
# Asks the address by a secret, as one that gave a proof before ("known") or not ("new");
# "paired" gets the secret in its cookies while the address is asked by the one of before.
ASKED = """package org.kohaku.terrarium;

import java.util.*;

public class Asked {
    public static void main(String[] one) {
        String kept = one[3].equals("known") ? "proves " + one[0] : "";
        Addresses all = new Addresses(one[0], kept);
        Iterator<String> cookies = List.of("kt_device=" + one[1] + ".of-before",
            "a=b; kt_device=00ff.of-another-port; kt_device_" + one[1] + "=" + one[1] + "."
                + one[2]).iterator();
        Proof.Result answer = one[3].equals("paired")
            ? Proof.ask(one[0], cookies::next, 60_000)
            : Proof.ask(one[0], one[1], one[2], 60_000);
        System.out.print(answer + " " + all.trusts(one[0], answer) + " " + all.mayShow(one[0]));
    }
}
"""
PROVEN = "PROVEN true false"
# Prints how often the address was asked after each step.
KEPT = """package org.kohaku.terrarium;

public class Kept {
    static long now = 0;
    static int asked = 0;
    static boolean good = true;
    static KeptProof proof = new KeptProof(() -> now);

    static void step(String address) {
        boolean holds = proof.holds(address, () -> { asked++; return good; });
        System.out.print(asked + (holds ? "+ " : "- "));
    }

    public static void main(String[] all) {
        for (int part = 0; part < 100; part++) proof.holds("http://a", () -> { asked++; return good; });
        step("http://a");
        now += KeptProof.KEEP_MS; step("http://a");
        good = false; step("http://a");
        proof.beginsAnew(); step("http://a");
        step("http://a");
        good = true; proof.beginsAnew(); step("http://a");
        good = false; proof.beginsAnew(); step("http://a");
        good = true; now += KeptProof.AGAIN_MS; step("http://a");
        step("http://b");
        proof.beginsAnew();
        boolean late = proof.holds("http://b", () -> { asked++; proof.beginsAnew(); return true; });
        System.out.print(late);
    }
}
"""
# What the app does with the requests of a page, and how long it waits.
CODED = """package org.kohaku.terrarium;

public class Coded {
    public static void main(String[] one) {
        ByCode way = new ByCode();
        for (String step : one) {
            String[] said = step.split(" ");
            switch (said[0]) {
                case "loads": way.loads(said[1]); break;
                case "shows": way.shows(said[1]); break;
                default: System.out.print(ByCode.goes(said[1], said[0].equals("underway")) + " ");
                    continue;
            }
            System.out.print(way.proofMs() + "/" + way.pageMs(12_000) + " ");
        }
    }
}
"""
# Whether the next start of the app leads to the computer, after each step.
ENTERED = """package org.kohaku.terrarium;

public class Entered {
    public static void main(String[] one) {
        LetIn computer = new LetIn(false);
        for (String step : one) {
            String[] said = step.split(" ");
            switch (said[1]) {
                case "scans": computer.goesTo("http://a/#pair=x", computer.is()); break;
                case "opens": computer.goesTo("http://a", true); break;
                case "loads": computer.loads(); break;
                case "gets": computer.refuses(Integer.parseInt(said[2])); break;
                default: computer.shows();
            }
            System.out.print(computer.is() + " ");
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
    (folder / "Kept.java").write_text(KEPT, encoding="utf-8")
    parts = ("Addresses", "ByCode", "LetIn", "Proof", "KeptProof")
    files = [JAVA / f"{name}.java" for name in parts]
    (folder / "Entered.java").write_text(ENTERED, encoding="utf-8")
    (folder / "Coded.java").write_text(CODED, encoding="utf-8")
    files += [folder / f"{name}.java" for name in ("Asked", "Kept", "Coded", "Entered")]
    command = ["javac", "-encoding", "UTF-8", "-d", folder, *files]
    subprocess.run(command, check=True, timeout=120)
    return folder


def test_a_page_asks_once_for_its_parts_and_again_where_it_begins_anew(built):
    """A hundred parts, one question; again after some seconds, and at once in another
    network or for a code the user reads, whatever the answer of before was; an answer
    that was on its way then is worth nothing."""
    command = ["java", "-cp", built, "org.kohaku.terrarium.Kept"]
    asked = subprocess.run(
        command, capture_output=True, text=True, check=True, timeout=120
    )
    assert asked.stdout == "1+ 2+ 2+ 3- 3- 4+ 5- 6+ 7+ false"


def test_a_code_the_user_reads_always_leads_on_and_gives_the_computer_time(built):
    """On its way to a computer the app goes to no other one by itself, but always to one
    whose code is read; until its page is there that one has longer for its proof."""
    steps = {
        "underway http://a": "false",
        "underway http://b/#pair=x": "true",
        "resting http://a": "true",
        "loads http://a": "2500/12000",
        "loads http://b/#pair=x": "8000/20000",
        "shows http://b/#pair=x": "8000/20000",
        "shows http://b/": "2500/12000",
    }
    asked = subprocess.run(
        ["java", "-cp", built, "org.kohaku.terrarium.Coded", *steps],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    assert asked.stdout.split() == list(steps.values())


def test_the_app_comes_back_to_a_computer_once_it_was_let_in(built):
    """A pairing nobody answered is over with the app, which then begins at the phone. A
    computer that let the phone in stays, also while a tunnel answers for it with an error;
    one that asks to pair again does not."""
    steps = {
        "1 scans": "false",
        "2 gets 401": "false",
        "3 shows": "false",
        "4 shows": "false",
        "5 loads": "false",
        "6 shows": "true",
        "7 opens": "true",
        "8 gets 502": "true",
        "9 loads": "true",
        "10 gets 401": "false",
        "11 shows": "false",
        "12 opens": "true",
        "13 scans": "false",
        "14 gets 502": "false",
        "15 shows": "false",
    }
    asked = subprocess.run(
        ["java", "-cp", built, "org.kohaku.terrarium.Entered", *steps],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    assert asked.stdout.split() == list(steps.values())


class Other(socketserver.ThreadingTCPServer):
    """An address that is not the computer: it always answers ``body``."""

    daemon_threads = True

    def __init__(self, body: str) -> None:
        self.heard = b""
        other = self

        class Answers(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                length = 0
                while (line := self.rfile.readline()).strip():
                    other.heard += line
                    if line.lower().startswith(b"content-length:"):
                        length = int(line.split(b":")[1])
                other.heard += self.rfile.read(length)
                head = "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                size = f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
                self.wfile.write((head + size + body).encode())

        super().__init__(("127.0.0.1", 0), Answers)
        self.address = f"http://127.0.0.1:{self.server_address[1]}"
        threading.Thread(target=self.serve_forever, daemon=True).start()


async def test_an_address_proves_that_it_is_the_computer(built, tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    home = HomeWay(tmp_path, lambda: "127.0.0.1")
    remote = RemoteAccess(FastAPI(), ways=[home, Way("cloudflare_quick", 0)])

    async def app_asks(address: str, secret: str, how: str = "known") -> str:
        command = ["java", "-cp", str(built), "org.kohaku.terrarium.Asked"]
        asked = await asyncio.to_thread(
            subprocess.run,
            [*command, address, device, secret, how],
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
        return asked.stdout

    async def opened(way: str) -> str:
        await remote.open(way)
        async with asyncio.timeout(60):
            while True:
                rows = {one["way"]: one for one in remote.status()["openings"]}
                if rows[way]["state"] == "open":
                    return rows[way]["address"]
                await asyncio.sleep(0.02)

    others = []
    try:
        # Paired at the outside address; the home network is open too.
        outside = await opened("cloudflare_quick")
        async with httpx.AsyncClient(base_url=outside, trust_env=False) as phone:
            body = {"code": remote.desk.code}
            started = (await phone.post("/pair/start", json=body)).json()
            remote.desk.answer(remote.status()["request"]["id"], True)
            ticket = {"ticket": started["ticket"]}
            await phone.post("/pair/wait", json=ticket)
        at_home = await opened("home")
        (row,) = remote.status()["devices"]
        device, ticket = row["id"], remote.ticket_for(row["id"], at_home)

        assert await app_asks(at_home, ticket, "new") == PROVEN
        async with httpx.AsyncClient(base_url=at_home, trust_env=False) as phone:
            await phone.post("/pair/elsewhere", json={"ticket": ticket})
            secret = next(iter(phone.cookies.values())).partition(".")[2]
        assert await app_asks(at_home, secret) == PROVEN
        assert await app_asks(at_home, secret, "paired") == PROVEN
        assert (await app_asks(at_home, "of-another-device")).startswith("WRONG false")

        async with httpx.AsyncClient(base_url=at_home, trust_env=False) as listener:
            question = {"device": device, "number": "7" * 64}
            once = (await listener.post("/pair/proof", json=question)).text
        assert json.loads(once)["proofs"]
        for answer in ('{"device":{}}', once):
            other = Other(answer)
            others.append(other)
            for shared in (secret, ticket):
                said = await app_asks(other.address, shared)
                assert said == "WRONG false false"
                assert shared.encode() not in other.heard
            assert b"cookie" not in other.heard.lower()
            assert b"POST /pair/proof" in other.heard

        assert await app_asks(others[0].address, secret, "new") == "WRONG true true"
        await remote.close(way_id="home")
        assert (await app_asks(at_home, secret)).startswith("SILENT false")
    finally:
        for other in others:
            other.shutdown()
            other.server_close()
        await remote.shut_down()
