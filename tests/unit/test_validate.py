"""The checks before a start: what is wrong is raised, or said by ``kt doctor``."""

import sys

import pytest

from kohakuterrarium import validate
from kohakuterrarium.cli.doctor import doctor
from kohakuterrarium.cli.doctor.doctor import doctor_cli
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.errors import (
    ConfigError,
    ConfigNotFoundError,
    ExternalBackendBindingError,
    LLMNotConfiguredError,
    PackageNotInstalledError,
)
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.profiles.resolve import set_default_model
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.unit._fakes.package_backend import (
    PROVIDER_SOURCE,
    echo_backend,
    install_backend_package,
    HARNESS_SOURCE,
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


@pytest.fixture
def echo(kt_home):
    """Install the backend ``echo`` with one model; ``fails`` is what its check raises."""

    def install(fails: str = "") -> str:
        source = PROVIDER_SOURCE
        if fails:
            source = source.replace(
                'return "echo ready"', f"raise RuntimeError({fails!r})"
            )
        install_backend_package(
            kt_home,
            "p",
            [echo_backend(credentials="external")],
            source=source,
            presets=[{"name": "echo-m", "provider": "echo", "model": "m"}],
        )
        return "echo/echo-m"

    return install


class TestValidateConfig:
    def test_valid_folder_returns_config(self, tmp_path):
        assert validate.config(_write_creature(tmp_path)).name == "vtest"

    def test_what_is_not_there_raises(self, kt_home, tmp_path):
        with pytest.raises(ConfigNotFoundError):
            validate.config(tmp_path / "ghost")
        with pytest.raises(PackageNotInstalledError):
            validate.config("@ghost/creatures/x")
        config = _write_creature(tmp_path) / "config.yaml"
        config.write_text("name: x\nbase_config: creatures/ghost\n", encoding="utf-8")
        with pytest.raises(ConfigNotFoundError, match="base_config"):
            validate.config(tmp_path)


class TestValidateLLM:
    @pytest.mark.parametrize(
        "selector, reason",
        [("ghost/selector", "ghost"), ("ghost", "ghost"), (None, "kt setup")],
    )
    def test_a_model_nobody_set_up_raises(self, kt_home, selector, reason):
        with pytest.raises(LLMNotConfiguredError, match=reason):
            validate.llm(selector)

    async def test_a_model_is_named_and_answers(self, echo):
        assert validate.llm(echo()) == "echo/echo-m"
        assert "pong" in await validate.ping(ScriptedLLM(["pong"]))


class TestValidateCreature:
    def test_dry_run_build_reports(self, tmp_path):
        report = validate.creature(
            _write_creature(tmp_path), llm_binding=ScriptedLLM(["x"])
        )
        assert (report.name, report.warnings) == ("vtest", [])
        assert "bash" in report.tools
        assert report.config_path == str(tmp_path.resolve())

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
        config = _write_creature(tmp_path) / "config.yaml"
        text = config.read_text(encoding="utf-8").replace("bash", "definitely_no_tool")
        config.write_text(text, encoding="utf-8")
        with pytest.raises(ConfigError, match="Unknown built-in tool"):
            validate.creature(tmp_path, llm_binding=ScriptedLLM(["x"]))


class TestDoctorCli:
    def test_a_sound_setup_and_what_its_creature_does_not_use(
        self, echo, tmp_path, capsys
    ):
        creature = tmp_path / "agent"
        creature.mkdir()
        with (_write_creature(creature) / "config.yaml").open("a") as f:
            f.write("subagents:\n  - {name: critic, max_turn: 3}\n")
        code, out = doctor_cli(str(creature), llm=echo()), capsys.readouterr().out
        assert code == 0, out
        assert "backend status (echo)" in out and "echo ready" in out
        assert "vtest" in out and "All checks passed." in out
        assert " ! Sub-agent 'critic' sets `max_turn`" in out
        assert "did you mean `max_turns`?" in out

    def test_a_new_installation_lacks_a_model_and_nothing_is_broken(
        self, kt_home, capsys
    ):
        code, out = doctor_cli(), capsys.readouterr().out
        assert code == 0 and "✗" not in out, out
        assert "kt setup" in out and "All checks passed." not in out
        # A model that was chosen and is not there is a fault.
        assert doctor_cli(llm="gone/model") == 1
        set_default_model("gone/model")
        assert doctor_cli() == 1

    def test_a_backend_that_is_not_ready_fails_it(self, echo, capsys):
        code, out = doctor_cli(llm=echo("Not logged in")), capsys.readouterr().out
        assert code == 1 and "FAILED" in out and "Not logged in" in out

    def test_a_compiled_package_that_does_not_load_is_named(
        self, echo, tmp_path, monkeypatch, capsys
    ):
        broken = "from nowhere_at_all import missing\n"
        (tmp_path / "kt_broken_native.py").write_text(broken, encoding="utf-8")
        monkeypatch.syspath_prepend(str(tmp_path))
        model = echo()
        for names, code in (
            (("kt_not_installed", "kt_broken_native", "json"), 1),
            (("kt_not_installed", "json"), 0),
        ):
            monkeypatch.setattr(doctor, "COMPILED_PACKAGES", names)
            assert doctor_cli(llm=model) == code
            out = capsys.readouterr().out
            assert ("kt_broken_native: No module" in out) is bool(code)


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

    async def test_its_creature_is_asked_one_question(self, kt_home, tmp_path):
        source = f"""{HARNESS_SOURCE}
class Silent(ScriptedExternalCreature):
    default_turns = [[("end", "error", "This account is not eligible")]]
"""
        install_harness_package(kt_home)
        named = {"package": "silent-pkg", "name": "silent", "creature_class": "Silent"}
        install_harness_package(kt_home, source=source, **named)
        for name, backend in (("a", "fakeh"), ("b", "silent")):
            folder = tmp_path / name
            folder.mkdir()
            text = f"name: x\nsystem_prompt: hi\nllm: {backend}/h-1\n"
            (folder / "config.yaml").write_text(text, encoding="utf-8")
        assert "ok" in await validate.creature_answers(str(tmp_path / "a"))
        with pytest.raises(validate.CreatureSilentError) as silent:
            await validate.creature_answers(str(tmp_path / "b"))
        assert silent.value.said == "This account is not eligible"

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


@pytest.mark.parametrize(
    ("path", "files", "told"),
    [
        ("notes", ["memory/a.md"], True),
        ("notes", ["memory/a.md", "notes/b.md"], False),
        ("notes", [], False),
        ("./memory", ["memory/a.md"], False),
    ],
)
async def test_notes_that_a_setting_leaves_behind_are_told_once(
    tmp_path, path, files, told
):
    folder = _write_creature(tmp_path)
    with (folder / "config.yaml").open("a", encoding="utf-8") as config:
        config.write(f"memory: {{path: {path}}}\n")
        config.write("subagents: [{name: memory_read}, {name: memory_write}]\n")
    for file in files:
        (folder / file).parent.mkdir()
        (folder / file).write_text("x", encoding="utf-8")
    checked = validate.creature(folder, llm_binding=ScriptedLLM([])).warnings
    agent = await Agent.build(folder, llm=ScriptedLLM([]), io="headless")
    for notes in (checked, agent.config_notes):
        about = [note for note in notes if "`memory.path`" in note]
        assert len(about) == told
        assert all(str(folder / "memory") in note for note in about)
