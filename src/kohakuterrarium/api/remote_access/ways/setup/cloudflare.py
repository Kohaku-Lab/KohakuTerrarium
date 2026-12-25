"""Setting up a name of the user's own domain at Cloudflare: log in, choose the name."""

import asyncio
import re
import secrets
from pathlib import Path
from typing import Any

from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.remote_access.ways.cloudflare.program import ready_program
from kohakuterrarium.api.remote_access.ways.setup.base import WaySetup
from kohakuterrarium.api.remote_access.ways.setup.names import typed_host
from kohakuterrarium.mcp_server.records import read_json, write_json
from kohakuterrarium.serving.tunnel.cloudflared.named import (
    account_certificate,
    create_command,
    is_taken,
    login_command,
    login_link,
    route_command,
    routed_name,
)
from kohakuterrarium.serving.tunnel.cloudflared.program import CloudflaredProgram
from kohakuterrarium.serving.tunnel.process import TunnelProcess

_LOGIN_SECONDS = 15 * 60
_ACCOUNT_SECONDS = 120
_TUNNEL = ("tunnel_id", "credentials")
_TUNNEL_ID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


class CloudflareSetup(WaySetup):
    """Keeps the tunnel's id, its secret's file and the chosen name in ``folder``."""

    def __init__(
        self, folder: Path, program: CloudflaredProgram, home: Path | None = None
    ) -> None:
        super().__init__()
        self._folder = folder
        self._program = program
        self._certificate = account_certificate(home or Path.home())
        self._config = folder / "account.json"
        self._record_file = folder / "tunnel.json"
        self._link: str | None = None
        self._logging_in = False
        self.record = self._load()

    def _load(self) -> dict[str, str]:
        try:
            record = read_json(self._record_file)
            usable = (
                _TUNNEL_ID.fullmatch(record["tunnel_id"])
                and Path(record["credentials"]).is_file()
            )
        except (OSError, ValueError, KeyError, TypeError):
            return {}
        return record if usable else {}

    def step(self) -> str | None:
        if self.record.get("host"):
            return None
        logged_in = self._certificate.is_file() and not (self._logging_in and self.busy)
        return "name" if logged_in else "login"

    def address(self) -> str | None:
        host = self.record.get("host")
        return f"https://{host}" if host else None

    def link(self) -> str | None:
        return self._link

    def log_in(self) -> None:
        if self.busy:
            return
        if self.step() != "login":
            raise WayError("wrong_step")
        self._logging_in = True
        self._start(self._log_in())

    def submit(self, values: dict[str, str]) -> None:
        if self.busy or self.step() != "name":
            raise WayError("wrong_step")
        self._start(self._make(typed_host(values.get("name", ""))))

    def forget(self) -> None:
        """Forget the name; the tunnel is kept for the next one."""
        tunnel = {key: self.record[key] for key in _TUNNEL if key in self.record}
        if tunnel:
            write_json(self._record_file, tunnel)
        self.record, self._problem = tunnel, None

    async def _log_in(self) -> None:
        def read(line: str) -> None:
            link = login_link(line)
            if link and link != self._link:
                self._link = link
                self.on_change()

        process: TunnelProcess | None = None
        try:
            program = await asyncio.to_thread(ready_program, self._program)
            command = login_command(program, self._config)
            process = TunnelProcess(command, read, opens_browser=True)
            await asyncio.wait_for(process.wait_ended(), _LOGIN_SECONDS)
        except asyncio.TimeoutError:
            pass
        finally:
            if process is not None:
                await process.stop()
            self._link, self._logging_in = None, False
        if not self._certificate.is_file():
            raise WayError("login_failed")

    async def _make(self, host: str) -> None:
        program = await asyncio.to_thread(ready_program, self._program)
        kept = bool(self.record)
        if not kept:
            await self._create(program)
        lines = await self._route(program, host)
        if kept and not _answered(lines):
            # Another account, the tunnel was deleted there, or there is no network.
            lines = await self._replace(program, host)
        name = next(filter(None, map(routed_name, lines)), "").rstrip(".").lower()
        if name == host:
            self._save(host=host)
        elif name:
            # Outside the domain of the login, Cloudflare puts the name in front of it.
            raise WayError("wrong_domain", name, name.removeprefix(f"{host}."))
        else:
            taken = any(map(is_taken, lines))
            raise WayError("name_taken" if taken else "setup_failed", _last(lines))

    async def _replace(self, program: Path, host: str) -> list[str]:
        """Lead the name to a new tunnel; the known one stays until that answers."""
        known, lines = self.record, []
        try:
            await self._create(program)
            lines = await self._route(program, host)
        finally:
            unused = known
            if not _answered(lines):
                unused = self.record
                self._save(**known)
            if unused["credentials"] != self.record["credentials"]:
                Path(unused["credentials"]).unlink(missing_ok=True)
        return lines

    async def _route(self, program: Path, host: str) -> list[str]:
        return await self._ask(
            route_command(
                program,
                self._config,
                self._certificate,
                self.record["tunnel_id"],
                host,
            )
        )

    async def _create(self, program: Path) -> None:
        name = f"kohakuterrarium-{secrets.token_hex(3)}"
        credentials = self._folder / f"{name}.json"
        command = create_command(
            program, self._config, self._certificate, name, credentials
        )
        lines = await self._ask(command)
        try:
            tunnel_id = read_json(credentials)["TunnelID"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise WayError("setup_failed", _last(lines)) from exc
        self._save(tunnel_id=tunnel_id, credentials=str(credentials))

    async def _ask(self, command: list[str]) -> list[str]:
        """Run one command of the account to its end; the lines it printed."""
        lines: list[str] = []
        process = TunnelProcess(command, lines.append)
        try:
            await asyncio.wait_for(process.wait_ended(), _ACCOUNT_SECONDS)
        except asyncio.TimeoutError as exc:
            raise WayError("setup_failed", "Cloudflare did not answer") from exc
        finally:
            await process.stop()
        return lines

    def _save(self, **values: Any) -> None:
        self.record = {**self.record, **values}
        write_json(self._record_file, self.record)


def _answered(lines: list[str]) -> bool:
    return any(routed_name(line) or is_taken(line) for line in lines)


def _last(lines: list[str]) -> str:
    return next((line for line in reversed(lines) if line.strip()), "no answer")


__all__ = ["CloudflareSetup"]
