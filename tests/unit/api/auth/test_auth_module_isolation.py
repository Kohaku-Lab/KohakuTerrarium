"""Auth lives in ``src/kohakuterrarium/api/auth/``; nothing below ``api/`` knows of it."""

import ast
from pathlib import Path

from tests.helpers.source_tree import SOURCE, modules_naming

_AUTH_MOD = "kohakuterrarium.api.auth"


# The modules outside ``api/`` that own a part of the accounts themselves, and why.
_ALLOWED_OUTSIDE_API: dict[str, str] = {
    "cli/admin/admin.py": (
        "kt admin shares the auth.db + config.toml write paths with the "
        "admin-rotation API routes via api.auth.config_write — both "
        "callers must converge on one TOML writer to avoid wire-format "
        "drift between CLI and frontend."
    ),
    "cli/admin/give.py": (
        "``kt admin users give`` finds the account a copy is for; part of "
        "cli/admin/admin.py in a file of its own."
    ),
    "cli/admin/migrate.py": (
        "``kt admin migrate`` finds the account and its folders to move the "
        "shared files there; part of cli/admin/admin.py in a file of its own."
    ),
    "cli/admin/qr.py": (
        "``kt admin show-host-qr`` reads ``host_token`` from the auth "
        "config to build the ``ktconnect://`` URI; same boundary "
        "rationale as cli/admin/admin.py."
    ),
    "cli/doctor/open_things.py": (
        "``kt doctor`` reads the host and admin token from the auth config to "
        "ask the server running on this computer what it leaves open; same "
        "boundary rationale as cli/admin/qr.py."
    ),
}


def _module_imports_auth(tree: ast.Module) -> list[tuple[int, str]]:
    """Return ``[(line, module_name), ...]`` for every
    ``kohakuterrarium.api.auth.*`` import in the module."""
    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod == _AUTH_MOD or mod.startswith(_AUTH_MOD + "."):
                hits.append((node.lineno, mod))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == _AUTH_MOD or alias.name.startswith(_AUTH_MOD + "."):
                    hits.append((node.lineno, alias.name))
    return hits


def _is_inside_api(path: Path) -> bool:
    """True iff ``path`` lives under ``src/kohakuterrarium/api/``."""
    try:
        rel = path.relative_to(SOURCE)
    except ValueError:
        return False
    return rel.parts[:1] == ("api",)


class TestAuthIsolation:
    def test_no_cross_boundary_imports_outside_allowlist(self):
        violations: list[tuple[str, int, str]] = []
        for _module, path, tree in modules_naming(_AUTH_MOD):
            if _is_inside_api(path):
                continue  # api/* may import from api/auth/* freely
            rel = path.relative_to(SOURCE).as_posix()
            if rel in _ALLOWED_OUTSIDE_API:
                continue  # known carve-out
            for lineno, mod in _module_imports_auth(tree):
                violations.append((rel, lineno, mod))
        assert not violations, (
            "non-api modules import from kohakuterrarium.api.auth.* — "
            "this breaks the auth invariant.  Add to "
            "_ALLOWED_OUTSIDE_API with a written reason if intentional:\n"
            + "\n".join(f"  {f}:{ln} → {m}" for f, ln, m in violations)
        )

    def test_carve_outs_actually_use_auth(self):
        """An entry that is no longer true would let a new import through."""
        for rel, reason in _ALLOWED_OUTSIDE_API.items():
            path = SOURCE / rel
            assert (
                path.is_file()
            ), f"allowlist entry {rel} doesn't exist on disk; remove the entry"
            hits = _module_imports_auth(ast.parse(path.read_text(encoding="utf-8")))
            assert hits, (
                f"allowlist entry {rel} no longer imports from "
                f"kohakuterrarium.api.auth.* — stale entry; remove it.\n"
                f"reason was: {reason}"
            )
