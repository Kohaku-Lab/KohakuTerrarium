"""Unit tests for :mod:`kohakuterrarium.validate` (+ ``kt doctor``).

The validators are the raise-instead-of-warn re-exposure of existing
logic (E4) — every test pins that failures RAISE typed errors and that
successes return real data.
"""

import sys

import pytest

from kohakuterrarium import validate
from kohakuterrarium.errors import (
    ConfigNotFoundError,
    ExternalBackendBindingError,
    LLMNotConfiguredError,
    PackageNotInstalledError,
)
from kohakuterrarium.cli.doctor import doctor_cli
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.profiles.types import LLMProfile
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.unit._fakes.package_backend import (
    PROVIDER_SOURCE,
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)


def _write_creature(tmp_path, name="vtest"):
    (tmp_path / "config.yaml").write_text(
        f"name: {name}\n"
        "input:\n  type: none\n"
        "output:\n  type: none\n"
        "tools:\n  - name: bash\n",
        encoding="utf-8",
    )
    return tmp_path


class TestValidateConfig:
    def test_valid_folder_returns_config(self, tmp_path):
        cfg = validate.config(_write_creature(tmp_path))
        assert cfg.name == "vtest"

    def test_missing_folder_raises(self, tmp_path):
        with pytest.raises(ConfigNotFoundError):
            validate.config(tmp_path / "ghost")

    def test_uninstalled_package_ref_raises(self, tmp_path, monkeypatch):
        from kohakuterrarium.packages import locations as loc_mod

        monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "none")
        with pytest.raises(PackageNotInstalledError):
            validate.config("@ghost/creatures/x")

    def test_broken_base_config_raises(self, tmp_path):
        (tmp_path / "config.yaml").write_text(
            "name: x\nbase_config: creatures/ghost\n", encoding="utf-8"
        )
        with pytest.raises(ConfigNotFoundError, match="base_config"):
            validate.config(tmp_path)


class TestValidateLLM:
    def test_unresolvable_selector_raises(self, monkeypatch):
        import kohakuterrarium.validate as v_mod

        monkeypatch.setattr(v_mod, "resolve_controller_llm", lambda *a, **kw: None)
        with pytest.raises(LLMNotConfiguredError):
            validate.llm("ghost/selector")

    def test_no_default_raises_with_hint(self, monkeypatch):
        import kohakuterrarium.validate as v_mod

        monkeypatch.setattr(v_mod, "resolve_controller_llm", lambda *a, **kw: None)
        with pytest.raises(LLMNotConfiguredError, match="kt model default"):
            validate.llm(None)

    def test_resolvable_returns_identifier(self, monkeypatch):
        import kohakuterrarium.validate as v_mod

        profile = LLMProfile(
            name="p", model="gpt-4", provider="openai", backend_type="openai"
        )
        monkeypatch.setattr(v_mod, "resolve_controller_llm", lambda *a, **kw: profile)
        monkeypatch.setattr(v_mod, "_create_from_profile", lambda p: object())
        out = validate.llm("p")
        assert "gpt-4" in out or "p" in out


class TestValidateCreature:
    def test_dry_run_build_reports(self, tmp_path):
        report = validate.creature(
            _write_creature(tmp_path), llm_binding=ScriptedLLM(["x"])
        )
        assert report.name == "vtest"
        assert "bash" in report.tools
        assert report.config_path == str(tmp_path.resolve())
        assert report.warnings == []

    def test_a_key_that_means_nothing_is_a_warning(self, tmp_path):
        config = _write_creature(tmp_path) / "config.yaml"
        with config.open("a", encoding="utf-8") as f:
            f.write("subagents:\n  - {name: explore, prompt: Map., max_turns: 3}\n")
            f.write("  - response\n")
        report = validate.creature(tmp_path, llm_binding=ScriptedLLM(["x"]))
        assert "explore" in report.subagents
        unused, gone = report.warnings
        assert "'explore' sets `prompt`" in unused
        assert "'response'" in gone and "response" not in report.subagents

    def test_unknown_tool_fails_loudly(self, tmp_path):
        from kohakuterrarium.errors import ConfigError

        (tmp_path / "config.yaml").write_text(
            "name: bad\n"
            "input:\n  type: none\n"
            "output:\n  type: none\n"
            "tools:\n  - name: definitely_no_tool\n",
            encoding="utf-8",
        )
        with pytest.raises(ConfigError, match="Unknown built-in tool"):
            validate.creature(tmp_path, llm_binding=ScriptedLLM(["x"]))


class TestValidatePing:
    async def test_ping_round_trip_with_instance(self):
        reply = await validate.ping(ScriptedLLM(["pong"]))
        assert "pong" in reply


class TestDoctorCli:
    def test_doctor_all_green(self, tmp_path, monkeypatch, capsys):
        import kohakuterrarium.cli.doctor as doc_mod

        monkeypatch.setattr(doc_mod, "config_dir", lambda: tmp_path / "cfg")
        monkeypatch.setattr(doc_mod, "list_packages", lambda: [])
        monkeypatch.setattr(doc_mod, "get_default_model", lambda: "m")
        monkeypatch.setattr(doc_mod.validate, "llm", lambda sel: "prov/m")
        rc = doctor_cli()
        out = capsys.readouterr().out
        assert rc == 0
        assert "All checks passed." in out

    def test_doctor_reports_package_backend_status(self, kt_home, monkeypatch, capsys):
        install_backend_package(
            kt_home,
            "p",
            [echo_backend(credentials="external")],
            presets=[{"name": "echo-m", "provider": "echo", "model": "m"}],
        )
        rc = doctor_cli(llm="echo/echo-m")
        out = capsys.readouterr().out
        assert rc == 0, out
        assert "backend status (echo)" in out and "echo ready" in out

    def test_doctor_red_when_package_backend_check_fails(
        self, kt_home, monkeypatch, capsys
    ):
        source = PROVIDER_SOURCE.replace(
            'return "echo ready"', 'raise RuntimeError("Not logged in")'
        )
        install_backend_package(
            kt_home,
            "p",
            [echo_backend(credentials="external")],
            source=source,
            presets=[{"name": "echo-m", "provider": "echo", "model": "m"}],
        )
        rc = doctor_cli(llm="echo/echo-m")
        out = capsys.readouterr().out
        assert rc == 1
        assert "Not logged in" in out

    def test_doctor_names_a_compiled_package_that_does_not_load(
        self, tmp_path, monkeypatch, capsys
    ):
        import kohakuterrarium.cli.doctor as doc_mod

        broken = "from nowhere_at_all import missing\n"
        (tmp_path / "kt_broken_native.py").write_text(broken, encoding="utf-8")
        monkeypatch.syspath_prepend(str(tmp_path))
        names = ("kt_not_installed", "kt_broken_native", "json")
        monkeypatch.setattr(doc_mod, "COMPILED_PACKAGES", names)
        ok, detail = doc_mod._check("x", doc_mod._compiled_packages)
        assert not ok and "kt_broken_native: No module" in detail
        monkeypatch.setattr(doc_mod, "COMPILED_PACKAGES", names[::2])
        assert doc_mod._check("x", doc_mod._compiled_packages) == (True, "json")

    def test_doctor_red_on_llm_failure(self, tmp_path, monkeypatch, capsys):
        import kohakuterrarium.cli.doctor as doc_mod

        def _boom(sel):
            raise LLMNotConfiguredError("no profile")

        monkeypatch.setattr(doc_mod, "config_dir", lambda: tmp_path / "cfg")
        monkeypatch.setattr(doc_mod, "list_packages", lambda: [])
        monkeypatch.setattr(doc_mod, "get_default_model", lambda: "m")
        monkeypatch.setattr(doc_mod.validate, "llm", _boom)
        rc = doctor_cli()
        out = capsys.readouterr().out
        assert rc == 1
        assert "FAILED" in out
        assert "no profile" in out

    def test_doctor_creature_target(self, tmp_path, monkeypatch, capsys):
        import kohakuterrarium.cli.doctor as doc_mod

        creature_dir = tmp_path / "agent"
        creature_dir.mkdir()
        _write_creature(creature_dir, name="doc-agent")
        monkeypatch.setattr(doc_mod, "config_dir", lambda: tmp_path / "cfg")
        monkeypatch.setattr(doc_mod, "list_packages", lambda: [])
        monkeypatch.setattr(doc_mod, "get_default_model", lambda: "m")
        monkeypatch.setattr(doc_mod.validate, "llm", lambda sel: "prov/m")
        # The creature dry-run hits the REAL validate.creature — config
        # parsing, tool registration, the lot.  Bind a ScriptedLLM so no
        # model resolution is needed.  (Capture the real function first
        # — the patched attribute IS ``validate.creature``.)
        real_creature = validate.creature
        monkeypatch.setattr(
            doc_mod.validate,
            "creature",
            lambda t: real_creature(t, llm_binding=ScriptedLLM(["x"])),
        )
        with (creature_dir / "config.yaml").open("a", encoding="utf-8") as f:
            f.write("subagents:\n  - {name: critic, max_turn: 3}\n")
        rc = doctor_cli(str(creature_dir))
        out = capsys.readouterr().out
        assert rc == 0
        assert "doc-agent" in out
        assert " ! Sub-agent 'critic' sets `max_turn`" in out
        assert "did you mean `max_turns`?" in out
        assert "All checks passed." in out


class TestBoundBackends:
    """A backend bound to an external creature is checked without building a model."""

    def test_llm_validates_the_creature_class_not_a_provider(self, kt_home):
        module = install_harness_package(kt_home)
        assert validate.llm("fakeh/h-1") == "fakeh/h-1"
        assert sys.modules[module].HarnessProvider.built == []

    def test_llm_rejects_a_binding_to_a_non_creature(self, kt_home):
        install_harness_package(kt_home, creature_class="NotACreature")
        with pytest.raises(
            ExternalBackendBindingError, match="not an ExternalCreature"
        ):
            validate.llm("fakeh/h-1")

    async def test_ping_refuses_a_bound_backend(self, kt_home):
        install_harness_package(kt_home)
        with pytest.raises(ExternalBackendBindingError, match="a ping target"):
            await validate.ping("fakeh/h-1")

    def test_creature_dry_run_builds_the_bound_class(self, kt_home, tmp_path):
        install_harness_package(kt_home)
        report = validate.creature(_write_creature(tmp_path), llm_binding="fakeh/h-1")
        assert report.model_identifier == "fakeh/h-1"

    def test_doctor_reports_the_bound_backend(self, kt_home, capsys):
        install_harness_package(kt_home)
        rc = doctor_cli(llm="fakeh/h-1")
        out = capsys.readouterr().out
        assert rc == 0, out
        assert "harness ready" in out


@pytest.mark.real_llm_provider
class TestSubscriptionSignIn:
    """A subscription model nobody signed in to does not pass."""

    @pytest.fixture
    def signed_in(self, monkeypatch):
        def set_tokens(tokens):
            monkeypatch.setattr(
                CodexTokens, "load", classmethod(lambda cls, path=None: tokens)
            )

        set_tokens(None)
        return set_tokens

    def test_llm_and_creature_need_the_login(self, signed_in, tmp_path, capsys):
        folder = _write_creature(tmp_path)
        with pytest.raises(LLMNotConfiguredError, match="Not signed in to Codex"):
            validate.llm("codex/gpt-6-astra")
        with pytest.raises(LLMNotConfiguredError, match="Not signed in to Codex"):
            validate.creature(folder, llm_binding="codex/gpt-6-astra")
        assert doctor_cli(llm="codex/gpt-6-astra") == 1
        assert "kt login codex" in capsys.readouterr().out

        signed_in(CodexTokens(access_token="t", refresh_token="r", expires_at=9e9))
        assert validate.llm("codex/gpt-6-astra").startswith("codex/")
        assert doctor_cli(llm="codex/gpt-6-astra") == 0
        assert "not contacted: --ping" in capsys.readouterr().out
