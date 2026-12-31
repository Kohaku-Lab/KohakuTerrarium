"""Plugin manager — pre/post hook wrapping and callback dispatch.

Hooks run linearly by priority around the original method; callbacks and
runtime contribution refresh share the same applicability rules.
"""

import asyncio
import functools
import time
from collections.abc import Awaitable
from functools import partial
from typing import Any, Callable

from kohakuterrarium.errors import ComputerRefusedError, GuardFailedError
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
    PluginLockedError,
)
from kohakuterrarium.modules.plugin.dispatch import (
    call_method as _call_method,
    call_now as _call_now,
    checked as _checked,
    has_override as _has_override,
)
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn
from kohakuterrarium.modules.plugin.docs import PluginDocsMixin
from kohakuterrarium.modules.plugin.listing import SAID, place_in_lists
from kohakuterrarium.modules.plugin.manager.commands import (
    PluginCommandRefreshMixin,
)
from kohakuterrarium.modules.plugin.manager.guards import BrokenGuards
from kohakuterrarium.modules.plugin.repeats import REPEATED, copies_added, texts_of
from kohakuterrarium.modules.plugin.tool_visibility import (
    ToolVisibilityCollectorMixin,
)
from kohakuterrarium.packages.installed.other_version import for_other_version
from kohakuterrarium.utils.file.computer import GONE, NO_DRIVE
from kohakuterrarium.utils.wording.language import with_words
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.loop_steps import Part, Tell, in_steps, part, run_step

logger = get_logger(__name__)


class PluginManager(
    PluginCommandRefreshMixin, PluginDocsMixin, ToolVisibilityCollectorMixin
):
    """Manages plugin lifecycle, hook wrapping, and callback dispatch."""

    def __init__(self) -> None:
        self._plugins: list[BasePlugin] = []
        self._disabled: set[str] = set()
        self._needs_load: set[str] = set()
        self._load_context: PluginContext | None = None
        # Plugin name -> the context its ``on_load`` had.
        self._plugin_contexts: dict[str, PluginContext] = {}
        # The ids of plugins whose ``on_load`` ran and ``on_unload`` did not.
        self._loaded: set[int] = set()
        # Plugin id -> (plugin, tools): contribute_tools runs once per instance.
        self._contributed_tools: dict[int, tuple[BasePlugin, list[Any]]] = {}
        # Plugins on only by default: they stand down instead of failing a build.
        self._default_on: set[str] = set()
        self._off_by_hand: set[str] = set()
        # Timing remains optional so sessions without observers pay no callback cost.
        self._on_hook_timing: Callable[[str, str, float, bool], None] | None = None
        # Fired after an enable/disable that changes which plugins are active.
        self._on_selection_change: Callable[[], None] | None = None
        self._on_failure: Callable[..., None] | None = None
        # Hears what else the user has to know of a plugin from outside KT.
        self.tell_note: Tell | None = None
        # Asked before each request for a limit of a creature above this one.
        self.asks_above: Callable[[], Awaitable[StopTurn | None]] | None = None
        self._parts: dict[tuple[int, str], Part] = {}
        self._repeating: set[int] = set()
        # (plugin, hook) -> what it said, and which of them the observer knows.
        self._failures: dict[tuple[str, str], str] = {}
        self._told: set[tuple[str, str]] = set()
        self.guards = BrokenGuards()

    def set_failure_callback(self, cb: Callable[..., None] | None) -> None:
        """Attach an observer receiving plugin, hook and error, once for each hook.

        It hears at once of the hooks that failed before. A call that a guard could
        not check is told each time, with the name of the tool as a fourth value.
        """
        self._on_failure = cb
        self._tell_failures()

    def _tell_failures(self) -> None:
        for failed, said in list(self._failures.items()):
            if self._on_failure is not None and failed not in self._told:
                self._told.add(failed)
                self._on_failure(*failed, said)

    def note_failure(
        self, plugin: str, hook: str, said: str, unchecked: str | None = None
    ) -> None:
        """Tell the observer that ``hook`` of ``plugin`` failed, the first time only.

        ``unchecked`` is the tool whose call went on without its check; that is told
        every time.
        """
        if unchecked is not None and self._on_failure is not None:
            self._on_failure(plugin, hook, said, unchecked)
            return
        self._failures.setdefault((plugin, hook), said)
        self._tell_failures()

    def hook_failed(
        self,
        plugin: BasePlugin,
        hook: str,
        error: Exception,
        unchecked: str | None = None,
    ) -> None:
        """Log what a hook raised, the first time with its place, and tell the observer.

        Code for another KohakuTerrarium is told in a sentence, which names the place.
        """
        name = getattr(plugin, "name", "?")
        older = for_other_version(error)
        said = older or str(error) or type(error).__name__
        logger.warning(
            "Plugin hook failed",
            plugin_name=name,
            hook=hook,
            error=said,
            exc_info=None if older or (name, hook) in self._failures else error,
        )
        out_of_reach = isinstance(error, ComputerRefusedError) and (
            error.code in (GONE, NO_DRIVE)
        )
        if out_of_reach and unchecked is None:
            # Whoever saves the session already says that its file is out of reach.
            return
        self.note_failure(name, hook, said, unchecked)

    def _part(self, plugin: BasePlugin, hook: str) -> Part | None:
        """The hook as a part from outside KT; None for one of KT itself."""
        known = self._parts.get((id(plugin), hook))
        if known is not None and known.about is plugin:
            return known
        name = getattr(plugin, "name", "?")
        known = part(name, plugin, hook=hook, tell=self.tell_note)
        if known is not None and self.tell_note is not None:
            self._parts[(id(plugin), hook)] = known
        return known

    def set_hook_timing_callback(
        self, cb: Callable[[str, str, float, bool], None] | None
    ) -> None:
        """Attach an observer receiving hook name, plugin, duration, and block state."""
        self._on_hook_timing = cb

    def _emit_hook_timing(
        self, hook: str, plugin: BasePlugin, start: float, blocked: bool
    ) -> None:
        """Call the hook-timing observer if wired. Pure observability."""
        cb = self._on_hook_timing
        if cb is None:
            return
        duration_ms = (time.perf_counter() - start) * 1000.0
        try:
            cb(hook, getattr(plugin, "name", "?"), duration_ms, blocked)
        except Exception as e:  # pragma: no cover — defensive
            logger.warning(
                "plugin_hook_timing emit failed", error=str(e), exc_info=True
            )

    def __bool__(self) -> bool:
        return len(self._plugins) > 0

    def __len__(self) -> int:
        return len(self._plugins)

    def register(self, plugin: BasePlugin) -> None:
        if name := getattr(plugin, "name", ""):
            self.unregister(name)
        self._plugins.append(plugin)
        self._plugins.sort(key=lambda p: getattr(p, "priority", 50))
        if isinstance(plugin, BasePlugin):
            plugin.report_failure = partial(self.guards.report, plugin)
            self.guards.look_at(plugin)
        logger.info(
            "Plugin registered",
            plugin_name=getattr(plugin, "name", "?"),
            priority=getattr(plugin, "priority", 50),
        )

    def set_selection_change_callback(
        self, callback: Callable[[], None] | None
    ) -> None:
        """Call ``callback`` after every enable/disable that changes the active set."""
        self._on_selection_change = callback

    def _notify_selection_change(self) -> None:
        callback = self._on_selection_change
        if callback is None:
            return
        try:
            callback()
        except Exception:  # noqa: BLE001 - an observer must never break a toggle
            logger.warning("plugin selection callback failed", exc_info=True)

    def enable(self, name: str, *, by_hand: bool = True) -> bool:
        """Enable a plugin, rolling back state if host inventory refresh fails.

        ``by_hand`` is False where no user asked for it: a restored or an
        inherited selection.
        """
        self._set_default_on(name, False)
        self._off_by_hand.discard(name)
        if name in self._disabled:
            self._disabled.discard(name)
            self._needs_load.add(name)
            try:
                self._refresh_host_inventories()
            except Exception:
                self._disabled.add(name)
                self._needs_load.discard(name)
                self._restore_host_inventories()
                raise
            logger.info("Plugin enabled", plugin_name=name)
            plugin = self.get_plugin(name)
            if isinstance(plugin, BasePlugin):
                self.guards.look_at(plugin)
            self._told_by_hand(name, "turned_on_by_hand", by_hand)
            self._notify_selection_change()
            return True
        self._told_by_hand(name, "turned_on_by_hand", by_hand)
        return any(getattr(p, "name", "") == name for p in self._plugins)

    def _told_by_hand(self, name: str, hook: str, by_hand: bool) -> None:
        plugin = self.get_plugin(name)
        if by_hand and isinstance(plugin, BasePlugin):
            self.ask(plugin, hook)

    def disable(self, name: str, *, by_hand: bool = True) -> bool:
        """Disable a plugin; ``by_hand`` as in :meth:`enable`."""
        for p in self._plugins:
            if getattr(p, "name", "") == name:
                if self.ask(p, "refuses_disable"):
                    raise PluginLockedError(f"plugin {name!r} is locked")
                changed = name not in self._disabled
                self._disabled.add(name)
                try:
                    self._refresh_host_inventories()
                except Exception:
                    self._disabled.discard(name)
                    self._restore_host_inventories()
                    raise
                if by_hand:
                    self._off_by_hand.add(name)
                logger.info("Plugin disabled", plugin_name=name)
                self.guards.forget(name)
                self._told_by_hand(name, "turned_off_by_hand", by_hand)
                if changed:
                    self.ask(p, "on_disable")
                    self._notify_selection_change()
                return True
        return False

    def active(self, name: str) -> BasePlugin | None:
        """The enabled plugin ``name``, if there is one."""
        found = (p for p in self._active_plugins() if getattr(p, "name", "") == name)
        return next(found, None)

    def working_dir_pinned_by(self) -> str | None:
        """Name of an active plugin that forbids switching the working directory."""
        for plugin in self._active_plugins():
            if self.ask(plugin, "pins_working_dir"):
                return getattr(plugin, "name", "?")
        return None

    def is_enabled(self, name: str) -> bool:
        return name not in self._disabled and any(
            getattr(p, "name", "") == name for p in self._plugins
        )

    def list_plugins(self) -> list[dict[str, Any]]:
        return [self._listed(p) for p in self._plugins]

    def _listed(self, plugin: BasePlugin) -> dict[str, Any]:
        return {
            "name": getattr(plugin, "name", "?"),
            "priority": getattr(plugin, "priority", 50),
            "enabled": getattr(plugin, "name", "") not in self._disabled,
            "description": getattr(plugin, "description", ""),
            "description_i18n": getattr(plugin, "description_i18n", {}),
            **place_in_lists({key: getattr(plugin, key, None) for key in SAID}),
        }

    def not_for_buds(self) -> set[tuple[str, str]]:
        """The plugins and keys whose state a bud of the creature begins without."""
        return {
            (getattr(plugin, "name", ""), key)
            for plugin in self._plugins
            for key in getattr(plugin, "not_for_buds", ())
        }

    def fault_notes(self) -> set[str]:
        """The notes on the config that say what a guard says of itself."""
        return {getattr(one, "fault_note", "") for one in self._plugins} - {""}

    def get_plugin(self, name: str) -> "BasePlugin | None":
        """Return the registered plugin instance with this name, or None."""
        for p in self._plugins:
            if getattr(p, "name", "") == name:
                return p
        return None

    def list_plugins_with_options(self) -> list[dict[str, Any]]:
        """List plugins with option schemas and current values for runtime editors."""
        return [
            {
                **self._listed(p),
                "schema": with_words(
                    self.ask(p, "option_schema") or {},
                    getattr(p, "option_words", {}),
                ),
                "options": self.ask(p, "get_options") or {},
                "standing": self.ask(p, "standing") or "",
                "gaps": list(self.ask(p, "gaps") or ()),
            }
            for p in self._plugins
        ]

    def set_plugin_options(self, name: str, values: dict[str, Any]) -> dict[str, Any]:
        """Apply validated overrides and return the plugin's merged options."""
        plugin = self.get_plugin(name)
        if plugin is None:
            raise KeyError(name)
        return plugin.set_options(values or {})

    def _active_plugins(self) -> list[BasePlugin]:
        if not self._disabled:
            return list(self._plugins)
        return [
            p for p in self._plugins if getattr(p, "name", "") not in self._disabled
        ]

    def awake(self) -> list[str]:
        """The names of the enabled plugins that need the process to go on."""
        return [p.name for p in self._active_plugins() if self.ask(p, "keeps_awake")]

    def _applicable_plugins(
        self, context: PluginContext | None = None
    ) -> list[BasePlugin]:
        """The active plugins that apply to the creature as it is now."""
        context = context or self._load_context
        if context is None:
            return self._active_plugins()
        return [
            p
            for p in self._active_plugins()
            if self.ask(p, "should_apply", context, default=True)
        ]

    def ask(
        self, plugin: BasePlugin, hook: str, *args: Any, default: Any = None
    ) -> Any:
        """What a hook without ``await`` answers, or ``default`` when it fails."""
        if getattr(plugin, hook, None) is None:
            return default
        try:
            return run_step(self._part(plugin, hook), _call_now, plugin, hook, *args)
        except Exception as e:
            self.hook_failed(plugin, hook, e)
            return default

    def collect_runtime_services(
        self, context: Any, *, joining: bool | None = None
    ) -> dict[str, Any]:
        """Collect optional per-call services from active plugins.

        ``joining`` takes only those of plugins that do, or do not, join services.
        """
        services: dict[str, Any] = {}
        for plugin in self._applicable_plugins():
            if joining is not None and bool(plugin.joins_services) != joining:
                continue
            services.update(self.ask(plugin, "runtime_services", context) or {})
        return services

    def prompt_renderers(self) -> frozenset[str]:
        """Renderer ids the active plugins' prompt content depends on."""
        wanted: set[str] = set()
        for plugin in self._applicable_plugins():
            wanted |= set(getattr(plugin, "prompt_renderers", ()) or ())
        return frozenset(wanted)

    def collect_prompt_contributions(self, context: PluginContext) -> list[str]:
        """Collect runtime prompt prose in plugin priority order."""
        return [text for _, text in self.named_prompt_contributions(context)]

    def named_prompt_contributions(
        self, context: PluginContext
    ) -> list[tuple[str, str]]:
        """Runtime prompt prose beside the name of its plugin, in priority order."""
        found: list[tuple[str, str]] = []
        for name, given in self._collect_text("get_prompt_content", context):
            parts = given if isinstance(given, dict) else {"": given}
            found += [
                (f"{name}:{part}" if part else name, text)
                for part, text in parts.items()
                if text
            ]
        return found

    def collect_presentation_contributions(self, context: PluginContext) -> list[str]:
        """Collect ``## Presenting your answer`` parts in plugin priority order."""
        return [
            text for _, text in self._collect_text("presentation_contribution", context)
        ]

    def _collect_text(self, hook: str, context: PluginContext) -> list[tuple[str, Any]]:
        out: list[tuple[str, Any]] = []
        for plugin in self._applicable_plugins():
            name = getattr(plugin, "name", "?")
            if content := self.ask(plugin, hook, context.scoped(name)):
                out.append((name, content))
        return out

    def collect_commands(self) -> list[tuple[BasePlugin, dict[str, Any]]]:
        """Collect command contributions while isolating individual plugin failures."""
        out: list[tuple[BasePlugin, dict[str, Any]]] = []
        for plugin in self._applicable_plugins():
            if contributed := self.ask(plugin, "contribute_commands"):
                out.append((plugin, contributed))
        return out

    def collect_termination_checkers(
        self,
    ) -> list[tuple[str, Callable[[Any], Any]]]:
        """Collect named termination checkers for per-turn evaluation."""
        checkers: list[tuple[str, Callable[[Any], Any]]] = []
        for plugin in self._applicable_plugins():
            fn = self.ask(plugin, "contribute_termination_check")
            if fn is not None:
                checkers.append((getattr(plugin, "name", "?"), fn))
        return checkers

    async def load_all(self, context: PluginContext, *, strict: bool = False) -> None:
        """Call on_load for enabled plugins only."""
        self._loaded.clear()
        self._needs_load.clear()
        self._load_context = context
        self._plugin_contexts.clear()
        for plugin in self._active_plugins():
            await self._load(plugin, strict)
        self.guards.watch()

    async def _load(self, plugin: BasePlugin, strict: bool = False) -> None:
        name = getattr(plugin, "name", "unnamed")
        context = self._plugin_contexts[name] = self._load_context.scoped(name)
        self._loaded.add(id(plugin))
        try:
            await self._run(plugin, "on_load", context=context)
        except Exception as e:
            if strict:
                raise
            self.hook_failed(plugin, "on_load", e)

    def set_agent_name(self, name: str) -> None:
        """Change the name loaded plugins know their creature by."""
        for context in (self._load_context, *self._plugin_contexts.values()):
            if context is not None:
                context.agent_name = name

    async def load_pending(self, *added: str) -> None:
        """Call on_load for plugins that were enabled at runtime, and those ``added``."""
        self._needs_load.update(added)
        if self._load_context is None:
            return
        for plugin in list(self._plugins):
            name = getattr(plugin, "name", "")
            if name in self._needs_load:
                self._needs_load.discard(name)
                await self._load(plugin)
        self._needs_load.clear()

    async def unload_all(self, *, strict: bool = False) -> None:
        """Unload the plugins that were loaded or turned on, in reverse order.

        One whose cleanup failed is tried again by the next call. Strict mode
        attempts every cleanup, then raises the first failure, a cancellation too.
        """
        errors = []
        self.guards.leave()
        for plugin in reversed(self._plugins):
            pending = getattr(plugin, "name", "") in self._needs_load
            if id(plugin) not in self._loaded and not pending:
                continue
            try:
                await self._run(plugin, "on_unload")
            except (Exception, asyncio.CancelledError) as e:
                if isinstance(e, asyncio.CancelledError) and not strict:
                    raise
                errors.append(e)
                if isinstance(e, Exception):
                    self.hook_failed(plugin, "on_unload", e)
            else:
                self._loaded.discard(id(plugin))
        if strict and errors:
            raise errors[0]

    # ── hooks around the work ────────────────────────────────────────

    def hooked(self, hook: str) -> list[BasePlugin]:
        """The plugins that ``hook`` runs in now, in their order."""
        return [p for p in self._applicable_plugins() if _has_override(p, hook)]

    async def _run(self, plugin: BasePlugin, hook: str, *args: Any, **kw: Any) -> Any:
        of = self._part(plugin, hook)
        return await in_steps(of, _call_method, plugin, hook, *args, **kw)

    async def _answer(
        self, plugin: BasePlugin, hook: str, *args: Any, **kwargs: Any
    ) -> Any:
        return _checked(hook, await self._run(plugin, hook, *args, **kwargs))

    async def call(
        self,
        plugin: BasePlugin,
        hook: str,
        /,
        *args: Any,
        may_block: bool = False,
        **kwargs: Any,
    ) -> Any:
        """What one hook answers, ``None`` when it fails.

        With ``may_block`` its ``PluginBlockError`` goes on to the caller, and so does
        the one that refuses a call its guard could not check.
        """
        start = time.perf_counter()
        blocked = False
        guard = hook == "pre_tool_execute" and plugin.guards_calls
        check = partial(self._answer, plugin, hook, *args, **kwargs)
        try:
            answer = await check()
            if guard:
                self.guards.worked(plugin, kwargs.get("tool_name", ""))
            return answer
        except Exception as e:
            if may_block and isinstance(e, PluginBlockError):
                blocked = True
                if guard and not isinstance(e, GuardFailedError):
                    self.guards.worked(plugin, kwargs.get("tool_name", ""))
                raise
            if may_block and guard and plugin.refuses_unchecked:
                blocked = True
                tool_name = kwargs.get("tool_name", "")
                raise self.guards.report(plugin, e, tool_name, check) from e
            self.hook_failed(
                plugin, hook, e, kwargs.get("tool_name", "") if guard else None
            )
            return None
        finally:
            self._emit_hook_timing(hook, plugin, start, blocked)

    async def _change(
        self,
        plugins: list[BasePlugin],
        hook: str,
        value: Any,
        kwargs: dict[str, Any],
        may_block: bool = False,
    ) -> Any:
        """``value`` after ``hook`` of each of ``plugins`` had it."""
        for plugin in plugins:
            changed = await self.call(
                plugin, hook, value, may_block=may_block, **kwargs
            )
            value = value if changed is None else changed
        return value

    def wrap_method(
        self,
        pre_hook: str,
        post_hook: str,
        original: Callable,
        *,
        input_kwarg: str = "",
        extra_kwargs: dict[str, Any] | None = None,
    ) -> Callable:
        """Wrap a method with linear transforming pre-hooks and post-hooks."""
        if not any(
            _has_override(p, hook)
            for p in self._plugins
            for hook in (pre_hook, post_hook)
        ):
            return original
        injected = extra_kwargs or {}

        @functools.wraps(original)
        async def wrapper(first_arg, *args, **kwargs):
            hook_kw = {**kwargs, **injected}
            # Whoever saw the call start sees how it ended.
            before, after = self.hooked(pre_hook), self.hooked(post_hook)
            first_arg = await self._change(
                before, pre_hook, first_arg, hook_kw, may_block=True
            )
            result = await original(first_arg, *args, **kwargs)
            if input_kwarg:
                hook_kw[input_kwarg] = first_arg
            return await self._change(after, post_hook, result, hook_kw)

        return wrapper

    async def run_pre_hooks(self, hook_name: str, value: Any, **kwargs: Any) -> Any:
        """Run transforming pre-hooks where method wrapping cannot apply."""
        counts = hook_name == "pre_llm_call"
        before = texts_of(value) if counts else []
        for plugin in self.hooked(hook_name):
            value = await self._change(
                [plugin], hook_name, value, kwargs, may_block=True
            )
            if not counts:
                continue
            after = texts_of(value)
            if copies_added(before, after) >= REPEATED:
                self.repeats_itself(plugin)
            before = after
        return value

    def repeats_itself(self, plugin: BasePlugin) -> None:
        """Tell the user, once, that ``plugin`` gives the model one text over and over."""
        if id(plugin) in self._repeating or self.tell_note is None:
            return
        if part(plugin.name, plugin) is not None:
            self._repeating.add(id(plugin))
            self.tell_note({"kind": "text_repeated", "part": plugin.name}, plugin)

    async def rewrite_answer(
        self, messages: list[dict], answer: str, usage: dict, model: str
    ) -> tuple[str, list[str]]:
        """The answer of the model after ``post_llm_call``, and who changed it."""
        changed_by: list[str] = []
        for plugin in self.hooked("post_llm_call"):
            rewritten = await self.call(
                plugin, "post_llm_call", messages, answer, usage, model=model
            )
            if rewritten is not None and rewritten != answer:
                answer = rewritten
                changed_by.append(getattr(plugin, "name", "?"))
        return answer, changed_by

    async def notify(self, callback_name: str, **kwargs: Any) -> None:
        """Fire a callback on all active plugins."""
        for plugin in self.hooked(callback_name):
            await self.call(plugin, callback_name, **kwargs)

    async def call_ended(self, call: CallEnd) -> StopTurn | None:
        """Tell every plugin about a finished call; the first stop counts."""
        return await self._first_stop("on_call_end", call)

    async def before_request(self) -> StopTurn | None:
        """Ask every plugin whether the model may be asked; the first stop counts.

        A limit above the creature comes before its own.
        """
        own = await self._first_stop("on_request")
        above = await self.asks_above() if self.asks_above is not None else None
        return above or own

    def money_limit(self) -> dict[str, float] | None:
        """The lowest limit that covers what the creature spawns, None without one."""
        answers = (self.ask(p, "money_limit") for p in self._applicable_plugins())
        return min(filter(None, answers), key=lambda one: one["hard"], default=None)

    def allow_more(self) -> bool:
        """Have the plugins raise a limit that ended a turn; whether one did."""
        plugins = [p for p in self._applicable_plugins() if self.ask(p, "allow_more")]
        return bool(plugins)

    async def _first_stop(self, hook: str, *args: Any) -> StopTurn | None:
        stop: StopTurn | None = None
        for plugin in self.hooked(hook):
            answer = await self.call(plugin, hook, *args)
            if stop is None and isinstance(answer, StopTurn):
                stop = answer
        return stop

    async def should_proceed(self, callback_name: str, **kwargs: Any) -> bool:
        """Return false when any applicable plugin explicitly vetoes an action."""
        vetoed = [
            getattr(plugin, "name", "?")
            for plugin in self.hooked(callback_name)
            if await self.call(plugin, callback_name, **kwargs) is False
        ]
        if vetoed:
            logger.info("Plugin vetoed action", callback=callback_name, plugins=vetoed)
        return not vetoed
