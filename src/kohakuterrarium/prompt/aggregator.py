"""Compose system prompts from tools, skills, plugins, and framework hints.

Every framework section carries an explicit gate. A block whose subject does not
exist in this runtime — call syntax for a native creature, graph prose for a solo
one — is not emitted at all, because an inapplicable block is worse than a
missing one: it teaches the model something false.

Framework-hint overrides may replace canonical blocks; an empty override omits
that block entirely.
"""

from collections.abc import Container, Iterable
from typing import Any

from kohakuterrarium.builtin_skills import get_all_subagent_docs, get_all_tool_docs
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.gate import (
    is_tool_visible,
    visible_subagent_names,
    visible_tool_names,
)
from kohakuterrarium.core.tools.schemas import tool_parameters
from kohakuterrarium.llm.tools.description import fitting, names_in
from kohakuterrarium.parsing.format import (
    BRACKET_FORMAT,
    XML_FORMAT,
    ToolCallFormat,
    format_tool_call_example,
)
from kohakuterrarium.prompt.framework_hints import (
    HINT_CALL_SYNTAX,
    HINT_EXECUTION_MODEL,
    HINT_OUTPUT_MODEL,
    HINT_UNTRUSTED_CONTENT,
    execution_model,
    get_framework_hint,
    is_default_hint,
    system_line,
    working_folder_line,
)
from kohakuterrarium.modules.plugin.base import PluginContext as RuntimePluginContext
from kohakuterrarium.modules.plugin.base import ToolVisibility
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.tool.doc_mode import (
    DOC_MODE_FULL,
    DEFAULT_DOC_MODE,
    resolve_doc_mode,
)
from kohakuterrarium.modules.tool.identity import takes_builtin_doc
from kohakuterrarium.prompt.presentation import build_presentation_section
from kohakuterrarium.prompt.sections import BASE, PLUGIN, Section, compose
from kohakuterrarium.prompt.template import render_template_safe
from kohakuterrarium.prompt.tool_contributions import tool_guidance_sections
from kohakuterrarium.prompt.tool_usage import below_heading, beside_schema
from kohakuterrarium.skills.index import (
    DEFAULT_SKILL_INDEX_BUDGET_BYTES,
    build_skill_index,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The part that names the tools a user turned off.
TURNED_OFF = "turned_off"

NAMED_OUTPUTS_SECTION_TEMPLATE = """
Available: {outputs_list}

---output example---
[/output_{first_output}]Hello![output_{first_output}/]
---end example---

If you want to send to {first_output}, wrap your message exactly like above.
Without the wrapper, nothing gets sent.
"""


def _get_tool_call_format(tool_format: str) -> ToolCallFormat:
    """Resolve a configured format name to its parser format."""
    match tool_format:
        case "xml":
            return XML_FORMAT
        case _:
            return BRACKET_FORMAT


def _build_tool_examples(
    registry: Registry | None,
    tool_format: str = "bracket",
    visibility: ToolVisibility | None = None,
) -> str:
    """Render representative visible functions in the configured syntax."""
    if not registry:
        return ""

    fmt = _get_tool_call_format(tool_format)
    examples: list[str] = []
    tool_names = set(visible_tool_names(registry, visibility))
    subagent_names = set(visible_subagent_names(registry, visibility))

    if "read" in tool_names:
        ex = format_tool_call_example(fmt, "read", {"path": "file.py"})
        examples.append(f"```\n{ex}\n```")
    elif "glob" in tool_names:
        ex = format_tool_call_example(fmt, "glob", {"pattern": "**/*.py"})
        examples.append(f"```\n{ex}\n```")

    if "bash" in tool_names:
        ex = format_tool_call_example(fmt, "bash", body="ls -la")
        examples.append(f"```\n{ex}\n```")

    if "write" in tool_names:
        ex = format_tool_call_example(fmt, "write", {"path": "out.txt"}, "content here")
        examples.append(f"```\n{ex}\n```")

    if subagent_names:
        first_sa = sorted(subagent_names)[0]
        ex = format_tool_call_example(fmt, first_sa, body="describe the task here")
        examples.append(f"```\n{ex}\n```")

    return "\n\n".join(examples)


def _build_call_syntax(
    registry: Registry | None,
    tool_format: str,
    overrides: dict[str, str] | None = None,
    visibility: ToolVisibility | None = None,
) -> str:
    """Render the call-syntax block for text tool-call formats.

    Examples are generated from the active format definition, so they cannot
    drift from what the parser actually accepts.
    """
    template = get_framework_hint(HINT_CALL_SYNTAX, overrides)
    if not template:
        return ""
    if not is_default_hint(HINT_CALL_SYNTAX, template):
        return template.strip()

    fmt = _get_tool_call_format(tool_format)
    examples = _build_tool_examples(
        registry, tool_format=tool_format, visibility=visibility
    )
    return template.format(
        format_example=format_tool_call_example(
            fmt, "function_name", {"arg": "value"}, "content here"
        ),
        examples=f"\nExamples:\n\n{examples}\n" if examples else "",
        info_example=format_tool_call_example(fmt, "info", body="tool_name"),
        jobs_example=format_tool_call_example(fmt, "jobs"),
        wait_example=format_tool_call_example(fmt, "wait", body="job_id"),
    ).strip()


def _has_background_tool(registry: Registry, tool_names: list[str]) -> bool:
    """Whether any named tool gets the ``run_in_background`` argument in its schema."""
    for name in tool_names:
        tool = registry.get_tool(name)
        if getattr(tool, "supports_background", False) and not getattr(
            tool, "is_provider_native", False
        ):
            return True
    return False


def names_folder(prompt: str, folder: str) -> bool:
    """Whether ``prompt`` spells out ``folder``; the root of a drive is in any path."""
    return len(folder) > 3 and (folder in prompt or folder.replace("\\", "/") in prompt)


def works_in_folder(registry: Registry | None, tool_names: Iterable[str]) -> bool:
    """Whether any named tool takes paths or runs commands."""
    tools = (registry.get_tool(name) for name in tool_names) if registry else ()
    return any(
        getattr(tool, "path_arguments", None) or getattr(tool, "runs_code", None)
        for tool in tools
    )


def _build_execution_model(
    registry: Registry | None,
    tool_format: str,
    overrides: dict[str, str] | None = None,
    visibility: ToolVisibility | None = None,
    background_jobs: bool = True,
) -> str:
    """Render the execution-model block from the parts whose subject is visible.

    The block exists only while a tool or sub-agent is visible. A custom
    override replaces the whole block verbatim under that same gate.
    ``background_jobs`` false leaves out everything about background work.
    """
    tool_names = visible_tool_names(registry, visibility)
    subagent_names = visible_subagent_names(registry, visibility)
    if not tool_names and not subagent_names:
        return ""
    template = get_framework_hint(HINT_EXECUTION_MODEL, overrides)
    if not template:
        return ""
    if not is_default_hint(HINT_EXECUTION_MODEL, template):
        return template.strip()
    return execution_model(
        tool_format,
        subagents=bool(subagent_names),
        background_tools=background_jobs and _has_background_tool(registry, tool_names),
        background_subagents=background_jobs,
    ).strip()


def _build_untrusted_content(overrides: dict[str, str] | None = None) -> str:
    """Render the untrusted-content block."""
    block = get_framework_hint(HINT_UNTRUSTED_CONTENT, overrides)
    return block.strip() if block else ""


def _build_turned_off_tools(registry: Registry) -> str:
    """Name the registered tools that are turned off; empty when none is."""
    names = [
        name for name in registry.list_tools() if not registry.is_tool_enabled(name)
    ]
    if not names:
        return ""
    listed = ", ".join(f"`{name}`" for name in names)
    return (
        "## Tools turned off\n\n"
        f"These tools are registered for you but turned off: {listed}. "
        "You cannot call them. When a task needs one, say which and ask the "
        "user to turn it on with `/module enable <name>`."
    )


def _build_tools_aside(registry: Registry) -> str:
    """Name the tools that a small context has no room for; empty when all fit."""
    aside = registry.tools_aside
    names = [*registry.list_tools(), *registry.list_subagents()]
    listed = ", ".join(f"`{name}`" for name in names if name in aside)
    if not listed:
        return ""
    return (
        "## More tools\n\n"
        f"You also have these; your tool list leaves them out to save room: {listed}. "
        "Call `info` with the name of one when a task needs it: that tells how it works "
        "and puts it into your list."
    )


def aggregate_system_prompt(
    base_prompt: str, registry: Registry | None = None, **options: Any
) -> str:
    """Build a complete system prompt; the options are those of :func:`prompt_sections`."""
    result = compose(prompt_sections(base_prompt, registry, **options))
    logger.debug("Aggregated system prompt", length=len(result))
    return result


def plugin_sections(
    plugins: PluginManager, context: RuntimePluginContext
) -> list[Section]:
    """What the plugins give with ``get_prompt_content`` now."""
    return [
        Section(f"{PLUGIN}{name}", text)
        for name, text in plugins.named_prompt_contributions(context)
    ]


def prompt_sections(
    base_prompt: str,
    registry: Registry | None = None,
    *,
    include_tools: bool = True,
    include_hints: bool = True,
    tool_doc_mode: str = DEFAULT_DOC_MODE,
    tool_format: str = "native",
    known_outputs: set[str] | None = None,
    extra_context: dict | None = None,
    framework_hint_overrides: dict[str, str] | None = None,
    skill_registry: Any | None = None,
    skill_index_budget_bytes: int = DEFAULT_SKILL_INDEX_BUDGET_BYTES,
    runtime_plugins: PluginManager | None = None,
    plugin_context: RuntimePluginContext | None = None,
    visibility: ToolVisibility | None = None,
    renderers: Container[str] | None = None,
    background_jobs: bool = True,
    working_folder: str = "",
    place: str = "",
    presentation: bool = True,
) -> list[Section]:
    """The parts of a complete system prompt in stable component order.

    Sections are gated: ``## Presenting your answer`` exists only when a plugin
    contributes a part, the inventory is skipped when the provider already
    carries it natively, the call-syntax block only exists for text formats,
    inline tool usage appears only for tools resolved to ``full``,
    ``## Tools turned off`` only while a registered tool is off, ``## More tools``
    only while a small context has no room for all of them, and the
    execution model keeps only the parts about visible sub-agents and
    background-capable tools, and the ``working_folder`` is told while a visible
    tool works in it and the base prompt does not name it, and ``place`` only for a
    creature whose tools work on another computer. Graph sections are owned
    by the terrarium layer and are not emitted here.
    ``visibility`` is the model-visible catalog; every section naming tools
    or sub-agents honours it.
    """
    parts: list[Section] = []

    context = extra_context or {}
    if registry and include_tools:
        context["tools"] = [
            {
                "name": name,
                "description": (
                    registry.get_tool_info(name).description
                    if registry.get_tool_info(name)
                    else ""
                ),
            }
            for name in visible_tool_names(registry, visibility)
        ]

    rendered_base = render_template_safe(base_prompt, **context)
    # A model hears of another working folder by itself, not through this part.
    anywhere = (
        rendered_base.replace(working_folder, "").replace(
            working_folder.replace("\\", "/"), ""
        )
        if names_folder(rendered_base, working_folder)
        else None
    )
    parts.append(Section(BASE, rendered_base, same_as=anywhere))

    if presentation:
        how = build_presentation_section(runtime_plugins, plugin_context)
        if how:
            parts.append(Section("presentation", how))

    # What holds for every call stands before the tools that rely on it.
    if include_hints:
        execution = _build_execution_model(
            registry,
            tool_format,
            overrides=framework_hint_overrides,
            visibility=visibility,
            background_jobs=background_jobs,
        )
        if execution:
            parts.append(Section("execution", execution))

        untrusted = _build_untrusted_content(framework_hint_overrides)
        if untrusted:
            parts.append(Section("untrusted", untrusted))

    is_native = tool_format == "native"

    if registry and include_tools and "{{ tools }}" not in base_prompt:
        # Native providers already receive name + description as schema; a
        # second copy in prose is pure duplication.
        if not is_native:
            parts += _build_tools_list(registry, visibility)

        parts += _build_inline_tool_docs(
            registry, tool_doc_mode, visibility, native=is_native
        )

    # Tool guidance follows inventory and obeys the same inclusion gate.
    if registry and include_tools:
        parts += tool_guidance_sections(
            registry, visible_tool_names(registry, visibility), renderers
        )
        turned_off = _build_turned_off_tools(registry)
        if turned_off:
            parts.append(Section(TURNED_OFF, turned_off))
        if aside := _build_tools_aside(registry):
            parts.append(Section("aside", aside))

    # Plugin guidance shares the tool-guidance position before execution hints.
    if runtime_plugins is not None and plugin_context is not None:
        parts += plugin_sections(runtime_plugins, plugin_context)

    # Shown while the ``skill`` tool is visible; the byte budget bounds its size.
    if skill_registry is not None and is_tool_visible("skill", visibility):
        skill_index = build_skill_index(
            skill_registry, budget_bytes=skill_index_budget_bytes
        )
        if skill_index:
            parts.append(Section("skills", skill_index))

    if include_hints:
        if not is_native:
            syntax = _build_call_syntax(
                registry,
                tool_format,
                overrides=framework_hint_overrides,
                visibility=visibility,
            )
            if syntax:
                parts.append(Section("syntax", syntax))

            output_hints = _build_output_hints(
                known_outputs, overrides=framework_hint_overrides
            )
            if output_hints:
                parts.append(Section("output", output_hints))

        if working_folder and works_in_folder(
            registry, visible_tool_names(registry, visibility)
        ):
            lines = []
            if not names_folder(rendered_base, working_folder):
                lines.append(working_folder_line(working_folder))
            # The part about another place names the system there.
            if not place:
                lines.append(system_line())
            if lines:
                parts.append(Section("folder", " ".join(lines), same_as=""))

    if place:
        parts.append(Section("place", place))

    return parts


def _build_output_hints(
    known_outputs: set[str] | None,
    *,
    overrides: dict[str, str] | None = None,
) -> str:
    """Build named-output guidance while honoring output-model overrides.

    Custom overrides are literal prose; an empty override suppresses the block.
    """
    template = get_framework_hint(HINT_OUTPUT_MODEL, overrides)
    if template is None or template == "":
        logger.debug("Output-model block suppressed (empty override)")
        return ""

    if not is_default_hint(HINT_OUTPUT_MODEL, template):
        return template.strip()

    if not known_outputs:
        return template.format(named_outputs_section="").strip()

    outputs_list = ", ".join(f"`{name}`" for name in sorted(known_outputs))
    first_output = sorted(known_outputs)[0]
    named_section = NAMED_OUTPUTS_SECTION_TEMPLATE.format(
        outputs_list=outputs_list,
        first_output=first_output,
    )
    return template.format(named_outputs_section=named_section).strip()


def _build_tools_list(
    registry: Registry, visibility: ToolVisibility | None = None
) -> list[Section]:
    """One part for each visible tool and sub-agent, with a concise description."""
    tool_names = visible_tool_names(registry, visibility)
    subagent_names = visible_subagent_names(registry, visibility)

    if not tool_names and not subagent_names:
        return []

    heading = "## Available Functions\n\n"
    there = names_in(registry.list_tools(), registry.list_subagents())
    there -= visibility.hidden_tools if visibility is not None else frozenset()
    parts: list[Section] = []
    for name in tool_names:
        info = registry.get_tool_info(name)
        description = fitting(info.description, there) if info else "No description"
        line = f"- `{name}`: {description}"
        group = f"{heading}**Tools:**\n"
        parts.append(Section(f"function:{name}", line, group=group, joint="\n"))

    for name in subagent_names:
        subagent = registry.get_subagent(name)
        desc = (
            getattr(subagent, "description", "Sub-agent") if subagent else "Sub-agent"
        )
        line = f"- `{name}`: {fitting(desc, there)}"
        group = f"{'' if tool_names else heading}**Sub-agents:**\n"
        parts.append(Section(f"function:{name}", line, group=group, joint="\n"))

    more = "Use the `info` tool for full documentation on any function."
    return [*parts, Section("functions", more)]


def _build_inline_tool_docs(
    registry: Registry,
    default_mode: str,
    visibility: ToolVisibility | None = None,
    *,
    native: bool = False,
) -> list[Section]:
    """Inline the usage tier for every function resolved to ``full``.

    Only the usage tier is inlined; reference material stays behind ``info`` in
    every mode, so ``full`` costs a bounded amount per tool. A ``native`` model has
    the schemas, so what they say is left out.
    """
    tool_names = [
        name
        for name in visible_tool_names(registry, visibility)
        if resolve_doc_mode(registry.get_tool(name), default_mode) == DOC_MODE_FULL
    ]
    subagent_names = (
        visible_subagent_names(registry, visibility)
        if default_mode == DOC_MODE_FULL
        else []
    )

    packaged = [n for n in tool_names if takes_builtin_doc(registry.get_tool(n))]
    tool_docs = get_all_tool_docs(packaged, tier="usage")
    docs: dict[str, str] = {}
    for name in tool_names:
        info = registry.get_tool_info(name)
        if doc := tool_docs.get(name):
            docs[name] = doc
        elif info and not native:
            docs[name] = f"### {name}\n{info.description}"

    subagent_docs = get_all_subagent_docs(subagent_names, tier="usage")
    for name in subagent_names:
        subagent = registry.get_subagent(name)
        desc = getattr(subagent, "description", "Sub-agent") if subagent else ""
        if doc := subagent_docs.get(name):
            docs[name] = doc
        elif not native:
            docs[name] = f"### {name}\n{desc or 'Sub-agent'}"
    if native:
        for name in tool_docs.keys() & docs.keys():
            # The provider translates such a tool; its schema is not sent.
            if not getattr(registry.get_tool(name), "is_provider_native", False):
                docs[name] = beside_schema(docs[name], tool_parameters(registry, name))

    heading = "## Function Documentation\n\n"
    return [
        Section(f"doc:{name}", below_heading(doc).strip(), group=heading)
        for name, doc in docs.items()
    ]
