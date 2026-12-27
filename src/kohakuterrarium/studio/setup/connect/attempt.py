"""One attempt to connect a model, told as a stream of events."""

import asyncio
import os
from collections.abc import AsyncIterator, Callable
from contextlib import ExitStack
from dataclasses import replace
from typing import Any
from urllib.parse import parse_qs, urlsplit

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.discovery.cache import invalidate_discovery
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.sign_in.browser import SECONDS as PAGE_SECONDS
from kohakuterrarium.llm.codex.sign_in.exchange import SERVICE as CHATGPT
from kohakuterrarium.llm.codex.sign_in.flow import WAYS, oauth_login
from kohakuterrarium.llm.discovery.discovery import ModelDiscoveryError, discover_models
from kohakuterrarium.llm.grok.auth import GrokTokens
from kohakuterrarium.llm.endpoint import is_local_endpoint
from kohakuterrarium.llm.profiles import companies as providers, login_consent
from kohakuterrarium.llm.profiles.api_keys import save_api_key, stored_key, trial_key
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.resolve import adopt_model, model_trial
from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.studio.setup import approvals, installs, readiness, state
from kohakuterrarium.studio.setup.connect import address, check, openrouter
from kohakuterrarium.studio.setup.connect.locate import locate
from kohakuterrarium.studio.setup.connect.ways import (
    BROWSER,
    CODE,
    PASTE,
    fitted,
    kept,
    sign_in_problem,
)
from kohakuterrarium.studio.setup.known_programs import PROGRAMS
from kohakuterrarium.studio.setup.programs import (
    check_program,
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
from kohakuterrarium.studio.setup.texts import message, text
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

code_of_address = deferred("kohakuterrarium.llm.sign_in.callback:code_of_address")
creature_answers = deferred("kohakuterrarium.validate:creature_answers")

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
        if request.way not in WAYS:
            raise InvalidRequestError(f"Unknown way to sign in: {request.way}")
        self._request = request
        self._lang = lang
        self._events: asyncio.Queue[Event | None] = asyncio.Queue()
        self._code: asyncio.Future[str] | None = None
        # Reads the code out of what the user brings back.
        self._read_code: Callable[[str], str] = str
        # Whether the user has signed in for this attempt, and the models of the account.
        self._signed_in = False
        self._models: list[str] | None = None
        # The default model from before a login came in.
        self._begun = ""

    def paste_code(self, code: str) -> None:
        """Hand over the code a sign-in page showed, or the address at which it ended.

        Raises:
            InvalidRequestError: Nothing waits for it, or it is another address.
        """
        if self._code is None or self._code.done():
            raise InvalidRequestError("No sign-in is waiting for a code")
        try:
            self._code.set_result(self._read_code(code))
        except ValueError:
            said = text("sign_in.other_address", self._lang)
            raise InvalidRequestError(said) from None
        except SignInFailed as failed:
            self._code.set_exception(failed)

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
            self._fail(failed.problem)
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
            self._fail(found)
        finally:
            self._events.put_nowait(None)

    def _fail(self, found: Problem) -> None:
        signed_in, models = self._signed_in, self._models
        shown = fitted(found, self._request, signed_in=signed_in, models=models)
        self._emit("problem", problem=shown.view(self._lang))

    async def _connect(self) -> None:
        self._begun = await asyncio.to_thread(readiness.begun_model)
        if self._request.kind == "program":
            await self._connect_program()
            return
        if self._has_login:
            self._check("credentials", "running")
        await self._connect_model(await self._target())

    @property
    def _has_login(self) -> bool:
        """Whether a login is read for this: a key is there at once."""
        return self._request.kind not in ("key", "env", "server", "program")

    async def _connect_program(self) -> None:
        program = PROGRAMS.get(self._request.provider)
        if program is None:
            raise InvalidRequestError(f"Unknown program: {self._request.provider}")
        if not await asyncio.to_thread(installed, program):
            self._check(
                "package", "running", package=program.package, repo=program.repo
            )
            await installs.bring(program.provider)
        else:
            # Until it answers it stays with what is not finished.
            await installs.ask_for(program.provider)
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
        self._say("notice", "notice.request", provider=program.name)
        self._check("answer", "running", model=program.name)
        limit = None
        try:
            await creature_answers(program.creature, timeout=check.LOADING_SECONDS)
        except Exception as error:
            failed = program_problem(program, error, asked=True)
            if failed.problem.id != "limit_used":
                raise failed from error
            limit = self._used_up(failed.problem, program.name)
        else:
            self._check("answer", "ok", model=program.name)
        _, stays = await asyncio.to_thread(self._left)
        if not stays:
            await asyncio.to_thread(
                state.update, creature=program.creature, unanswered=""
            )
        await asyncio.to_thread(approvals.decide)
        await installs.finish(program.provider)
        named = {"name": program.name, "creature": program.creature}
        done = message("done.creature", self._lang, **named)
        beside = self._beside(program.name)
        self._emit(
            "done",
            model="",
            creature="" if stays else program.creature,
            name=program.name,
            stays=stays,
            limit=bool(limit),
            connected=beside,
            text=limit or (beside if stays else done),
        )

    def _left(self) -> tuple[str, bool]:
        """The default model that is left as it is, and whether what new conversations
        begin with is."""
        default = readiness.kept_model(self._begun)
        return default, bool(default or readiness.own_creature(state.load()))

    def _beside(self, name: str) -> dict[str, Any]:
        return message("done.beside", self._lang, name=name)

    def _with_site(self, said: dict[str, Any], target: Target) -> dict[str, Any]:
        """``said`` and from which site of its company the key is."""
        site = providers.site_at(target.provider, target.base_url)
        if not site or not target.key:
            return said
        was = text(f"site.was_{site}", self._lang)
        between = "" if said["text"].endswith("。") else " "
        return {**said, "text": f"{said['text']}{between}{was}"}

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
            if target is not typed and self._request.kind == "server":
                self._say("note", "note.address", address=target.base_url)
            if isinstance(choice, list):
                _, stays = await asyncio.to_thread(self._left)
                asks = "models.first" if stays else "models.choose"
                title = message(asks, self._lang, provider=name)
                keeps = kept({})["set"] if self._signed_in else {}
                self._emit("models", models=choice, title=title, set=keeps)
                return

            model = choice.preset.model
            loading = is_local_endpoint(target.base_url)
            self._check("answer", "loading" if loading else "running", model=model)
            preset = choice.preset if choice.new else None
            tools = True
            limit = None
            with model_trial(choice.identifier, target.backend, preset):
                try:
                    tools = await check.answer(target, choice)
                except SetupProblem as failed:
                    if failed.problem.id != "limit_used":
                        self._models = check.others(target, choice, models)
                        raise check.without_any(target, failed, models)
                    limit = self._used_up(failed.problem, model)
                else:
                    self._check("answer", "ok", model=model)
            choice, room = await check.fitted(target, choice)
        # One that begins with a creature of its own may have no model yet.
        default, stays = await asyncio.to_thread(self._left)
        await asyncio.to_thread(_save, target, choice, default)
        if self._request.kind == "openrouter":
            openrouter.keep_waiting("")
        if self._request.kind == "program":
            await installs.finish(self._request.provider)
        answered = {} if stays else {"creature": ""}
        await asyncio.to_thread(state.update, unanswered="", **answered)
        await asyncio.to_thread(approvals.decide)
        if not tools:
            self._say("note", "note.no_tools", model=model)
        if 0 < room < check.SMALL_CONTEXT:
            self._say("note", "note.small_context", model=model, tokens=f"{room:,}")
        beside = self._with_site(self._beside(name), target)
        named = {"name": name, "model": model}
        uses = message("done.connected", self._lang, **named)
        self._emit(
            "done",
            model=choice.identifier,
            creature="",
            name=name,
            stays=stays,
            limit=bool(limit),
            connected=beside,
            text=limit or (beside if stays else self._with_site(uses, target)),
        )

    async def _target(self) -> Target:
        request = self._request
        match request.kind:
            case "env":
                return _from_environment(request.provider)
            case "key":
                return await asyncio.to_thread(_from_key, request)
            case "server":
                return await asyncio.to_thread(_from_address, request)
            case "codex":
                there = request.signed_in and await asyncio.to_thread(CodexTokens.load)
                if not there:
                    await self._sign_in_codex()
                    if self._begun.partition("/")[0] != "codex":
                        await asyncio.to_thread(state.update, unanswered="codex")
                self._signed_in = True
                return Target("codex", signed_in=True, fresh=True)
            case "openrouter":
                key = openrouter.waiting_key() if request.signed_in else ""
                key = key or await self._sign_in_openrouter()
                openrouter.keep_waiting(key)
                self._signed_in = True
                return Target("openrouter", key=key, fresh=True)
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
            again = action("new_code", says="sign_in")
            raise problem("login_missing", again, "other_way")

    async def _sign_in_codex(self) -> None:
        way = self._request.way or (BROWSER if self._request.same_computer else CODE)
        shown = way
        self._code = asyncio.get_running_loop().create_future()

        def show_page(url: str) -> None:
            [state] = parse_qs(urlsplit(url).query)["state"]
            self._read_code = lambda typed: code_of_address(typed, state, CHATGPT)
            brings = way == PASTE
            self._emit(
                "sign_in",
                url=url,
                paste=brings,
                field="address",
                returns=not brings,
                seconds=PAGE_SECONDS,
                text=message("sign_in.browser", self._lang, url=url),
                paste_text=message("sign_in.returned", self._lang),
            )

        def show_code(url: str, code: str, seconds: int) -> None:
            nonlocal shown
            shown = CODE
            told = message("sign_in.code", self._lang, url=url, code=code)
            self._emit("sign_in", url=url, code=code, seconds=seconds, text=told)

        try:
            await oauth_login(
                way=way,
                on_browser_url=show_page,
                on_device_code=show_code,
                open_browser=False,
                pasted=self._code,
            )
        except (TimeoutError, SignInFailed) as failed:
            raise sign_in_problem(failed, "codex", shown) from failed

    async def _sign_in_openrouter(self) -> str:
        self._code = asyncio.get_running_loop().create_future()

        async def show(url: str, paste: bool) -> None:
            self._emit(
                "sign_in",
                url=url,
                paste=paste,
                field="code",
                seconds=openrouter.LIFETIME,
                text=message("sign_in.browser", self._lang, url=url),
                paste_text=message("sign_in.paste", self._lang) if paste else None,
            )

        return await openrouter.sign_in(
            show, self._code, same_computer=self._request.same_computer
        )

    def _used_up(self, limit: Problem, model: str) -> dict[str, Any]:
        """The login works, and the allowance of the account is used up for now: what
        is said in place of an answer."""
        self._check("answer", "limit", provider=limit.values["provider"])
        ending = limit.cause.removeprefix("cause")
        values = {**limit.values, "model": model}
        return message(f"done.limit{ending}", self._lang, **values)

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
    if providers.info(provider).sites and provider in load_backends():
        return _at_sites(provider)
    return Target(provider)


def _from_key(request: ConnectRequest) -> Target:
    key = request.key.strip()
    provider = providers.provider_of_key(key) or request.provider
    if not key:
        raise InvalidRequestError("A key is required")
    if not provider:
        names = [
            {"id": name, "name": providers.info(name).name}
            for name in providers.KEY_PROVIDERS
        ]
        raise problem("key_ambiguous", action("choose_provider", providers=names))
    built_in = provider in key_variables()
    if sites := providers.info(provider).sites:
        if built_in:
            return _at_sites(provider, key)
        found = [
            _from_address(
                replace(request, provider=provider, base_url=site.base_url, api="")
            )
            for site in sites
        ]
        return replace(found[0], elsewhere=tuple(found[1:]))
    if not built_in:
        raise InvalidRequestError(f"{provider!r} takes no key")
    return Target(provider, key=key)


def _at_sites(provider: str, key: str = "") -> Target:
    """A provider KT brings, where it is now and at the other sites of its company.

    One that the user pointed at an address of their own is asked there alone.
    """
    backend = load_backends()[provider]
    here = backend.base_url.rstrip("/")
    sites = [site.base_url for site in providers.info(provider).sites]
    places = dict.fromkeys([here, *sites] if here in sites else [here])
    first, *others = [
        Target(provider, place, replace(backend, base_url=place), key)
        for place in places
    ]
    return replace(first, elsewhere=tuple(others))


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
