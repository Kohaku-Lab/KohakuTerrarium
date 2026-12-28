"""Configuration-root scoped ingress and immutable startup tool snapshots."""

import base64
import hashlib
import json
import secrets
import shutil
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from kohakuterrarium.hosting.records import (
    https_origin,
    read_json,
    workspace_identity,
    write_json,
)
from kohakuterrarium.hosting.tunnel.openai.client import TUNNEL_ID, check_key_file
from kohakuterrarium.mcp_server.config import GlobalToolsConfig, load_global_config
from kohakuterrarium.mcp_server.registry import WorkspaceRegistry
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.file.lock import FileLock

# The settings each managed tunnel has of its own.
MODE_SETTINGS = {
    "ngrok": ("ngrok_bin", "ngrok_config"),
    "cloudflare": (
        "cloudflared_bin",
        "cloudflare_tunnel_id",
        "cloudflare_credentials",
    ),
    "openai": ("tunnel_client_bin", "openai_tunnel_id", "openai_key_file"),
}
_MODE_NAMES = {"ngrok": "ngrok", "cloudflare": "Cloudflare", "openai": "OpenAI"}
# Modes that need no address of the user's.
NO_ORIGIN = {
    "cloudflare_quick": "The temporary address is given at every start",
    "openai": "The openai mode has no public address",
}
_PATHS = {"tools_config", "ngrok_config", "cloudflare_credentials", "openai_key_file"}
_PROGRAMS = {"ngrok_bin", "cloudflared_bin", "tunnel_client_bin"}


class Endpoint(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[2] = 2
    home_dir: str
    public_origin: str | None = None
    secret: str = Field(repr=False, pattern=r"^[A-Za-z0-9_-]{43,128}$")
    port: int = Field(default=8765, ge=1, le=65535)
    tunnel: Literal["ngrok", "cloudflare", "cloudflare_quick", "external", "openai"] = (
        "ngrok"
    )
    ngrok_bin: str = "ngrok"
    ngrok_config: str | None = None
    cloudflared_bin: str = "cloudflared"
    cloudflare_tunnel_id: str | None = None
    cloudflare_credentials: str | None = None
    tunnel_client_bin: str = "tunnel-client"
    openai_tunnel_id: str | None = None
    openai_key_file: str | None = None
    tools_config: str | None = None
    probe_proxy: str | None = None

    @field_validator("public_origin")
    @classmethod
    def validate_origin(cls, value):
        return None if value is None else https_origin(value)

    @model_validator(mode="after")
    def validate_way_in(self):
        if self.public_origin is None and self.tunnel not in NO_ORIGIN:
            raise ValueError("this mode has a public origin")
        if self.public_origin is not None and self.tunnel == "openai":
            raise ValueError("the openai mode has no public origin")
        return self

    @field_validator("probe_proxy")
    @classmethod
    def validate_probe_proxy(cls, value):
        if value is None:
            return None
        try:
            parsed = urlsplit(value)
            if (
                any(ord(char) <= 32 or ord(char) == 127 for char in value)
                or parsed.scheme != "http"
                or parsed.hostname not in {"127.0.0.1", "::1"}
                or not parsed.port
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path not in ("", "/")
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("invalid proxy")
        except ValueError:
            raise ValueError(
                "Probe proxy must be a local HTTP proxy URL without credentials"
            ) from None
        return value.rstrip("/")

    @property
    def url(self) -> str | None:
        """The URL for the client; None while there is no public address."""
        return self.public_origin and self.public_origin + "/mcp/" + self.secret

    @property
    def place(self) -> str | None:
        """What leads here: the address, or the ID of the tunnel at OpenAI."""
        return self.openai_tunnel_id if self.tunnel == "openai" else self.public_origin

    def serialized(self):
        excluded = set()
        if self.probe_proxy is None:
            excluded.add("probe_proxy")
        for mode in ("cloudflare", "openai"):
            if self.tunnel != mode:
                excluded.update(MODE_SETTINGS[mode])
        return self.model_dump(exclude=excluded)

    def summary(self):
        return self.model_dump(exclude={"secret", "version"})


class EndpointStore:
    """One unified endpoint and workspace registry per KT configuration root."""

    def __init__(self, home_dir: Path | None = None):
        self.home_dir = (home_dir or config_dir()).expanduser().resolve()
        self.home_dir.mkdir(parents=True, exist_ok=True)
        self.directory = self.home_dir / "mcp-serve" / "endpoint"
        self.record_path = self.directory / "connection.json"
        self.runtime_path = self.directory / "runtime.json"
        self.active_path = self.directory / "active.json"
        self.stop_path = self.directory / "stop.json"
        self.control_path = self.directory / "control.json"
        self.response_path = self.directory / "response.json"
        self.command_lock = FileLock(self.directory / "command.lock")
        self.instance_lock = FileLock(self.directory / "instance.lock")
        self.openai_url_path = self.directory / "openai-tunnel.url"
        self.registry = WorkspaceRegistry(self.directory / "workspaces.json")

    @property
    def server_arguments(self):
        return ["--home-dir", str(self.home_dir)]

    @property
    def process_directory(self):
        return str(self.home_dir)

    def owns(self, record):
        return record.home_dir == workspace_identity(self.home_dir)

    def read_configuration(self):
        try:
            raw = read_all(self.record_path)
        except FileNotFoundError:
            return None, None
        try:
            record = Endpoint.model_validate(json.loads(raw))
            if not self.owns(record):
                raise ValueError("different environment")
        except ValueError:
            raise ValueError("Invalid saved endpoint; restore it explicitly") from None
        return record, hashlib.sha256(raw).hexdigest()

    def load(self):
        record, _ = self.read_configuration()
        if record is None:
            raise ValueError(
                "Nothing runs and nothing is set up; kt mcp-serve start opens a "
                "temporary address, kt mcp-serve setup a lasting one"
            )
        return record

    def configure(self, **options):
        record, _ = self.read_configuration()
        candidate = self.build(record, **options)
        write_json(self.record_path, candidate.serialized())
        return candidate

    def build(self, base, **options):
        if options.get("import_connection"):
            raise ValueError("Use kt mcp-serve migrate for legacy connections")
        data = (
            base.model_dump()
            if base
            else {
                "home_dir": workspace_identity(self.home_dir),
                "secret": secrets.token_urlsafe(32),
            }
        )
        for name in (
            "public_origin",
            "tunnel",
            "port",
            "ngrok_bin",
            "ngrok_config",
            "cloudflared_bin",
            "cloudflare_tunnel_id",
            "cloudflare_credentials",
            "tunnel_client_bin",
            "openai_tunnel_id",
            "openai_key_file",
            "tools_config",
            "probe_proxy",
        ):
            value = options.get(name)
            if value is not None:
                if name in _PATHS:
                    value = str(Path(value).expanduser().resolve())
                if name in _PROGRAMS and ("/" in value or "\\" in value):
                    value = str(Path(value).expanduser().resolve())
                data[name] = value
        mode = data.get("tunnel", "ngrok")
        if mode in NO_ORIGIN:
            if options.get("public_origin"):
                raise ValueError(f"{NO_ORIGIN[mode]}: leave out --origin")
            data["public_origin"] = None
            if mode == "openai":
                if options.get("probe_proxy"):
                    raise ValueError(f"{NO_ORIGIN[mode]}: leave out --probe-proxy")
                data["probe_proxy"] = None
        elif not data.get("public_origin"):
            raise ValueError("This mode requires --origin, the public HTTPS address")
        for flag, name in (
            ("clear_tools_config", "tools_config"),
            ("clear_ngrok_config", "ngrok_config"),
            ("clear_probe_proxy", "probe_proxy"),
        ):
            if options.get(flag):
                if options.get(name) is not None:
                    raise ValueError("Cannot set and clear a configuration together")
                data[name] = None
        for other, names in MODE_SETTINGS.items():
            if other == mode:
                continue
            if any(options.get(key) or options.get(f"clear_{key}") for key in names):
                raise ValueError(f"{_MODE_NAMES[other]} settings require {other} mode")
            for key in names:
                data.pop(key, None)
        try:
            return Endpoint.model_validate(data)
        except ValueError:
            raise ValueError("Invalid MCP endpoint settings") from None

    def temporary(self, port: int | None = None) -> Endpoint:
        """The saved settings, if any, with a temporary address and a secret of its own.

        Nothing is saved.
        """
        saved, _ = self.read_configuration()
        record = self.build(saved, tunnel="cloudflare_quick", port=port)
        record.secret = secrets.token_urlsafe(32)
        return record

    def validate(self, record):
        self.tools(record)
        if record.tunnel == "ngrok":
            if not shutil.which(record.ngrok_bin):
                raise ValueError("ngrok executable not found")
            if record.ngrok_config:
                with Path(record.ngrok_config).open("rb") as stream:
                    stream.read(1)
        if record.tunnel == "cloudflare":
            if not shutil.which(record.cloudflared_bin):
                raise ValueError("cloudflared executable not found")
            if not record.cloudflare_tunnel_id or not record.cloudflare_credentials:
                raise ValueError(
                    "Cloudflare tunnel ID and credentials file are required"
                )
            try:
                tunnel_id = UUID(record.cloudflare_tunnel_id)
                with Path(record.cloudflare_credentials).open(
                    "r", encoding="utf-8"
                ) as stream:
                    credentials = json.load(stream)
                if (
                    not isinstance(credentials, dict)
                    or UUID(credentials["TunnelID"]) != tunnel_id
                    or not isinstance(credentials.get("AccountTag"), str)
                    or not credentials["AccountTag"]
                    or not isinstance(credentials.get("TunnelSecret"), str)
                    or len(base64.b64decode(credentials["TunnelSecret"], validate=True))
                    < 32
                ):
                    raise ValueError("credentials mismatch")
            except (ValueError, KeyError, TypeError, AttributeError):
                raise ValueError(
                    "Invalid Cloudflare tunnel ID or credentials file"
                ) from None

        if record.tunnel == "openai":
            if not shutil.which(record.tunnel_client_bin):
                raise ValueError("tunnel-client executable not found")
            if not record.openai_tunnel_id or not record.openai_key_file:
                raise ValueError("OpenAI tunnel ID and key file are required")
            if not TUNNEL_ID.fullmatch(record.openai_tunnel_id):
                raise ValueError(
                    "Invalid OpenAI tunnel ID: it is tunnel_ and 32 letters or digits"
                )
            check_key_file(Path(record.openai_key_file))

    def tools(self, record):
        return (
            load_global_config(Path(record.tools_config))
            if record.tools_config
            else GlobalToolsConfig()
        )

    @staticmethod
    def _tools_revision(config):
        return hashlib.sha256(
            json.dumps(
                config.model_dump(mode="json", by_alias=True), sort_keys=True
            ).encode()
        ).hexdigest()

    def configuration_summary(self, record):
        try:
            revision = self._tools_revision(self.tools(record))
        except (OSError, ValueError):
            revision = "invalid"
        return {**record.summary(), "tools_revision": revision}

    def active_summary(self, run_id):
        return {
            **self.load_active(run_id).summary(),
            "tools_revision": self._tools_revision(self.active_tools(run_id)),
        }

    def save_active(self, run_id, record, *, saved=True):
        """Keep what a run started with; ``saved`` is whether it is the saved setup."""
        write_json(
            self.active_path,
            {
                "run_id": run_id,
                "saved": saved,
                "connection": record.serialized(),
                "tools": self.tools(record).model_dump(by_alias=True),
            },
        )

    def note_active_origin(self, run_id, origin):
        """Keep the address a running temporary tunnel has now, or None."""
        self._note_active(run_id, "public_origin", origin)

    def note_active_port(self, run_id, port):
        """Keep the port a temporary run took because its own was not free."""
        self._note_active(run_id, "port", port)

    def _note_active(self, run_id, name, value):
        data, record = self._active(run_id)
        setattr(record, name, value)
        write_json(self.active_path, {**data, "connection": record.serialized()})

    def _active(self, run_id):
        try:
            data = read_json(self.active_path)
            record = Endpoint.model_validate(data["connection"])
            if not run_id or data["run_id"] != run_id or not self.owns(record):
                raise ValueError("identity")
            return data, record
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError(
                "Active configuration unavailable; stop and start the endpoint"
            ) from None

    def load_active(self, run_id):
        return self._active(run_id)[1]

    def runs_saved(self, run_id):
        """Whether the run was started with the saved setup."""
        return self._active(run_id)[0].get("saved", True)

    def active_tools(self, run_id):
        return GlobalToolsConfig.model_validate(self._active(run_id)[0]["tools"])

    def runtime(self):
        try:
            data = read_json(self.runtime_path)
            return data if isinstance(data, dict) else {}
        except (ValueError, OSError):
            return {}
