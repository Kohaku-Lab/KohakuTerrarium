"""``docs/en/reference/python.md`` names only what the package has.

Every name, parameter, field and base class below stands in the reference: change
the reference and these tables together.
"""

import dataclasses
import importlib
import inspect
import re
from pathlib import Path

import pytest

DOC = Path(__file__).resolve().parents[2] / "docs" / "en" / "reference" / "python.md"

# What each module offers.
SYMBOLS = {
    "kohakuterrarium": """
        Agent Terrarium Creature Studio tool FunctionTool SessionReader SessionStore
        TurnResult TextChunk Activity TurnEnded EngineEvent EventKind EventFilter
        ConnectionResult DisconnectionResult errors validate
        Agent.build Agent.from_path Agent.run Agent.run_stream Agent.run_forever
        Agent.start Agent.stop Agent.interrupt Agent.inject_input Agent.add_tool
        Agent.add_plugin Agent.add_subagent Agent.remove_subagent
        Agent.refresh_system_prompt Agent.switch_model Agent.llm_identifier
        Agent.attach_session_store Agent.set_output_handler
        Terrarium.from_recipe Terrarium.resume Terrarium.with_creature
        Terrarium.adopt_session Terrarium.add_creature Terrarium.remove_creature
        Terrarium.get_creature Terrarium.list_creatures Terrarium.add_channel
        Terrarium.remove_channel Terrarium.connect Terrarium.disconnect
        Terrarium.environment Terrarium.channel Terrarium.get_graph
        Terrarium.list_graphs Terrarium.apply_recipe Terrarium.attach_session
        Terrarium.assign_root Terrarium.start Terrarium.stop Terrarium.stop_graph
        Terrarium.shutdown Terrarium.subscribe Terrarium.status Terrarium.wire_output
        Terrarium.unwire_output Terrarium.list_output_wiring Terrarium.wire_output_sink
        Terrarium.unwire_output_sink
        Creature.run Creature.run_stream Creature.attach Creature.chat
        Creature.inject_input Creature.start Creature.stop Creature.status
        Creature.get_status Creature.get_log_entries Creature.get_log_text
        SessionReader.events SessionReader.conversation SessionReader.channel_messages
        SessionReader.turns SessionReader.search SessionReader.index SessionReader.close
        SessionReader.meta SessionReader.agents
        SessionStore.open_readonly SessionStore.close
    """,
    "kohakuterrarium.errors": """
        KTError ConfigError ConfigNotFoundError PackageError PackageRefError
        PackageNotInstalledError PackagePathNotFoundError LLMError LLMNotConfiguredError
        SessionError SessionNotResumableError SessionNotFoundError TurnError
        TurnTimeoutError AgentNotRunningError NotFoundError InvalidRequestError
        ConflictError MCPError MCPConfigError MCPConnectionError MCPCommandNotFoundError
        MCPTimeoutError FlowStoppedError NotDoneError
    """,
    "kohakuterrarium.core.turn": """
        AgentEventStream
        TurnResult.ok
    """,
    "kohakuterrarium.session.readonly.reader": "SessionReader TurnView",
    "kohakuterrarium.packages": """
        ensure install_package install_package_spec update_package uninstall_package
        list_packages get_package_modules packages_dir get_package_root
        find_package_root_for_path is_package_ref resolve_package_path resolve_any_path
        resolve_package_tool resolve_package_io resolve_package_trigger
        resolve_package_command resolve_package_user_command resolve_package_prompt
        resolve_package_skills get_package_framework_hints PackageError PackageRefError
        PackageNotInstalledError PackagePathNotFoundError
    """,
    "kohakuterrarium.compose": """
        agent factory AgentRunnable AgentFactory BaseRunnable Runnable Pure pure
        Sequence Product Fallback FailsWhen Retry Router PipelineIterator step
        ResidentStep Each Until First first Within StepEvent FlowEnded
        CreatureStep.returns
        Trace.usage
        StepRecord.usage
        BaseRunnable.each BaseRunnable.until BaseRunnable.within BaseRunnable.trace
        BaseRunnable.stream BaseRunnable.retry BaseRunnable.iterate BaseRunnable.map
        BaseRunnable.contramap BaseRunnable.fails_when
    """,
    "kohakuterrarium.validate": "config terrarium_config llm creature package ping ValidationReport",
    "kohakuterrarium.testing.llm": "ScriptedLLM ScriptEntry",
    "kohakuterrarium.testing.output": "OutputRecorder",
    "kohakuterrarium.testing.events": "EventRecorder",
    "kohakuterrarium.testing.agent": "TestAgentBuilder",
    "kohakuterrarium.browser": """
        BrowserSession BrowserOptions BrowserResult PageRead Reach read_page
        BROWSER_SERVICE
        BrowserAccess browser_access agent_session BrowserError BrowserUnavailableError
        BrowserLaunchError BrowserClosedError BrowserTimeoutError BrowserStateLostError
        NavigationBlockedError NavigationError PageNavigatingError
        BrowserSession.read_page BrowserSession.close
        BrowserOptions.from_mapping
        BrowserAccess.prepare
    """,
}

# Callables with the parameters the reference names.
PARAMETERS = {
    "kohakuterrarium.browser": """
        BrowserSession: options downloads_dir driver external_check
        BrowserSession.read_page: url max_chars
        read_page: url options external_check max_chars driver
        BrowserAccess.prepare: context
        browser_access: context
        agent_session: context
    """,
    "kohakuterrarium": """
        Agent.build: config llm pwd io strict tools plugins subagents outputs
            user_commands input_module output_module session environment
        Agent.from_path: config_path input_module output_module session environment
            llm pwd strict tools plugins
        Agent.run: content timeout source raise_on_error
        Agent.run_stream: content timeout source
        Agent.inject_input: content source
        Agent.add_tool: tool
        Agent.add_plugin: plugin enabled
        Agent.add_subagent: config
        Terrarium: pwd session_dir
        Terrarium.add_creature: config graph creature_id llm pwd start is_privileged
            parent_creature_id io strict session name tools plugins
        Terrarium.from_recipe: recipe pwd
        Terrarium.resume: store pwd llm
        Terrarium.adopt_session: store pwd llm
        Terrarium.with_creature: config pwd
        Terrarium.apply_recipe: recipe graph pwd llm strict session creature_builder
        Terrarium.connect: sender receiver channel
        Terrarium.disconnect: sender receiver channel
        Terrarium.add_channel: graph name description
        Terrarium.remove_channel: graph name
        Terrarium.environment: graph
        Terrarium.channel: graph name
        Terrarium.subscribe: filter
        Terrarium.attach_session: graph store
        Terrarium.assign_root: creature report_channel
        Terrarium.status: creature
        SessionReader: path
        SessionReader.events: agent
        SessionReader.conversation: agent
        SessionReader.channel_messages: channel
        SessionReader.turns: agent
        SessionReader.search: query mode k agent
        SessionStore.close: update_status
        tool: fn name description execution_mode
    """,
    "kohakuterrarium.packages": """
        ensure: spec deps
        install_package: source editable name_override ref deps
        install_package_spec: spec editable name_override deps
        update_package: name deps
        uninstall_package: name
    """,
    "kohakuterrarium.compose": """
        agent: config engine pwd llm
        factory: config engine pwd llm
        BaseRunnable.retry: max_attempts backoff max_backoff
        CreatureStep.returns: kind tries
        BaseRunnable.each: limit
        BaseRunnable.until: done limit
        BaseRunnable.within: seconds
    """,
    "kohakuterrarium.validate": """
        config: path
        terrarium_config: path
        llm: selector
        creature: path llm_binding
        package: path
        ping: selector_or_provider timeout
    """,
}

# Dataclasses with the fields the reference names.
FIELDS = {
    "kohakuterrarium.browser": "PageRead: url status title html text html_truncated text_truncated",
    "kohakuterrarium": """
        TurnResult: status text error tool_calls activities usage duration_s
        TextChunk: text
        Activity: kind detail metadata
        TurnEnded: result
        EngineEvent: kind creature_id graph_id channel payload ts
        EventFilter: kinds creature_ids graph_ids channels
        ConnectionResult: channel trigger_id delta_kind graph_id
        DisconnectionResult: channels delta_kind
    """,
    "kohakuterrarium.session.readonly.reader": "TurnView: index user_text assistant_text tool_calls source ts",
    "kohakuterrarium.validate": "ValidationReport: name config_path model_identifier tools plugins subagents",
    "kohakuterrarium.testing.llm": "ScriptEntry: response match delay_per_chunk chunk_size",
}

EVENT_KINDS = """
    CHANNEL_MESSAGE TOPOLOGY_CHANGED SESSION_KIND_CHANGED CREATURE_ADDED
    CREATURE_STARTED CREATURE_STOPPED OUTPUT_WIRE_ADDED OUTPUT_WIRE_REMOVED
    PARENT_LINK_CHANGED
"""

# Errors that are also the built-in exception a caller may already catch.
ERROR_BASES = {
    "errors.ConfigError": ValueError,
    "errors.ConfigNotFoundError": FileNotFoundError,
    "errors.PackageRefError": ValueError,
    "errors.PackageNotInstalledError": FileNotFoundError,
    "errors.PackagePathNotFoundError": FileNotFoundError,
    "errors.LLMNotConfiguredError": ValueError,
    "errors.SessionNotResumableError": ValueError,
    "errors.SessionNotFoundError": FileNotFoundError,
    "errors.TurnTimeoutError": TimeoutError,
    "errors.AgentNotRunningError": RuntimeError,
    "errors.NotFoundError": KeyError,
    "errors.InvalidRequestError": ValueError,
    "browser.BrowserTimeoutError": TimeoutError,
    "browser.NavigationBlockedError": PermissionError,
}


def _find(module: str, path: str):
    found = importlib.import_module(module)
    for part in path.split("."):
        found = getattr(found, part)
    return found


def _named(table: dict[str, str]):
    """Each ``module``, ``name`` and the words after its colon."""
    for module, text in table.items():
        for line in re.sub(r"\n {12}", " ", text).strip().splitlines():
            name, _, words = line.strip().partition(": ")
            yield module, name, words.split()


def test_every_name_of_the_reference_exists_and_stands_in_it():
    page = DOC.read_text(encoding="utf-8")
    wrong = []
    for module, text in SYMBOLS.items():
        for name in text.split():
            try:
                _find(module, name)
            except AttributeError as error:
                wrong.append(f"{module}: {error}")
            if name.split(".")[-1] not in page:
                wrong.append(f"{module}: {name} is not in {DOC.name}")
    assert wrong == []


def test_every_parameter_of_the_reference_exists():
    wrong = [
        f"{module}: {name}({word})"
        for module, name, words in _named(PARAMETERS)
        for word in words
        if word not in inspect.signature(_find(module, name)).parameters
    ]
    assert wrong == []


def test_every_field_of_the_reference_exists():
    wrong = [
        f"{module}: {name}.{word}"
        for module, name, words in _named(FIELDS)
        for word in words
        if word not in {field.name for field in dataclasses.fields(_find(module, name))}
    ]
    assert wrong == []


def test_the_engine_tells_the_kinds_of_events_of_the_reference():
    kinds = set(_find("kohakuterrarium", "EventKind").__members__)
    assert set(EVENT_KINDS.split()) <= kinds
    # What a creature says and does is on its turn, not on the bus of the engine.
    assert not {"TEXT", "ACTIVITY", "ERROR", "SESSION_FORKED"} & kinds


@pytest.mark.parametrize(("name", "base"), ERROR_BASES.items(), ids=list(ERROR_BASES))
def test_an_error_is_caught_as_the_reference_says(name, base):
    module, _, name = name.partition(".")
    error = _find(f"kohakuterrarium.{module}", name)
    assert issubclass(error, base)
    assert issubclass(error, _find("kohakuterrarium.errors", "KTError"))


@pytest.mark.parametrize("module", ["browser", "packages"])
def test_the_names_a_package_offers_are_those_of_the_reference(module):
    offered = set(_find(f"kohakuterrarium.{module}", "__all__"))
    named = {n.split(".")[0] for n in SYMBOLS[f"kohakuterrarium.{module}"].split()}
    assert named <= offered
    if module == "browser":
        assert named == offered
        errors = [name for name in named if name.endswith("Error")]
        base = _find("kohakuterrarium.browser", "BrowserError")
        for name in errors:
            assert issubclass(_find("kohakuterrarium.browser", name), base)
