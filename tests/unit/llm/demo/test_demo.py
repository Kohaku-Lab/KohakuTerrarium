"""Demo mode: the script in each language, and what it is not."""

import json

import pytest

from kohakuterrarium.bootstrap.llm import create_llm_from_profile_name
from kohakuterrarium.llm.demo.profile import demo_profile, demo_selector, is_demo
from kohakuterrarium.llm.demo.provider import DemoProvider
from kohakuterrarium.llm.demo.script import CHECK_DONE, CHECK_TOOL, script
from kohakuterrarium.llm.message import Message
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    list_all,
    profile_to_identifier,
    set_default_model,
)
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.studio.identity.llm.backends import save_backend_record
from kohakuterrarium.studio.identity.llm.default import (
    choose_compact_model,
    resolve_and_set_default,
)
from kohakuterrarium.studio.identity.llm.profiles import save_profile_record
from kohakuterrarium.studio.setup.texts import LANGUAGES

pytestmark = pytest.mark.real_llm_provider

LANGS = tuple(LANGUAGES)


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(DemoProvider, "chunk_seconds", 0)


async def _reply(provider, *messages):
    text = "".join([part async for part in provider.chat(list(messages))])
    calls = [
        (call.name, json.loads(call.arguments)) for call in provider.last_tool_calls
    ]
    return text, calls


def _user(text):
    return {"role": "user", "content": text}


CALLED = {"role": "assistant", "content": ""}


@pytest.mark.parametrize("lang", LANGS)
async def test_every_message_of_the_user_has_its_own_answer(lang):
    words = script(lang)
    assert lang == "en" or words.free != script("en").free
    provider = DemoProvider(lang)
    answers = {
        name: await _reply(provider, _user(said)) for name, said in words.send.items()
    }
    assert set(answers) == {"look", "list", "review", "check", "meanwhile"}
    assert all(text or calls for text, calls in answers.values())
    assert words.free not in {text for text, _ in answers.values()}
    notes = next(iter(words.files))
    look = _user(words.send["look"])
    assert (await _reply(provider, look, CALLED))[1] == [("read", {"path": notes})]
    text, calls = await _reply(provider, look, CALLED, CALLED)
    assert calls == [] and all(name in text for name in words.files)
    assert answers["list"][1][0][1]["path"] == words.list_file


@pytest.mark.parametrize("lang", LANGS)
def test_no_message_is_taken_for_another_one(lang):
    parts = script(lang).parts
    for part in parts:
        others = [other for other in parts if other is not part]
        assert not any(other.answers in part.answers for other in others)


@pytest.mark.parametrize("joined", [True, False], ids=["one message", "two messages"])
@pytest.mark.parametrize("last", ["check", "found"])
async def test_what_arrives_together_is_all_answered(joined, last):
    """What the user asked and what the reviewer said reach one model call in one message,
    or in two that follow each other."""
    words, provider = script("en"), DemoProvider("en")
    found = words.parts[4].answers
    asked = _user(words.send["check"])
    heard = _user(f"[Channel 'review' from reviewer] {found}")
    alone = [await _reply(provider, message) for message in (asked, heard)]
    pair = [heard, asked] if last == "check" else [asked, heard]
    if joined:
        pair = [_user("\n".join(message["content"] for message in pair))]
    text, calls = await _reply(provider, *pair)
    assert all(said in text for said, _ in alone)
    assert [name for name, _ in calls] == [CHECK_TOOL]


async def test_a_message_that_was_answered_is_not_answered_again():
    words, provider = script("en"), DemoProvider("en")
    said = {"role": "assistant", "content": "Done."}
    asked = [_user(words.send[name]) for name in ("list", "meanwhile")]
    text, calls = await _reply(provider, asked[0], said, asked[1])
    assert (text, calls) == await _reply(provider, asked[1])


async def test_what_is_outside_the_script_gets_one_fixed_line():
    provider = DemoProvider("en")
    assert await _reply(provider, _user("What is 2+2?")) == (script("en").free, [])
    done = Message(role="user", content=f"[Tool x completed]\n{CHECK_DONE}")
    assert "in the background is done" in (await _reply(provider, done))[0]
    complete = await provider.chat_complete([_user("hello")])
    assert complete.content == script("en").free


async def test_a_refused_file_becomes_text():
    provider = DemoProvider("en")
    asked = _user(script("en").send["list"])
    for said, starts in (
        ("Created list.md", "Done."),
        ("ERROR: permgate: tool", "All"),
    ):
        result = {"role": "tool", "content": said}
        text, _ = await _reply(provider, asked, CALLED, result)
        assert text.startswith(starts)


def test_the_demo_is_found_by_name_only():
    selector = demo_selector("zh-TW")
    provider = create_llm_from_profile_name(selector)
    assert isinstance(provider, DemoProvider) and provider.script_language == "zh-TW"
    assert profile_to_identifier(demo_profile("demo/demo-fr")) == demo_selector("en")
    assert is_demo(selector) and not is_demo("openai/demo")
    assert "demo" not in {entry["provider"] for entry in list_all()}
    with pytest.raises(ValueError, match="demo"):
        set_default_model(selector)
    assert not is_demo(get_default_model())


@pytest.mark.parametrize("name", ["mine", "demo-large", "demo-en"])
def test_a_provider_that_a_user_named_demo_is_theirs(name):
    save_backend_record("demo", "openai", "http://127.0.0.1:9/v1")
    save_profile_record(name=name, model="their-model", provider="demo")
    save_api_key("demo", "k-1234")
    assert resolve_and_set_default(f"demo/{name}") == (f"demo/{name}", None)
    assert choose_compact_model(f"demo/{name}") == (f"demo/{name}", None)
    provider = create_llm_from_profile_name(get_default_model())
    assert not isinstance(provider, DemoProvider)
    # The script stays what it is, and no setting takes it.
    if name != "demo-en":
        assert isinstance(create_llm_from_profile_name("demo/demo-en"), DemoProvider)
    for choose in (resolve_and_set_default, choose_compact_model):
        identifier, error = choose("demo/demo-ja")
        assert not identifier and error
    assert get_default_model() == f"demo/{name}"
