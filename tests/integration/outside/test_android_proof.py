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
# Asks the address by a secret, as one that gave a proof before ("known") or not ("new").
ASKED = """package org.kohaku.terrarium;

public class Asked {
    public static void main(String[] one) {
        String kept = one[3].equals("known") ? "proves " + one[0] : "";
        Addresses all = new Addresses(one[0], kept);
        Proof.Result answer = Proof.ask(one[0], one[1], one[2]);
        System.out.print(answer + " " + all.trusts(one[0], answer) + " " + all.mayShow(one[0]));
    }
}
"""
PROVEN = "PROVEN true false"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not has_jdk():
        if os.environ.get("GITHUB_ACTIONS") and sys.platform == "linux":
            pytest.fail("the runners of GitHub have a JDK; without it nothing is tried")
        pytest.skip("needs a JDK")
    folder = tmp_path_factory.mktemp("java")
    (folder / "Asked.java").write_text(ASKED, encoding="utf-8")
    files = [JAVA / "Addresses.java", JAVA / "Proof.java", folder / "Asked.java"]
    command = ["javac", "-encoding", "UTF-8", "-d", folder, *files]
    subprocess.run(command, check=True, timeout=120)
    return folder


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
