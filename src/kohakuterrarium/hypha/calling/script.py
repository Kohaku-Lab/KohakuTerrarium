"""What a computer gets that calls: a shell script with the caller in it."""

import base64
import shlex
import zlib
from functools import lru_cache
from importlib import resources

from kohakuterrarium.hypha.lines.line import KEPT_PYTHON, PYTHONS, READY

_SCRIPT = """#!/bin/sh
# Lends this computer to KohakuTerrarium at {address} while it runs. It installs nothing.
u={url}
export KT_READY={ready}
c={code}
run() {{ exec "$1" -c "import base64,zlib;exec(compile(zlib.decompress(base64.b64decode('$c')),'caller','exec'))" "$u"; }}
good() {{ command -v "$1" >/dev/null 2>&1 && "$1" -c 'import sys,ssl,zlib,asyncio;sys.exit(sys.version_info<(3,10))' >/dev/null 2>&1; }}
p=
for one in {pythons} "{kept}"; do good "$one" && p=$one && break; done
if [ -z "$p" ]; then
  l=gnu; ls /lib/ld-musl-* >/dev/null 2>&1 && l=musl
  d=$HOME/.cache/kohakuterrarium
  echo "There is no Python 3.10 or newer here. Fetching one into $d ..."
  mkdir -p "$d/new" && chmod 700 "$d" || exit 1
  f="$u/python/$(uname -s)/$(uname -m)/$l"
  {{ if command -v curl >/dev/null 2>&1; then curl -fsSL "$f"; else wget -qO- "$f"; fi; }} > "$d/python.tgz" \\
    && tar -xzf "$d/python.tgz" -C "$d/new" && rm -rf "$d/python" && mv "$d/new/python" "$d/python"
  rm -rf "$d/new" "$d/python.tgz"
  p={kept_line}
  good "$p" || {{ echo "That did not work. Install Python 3.10 or newer and paste the line again."; exit 1; }}
fi
if [ "$1" = stay ]; then
  export KT_STAY=1
  ( trap '' HUP; run "$p" ) </dev/null >/dev/null 2>&1 &
  echo "This computer calls KT until it restarts. To end it: kill $!"
  exit 0
fi
run "$p" </dev/null
"""


@lru_cache(maxsize=1)
def _caller() -> str:
    text = resources.files(__package__).joinpath("caller.py").read_bytes()
    return base64.b64encode(zlib.compress(text, 9)).decode("ascii")


def script_for(address: str, code: str) -> str:
    """The script that calls KT at ``address`` with ``code`` (blocking)."""
    return _SCRIPT.format(
        address=address,
        url=shlex.quote(f"{address}/hand/{code}"),
        ready=shlex.quote(READY),
        code=_caller(),
        pythons=PYTHONS,
        kept=KEPT_PYTHON,
        kept_line=KEPT_PYTHON,
    )


def line_for(address: str, code: str, *, stay: bool = False) -> str:
    """The one line to paste into a terminal there."""
    script = shlex.quote(f"{address}/hand/{code}")
    ends = " -s stay" if stay else ""
    return f"(curl -fsSL {script} || wget -qO- {script}) | sh{ends}"


__all__ = ["line_for", "script_for"]
