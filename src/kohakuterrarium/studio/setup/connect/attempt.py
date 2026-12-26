"""One attempt to connect a model, told as a stream of events."""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import ExitStack
from dataclasses import replace
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.discovery.cache import invalidate_discovery
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.sign_in.browser import SECONDS as PAGE_SECONDS
from kohakuterrarium.llm.codex.sign_in.flow import oauth_login
from kohakuterrarium.llm.discovery.discovery import ModelDiscoveryError, discover_models
from kohakuterrarium.llm.grok.auth import GrokTokens
from kohakuterrarium.llm.endpoint import is_local_endpoint
from kohakuterrarium.llm.profiles import companies as providers, login_consent
from kohakuterrarium.llm.profiles.api_keys import save_api_key, stored_key, trial_key
from kohakuterrarium.llm.profiles.resolve import adopt_model, model_trial
from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.studio.setup import approvals, readiness, state
from kohakuterrarium.studio.setup.connect import address, check, openrouter
from kohakuterrarium.studio.setup.connect.locate import locate
from kohakuterrarium.studio.setup.known_programs import PROGRAMS
from kohakuterrarium.studio.setup.programs import (
    check_program,
    install,
    installed,
    program_problem,
    runs_itself,
)
from kohakuterrarium.studio.setup.connect.request import (
    APIS,
    KINDS,
    ConnectRequest,
    Target,
)
from kohakuterrarium.studio.setup.detect.environment import key_variables
from kohakuterrarium.studio.setup.problems import (
    Problem,
    SetupProblem,
    action,
    explain,
    problem,
)
from kohakuterrarium.studio.setup.texts import message
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Event = dict[str, Any]


class Attempt:
    """Checks one choice and saves it once the model has answered.

    A failed or cancelled attempt stores nothing, except a sign-in the user
    completed, which stays valid for the next attempt.
    """

    def __init__(self, request: ConnectRequest, lang: str = "en") -> None:
        if request.kind not in KINDS:
            raise InvalidRequestError(f"Unknown way to connect: {request.kind}")
        if request.api and request.api not in APIS:
            raise InvalidRequestError(f"Unknown kind of API: {request.api}")
        self._request = request
        self._lang = lang
        self._events: asyncio.Queue[Event | None] = asyncio.Queue()
        self._code: asyncio.Future[str] | None = None

    def paste_code(self, code: str) -> None:
        """Hand over the code a sign-in page showed."""
        if self._code is None or self._code.done():
            raise InvalidRequestError("No sign-in is waiting for a code")
        self._code.set_result(code)

    async def events(self) -> AsyncIterator[Event]:
        """Run the attempt; closing the iterator cancels it.

        Each event has a ``type``: ``notice``, ``check``, ``sign_in``,
        ``models``, ``note``, ``problem`` or ``done``. The last three but
        ``note`` end the stream, and so does ``models``.
        """
        task = asyncio.create_task(self._run())
        try:
            while (event := await self._events.get()) is not None:
                yield event
            await task
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _run(self) -> None:
        try:
            await self._connect()
        except SetupProblem as failed:
            self._emit("problem", problem=failed.problem.view(self._lang))
        except asyncio.CancelledError:
            raise
        except Exception as error:
            logger.warning("Setup attempt failed", error_type=type(error).__name__)
            found = explain(
                error,
                provider=self._request.provider or self._request.kind,
                base_url=self._request.base_url,
                secrets=(self._request.key,),
            )
            self._emit("problem", problem=found.view(self._lang))
        finally:
            self._events.put_nowait(None)

    async def _connect(self) -> None:
        if self._request.kind == "program":
            await self._connect_program()
            return
        if self._has_login:
            self._check("credentials", "running")
        await self._connect_model(await self._target())

    @property
    def _has_login(self) -> bool:
        """Whether KT reads a key or a login for this; an own server has neither."""
        return self._request.kind not in ("server", "program")

    async def _connect_program(self) -> None:
        program = PROGRAMS.get(self._request.provider)
        if program is None:
            raise InvalidRequestError(f"Unknown program: {self._request.provider}")
        if not await asyncio.to_thread(installed, program):
            self._check(
                "package", "running", package=program.package, repo=program.repo
            )
            await install(program)
        self._check("package", "ok", package=program.package)
        self._check("program", "running", program=program.name)
        await check_program(program)
        if not runs_itself(program):
            self._check("program", "ok", program=program.name)
            await self._connect_model(
                Target(program.provider, starts_program=True), program.model
            )
            return
        try:
            await asyncio.wait_for(
                discover_models(program.provider), check.LOADING_SECONDS
            )
        except (ModelDiscoveryError, asyncio.TimeoutError) as error:
            raise program_problem(program, error) from error
        self._check("program", "ok", program=program.name)
        stays = await asyncio.to_thread(self._stays)
        if not stays:
            await asyncio.to_thread(state.update, creature=program.creature)
        await asyncio.to_thread(approvals.decide)
        text = message("done.creature", self._lang, creature=program.creature)
        self._emit(
            "done",
            model="",
            creature=program.creature,
            text=self._beside(program.name) if stays else text,
        )

    def _stays(self) -> bool:
        """Whether what KT begins with is left as it is."""
        return self._request.beside and readiness.connected(state.load())

    def _beside(self, name: str) -> dict[str, Any]:
        return message("done.beside", self._lang, name=name)

    async def _connect_model(self, target: Target, wanted: str = "") -> None:
        wanted = self._request.model or wanted
        name = check.named(target)
        with ExitStack() as trials:
            if target.login:
                trials.enter_context(login_consent.trial(target.login))
            if target.key:
                trials.enter_context(trial_key(target.provider, target.key))
            await self._read_login(target)
            if self._has_login:
                self._check("credentials", "ok")

            self._say("notice", "notice.request", provider=name)
            self._check("service", "running", provider=name)
            typed = target
            target, models = await locate(
                typed, lambda: self._check("service", "loading", provider=name)
            )
            if target is not typed:
                trials.enter_context(trial_key(target.provider, target.key))
            with model_trial("", target.backend):
                choice = check.choose(target, wanted, models)
            self._check("service", "ok", provider=name)
            if target is not typed:
                self._say("note", "note.address", address=target.base_url)
            if isinstance(choice, list):
                self._emit(
                    "models", models=choice, title=message("models.choose", self._lang)
                )
                return

            model = choice.preset.model
            loading = is_local_endpoint(target.base_url)
            self._check("answer", "loading" if loading else "running", model=model)
            preset = choice.preset if choice.new else None
            tools = True
            with model_trial(choice.identifier, target.backend, preset):
                try:
                    tools = await check.answer(target, choice)
                except SetupProblem as failed:
                    if failed.problem.id != "limit_used":
                        self._offer_models(failed, models or [])
                        raise
                    self._tell_used_up(failed.problem, name)
                else:
                    self._check("answer", "ok", model=model)
            choice, room = await check.fitted(target, choice)
        stays = await asyncio.to_thread(self._stays)
        # One that begins with a creature of its own may have no model yet.
        default = await asyncio.to_thread(readiness.usable_model) if stays else ""
        await asyncio.to_thread(_save, target, choice, default)
        if not stays:
            await asyncio.to_thread(state.update, creature="")
        await asyncio.to_thread(approvals.decide)
        if not tools:
            self._say("note", "note.no_tools", model=model)
        if 0 < room < check.SMALL_CONTEXT:
            self._say("note", "note.small_context", model=model, tokens=f"{room:,}")
        self._emit(
            "done",
            model=choice.identifier,
            creature="",
            text=(
                self._beside(name)
                if default
                else message("done.connected", self._lang, model=model)
            ),
        )

    async def _target(self) -> Target:
        request = self._request
        match request.kind:
            case "env":
                return _from_environment(request.provider)
            case "key":
                return _from_key(request)
            case "server":
                return await asyncio.to_thread(_from_address, request)
            case "codex":
                await self._sign_in_codex()
                return Target("codex", signed_in=True)
            case "openrouter":
                return Target("openrouter", key=await self._sign_in_openrouter())
            case source:
                provider = login_consent.SOURCES[source]
                return Target(provider, login=source, signed_in=True)

    async def _read_login(self, target: Target) -> None:
        if not target.signed_in:
            return
        if target.provider == "codex":
            found = await asyncio.to_thread(CodexTokens.load)
        else:
            found = await asyncio.to_thread(GrokTokens.load_bootstrap_candidates)
        if not found:
            raise problem("login_missing", "retry", "other_way")

    async def _sign_in_codex(self) -> None:
        def show_page(url: str) -> None:
            text = message("sign_in.browser", self._lang, url=url)
            self._emit("sign_in", url=url, paste=False, seconds=PAGE_SECONDS, text=text)

        def show_code(url: str, code: str, seconds: int) -> None:
            text = message("sign_in.code", self._lang, url=url, code=code)
            self._emit("sign_in", url=url, code=code, seconds=seconds, text=text)

        try:
            await oauth_login(
                way="browser" if self._request.same_computer else "code",
                on_browser_url=show_page,
                on_device_code=show_code,
                open_browser=False,
            )
        except (TimeoutError, SignInFailed) as failed:
            if getattr(failed, "kind", "") == "unreachable":
                raise
            if isinstance(failed, TimeoutError) and not self._request.same_computer:
                raise problem("code_expired", "new_code", "other_way") from None
            raise problem(
                "sign_in_failed", "retry", "other_way", detail=str(failed)
            ) from failed

    async def _sign_in_openrouter(self) -> str:
        self._code = asyncio.get_running_loop().create_future()

        async def show(url: str, paste: bool) -> None:
            self._emit(
                "sign_in",
                url=url,
                paste=paste,
                seconds=openrouter.LIFETIME,
                text=message("sign_in.browser", self._lang, url=url),
                paste_text=message("sign_in.paste", self._lang) if paste else None,
            )

        return await openrouter.sign_in(
            show, self._code, same_computer=self._request.same_computer
        )

    def _tell_used_up(self, limit: Problem, provider: str) -> None:
        """The login works; only the allowance of the account is used up for now."""
        self._check("answer", "limit", provider=provider)
        self._say("note", "problem.limit_used.title", **limit.values)
        self._say("note", f"problem.limit_used.{limit.cause}", **limit.values)

    def _offer_models(self, failed: SetupProblem, models: list[Any]) -> None:
        for entry in failed.problem.actions:
            if entry["id"] == "choose_model":
                entry["models"] = [model.id for model in models]

    def _emit(self, kind: str, **data: Any) -> None:
        self._events.put_nowait({"type": kind, **data})

    def _say(self, kind: str, key: str, **values: Any) -> None:
        self._emit(kind, text=message(key, self._lang, **values))

    def _check(self, name: str, state: str, **values: Any) -> None:
        key = f"check.{name}" if state == "ok" else f"check.{name}.{state}"
        self._emit(
            "check",
            check=name,
            state="ok" if state in ("ok", "limit") else "running",
            text=message(key, self._lang, **values),
        )


def _from_environment(provider: str) -> Target:
    variable = key_variables().get(provider)
    if variable is None:
        raise InvalidRequestError(f"No key variable is known for {provider!r}")
    if not os.environ.get(variable, "").strip():
        raise problem("key_empty", "retry", "other_way", variable=variable)
    return Target(provider)


def _from_key(request: ConnectRequest) -> Target:
    key = request.key.strip()
    provider = request.provider or providers.provider_of_key(key)
    if not key:
        raise InvalidRequestError("A key is required")
    if not provider:
        names = [
            {"id": name, "name": providers.info(name).name}
            for name in providers.KEY_PROVIDERS
        ]
        raise problem("key_ambiguous", action("choose_provider", providers=names))
    if provider not in key_variables():
        raise InvalidRequestError(f"{provider!r} takes no key")
    return Target(provider, key=key)


def _from_address(request: ConnectRequest) -> Target:
    api = request.api or address.api_of(request.base_url)
    found = []
    for base_url in address.places(request.base_url, api):
        backend = address.backend_for(base_url, request.provider, APIS[api])
        key = request.key.strip() or stored_key(backend.name) or address.NO_KEY
        found.append(Target(backend.name, base_url, backend, key))
    return replace(found[0], elsewhere=tuple(found[1:]))


def _save(target: Target, choice: check.Choice, default: str = "") -> None:
    """Store the key, the provider, the preset and the default, or none of them.

    The default is what was chosen, or ``default``.
    """
    before = stored_key(target.provider) if target.key else ""
    if target.key:
        save_api_key(target.provider, target.key)
    try:
        preset = choice.preset if choice.new else None
        adopt_model(default or choice.identifier, target.backend, preset)
    except Exception:
        if target.key:
            save_api_key(target.provider, before)
        raise
    if target.login:
        login_consent.allow(target.login)
    invalidate_discovery(target.provider)


__all__ = ["Attempt", "Event"]
