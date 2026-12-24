"""Whether KohakuTerrarium runs in a container."""

import os
from pathlib import Path

_MARKS = ("/.dockerenv", "/run/.containerenv")


def in_container() -> bool:
    """Whether Docker, Podman or Kubernetes runs this process."""
    return "KUBERNETES_SERVICE_HOST" in os.environ or any(
        Path(mark).exists() for mark in _MARKS
    )


__all__ = ["in_container"]
