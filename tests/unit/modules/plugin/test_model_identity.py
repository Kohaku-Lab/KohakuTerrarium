"""Plugin views of the host controller's current model selection."""

from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest

from kohakuterrarium.bootstrap.llm import coerce_llm_provider
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.profiles.types import LLMProfile
from kohakuterrarium.modules.plugin import ModelIdentity, PluginContext

pytestmark = pytest.mark.real_llm_provider


async def test_direct_provider_reports_its_configured_request_model():
    provider = OpenAIProvider(model="direct", api_key="offline")
    try:
        llm = coerce_llm_provider(provider, AgentConfig(name="probe"))
        ctx = PluginContext(model="old", _host_agent=SimpleNamespace(llm=llm))
        assert ctx.model_identity == ModelIdentity(model="direct")
    finally:
        await provider.close()


def test_unprofiled_client_prefers_a_usable_live_model():
    llm = SimpleNamespace(model="live", config=SimpleNamespace(model="configured"))
    ctx = PluginContext(model="old", _host_agent=SimpleNamespace(llm=llm))
    assert ctx.model_identity == ModelIdentity(model="live")
    llm.model = ""
    assert ctx.model_identity == ModelIdentity(model="configured")
    llm.config.model = None
    assert ctx.model_identity == ModelIdentity()


def test_profile_identity_is_detached_and_read_only(monkeypatch):
    monkeypatch.setattr(
        "kohakuterrarium.bootstrap.llm.backend_api_key", lambda *_: "test"
    )
    profile = LLMProfile(
        name="alias",
        model="request-model",
        provider="lab",
        backend_type="fake_test",
        backend_provider_name="Lab Name",
        selected_variations={"reasoning": "medium", "context": "400k"},
    )
    provider = coerce_llm_provider(profile, AgentConfig(name="probe"))
    host = SimpleNamespace(controller=SimpleNamespace(llm=provider))
    ctx = PluginContext(_host_agent=host)
    profile.selected_variations.clear()
    profile.backend_provider_name = "edited"
    identity = ctx.model_identity
    assert isinstance(identity, ModelIdentity)
    assert identity.provider == "lab"
    assert identity.provider_name == "Lab Name"
    assert identity.preset == "alias"
    assert identity.model == "request-model"
    assert identity.selected_variations == {"reasoning": "medium", "context": "400k"}
    with pytest.raises(FrozenInstanceError):
        identity.model = "other"
    with pytest.raises(TypeError):
        identity.selected_variations["context"] = "1m"


def test_missing_profile_is_not_a_known_empty_selection(monkeypatch):
    monkeypatch.setattr(
        "kohakuterrarium.bootstrap.llm.backend_api_key", lambda *_: "test"
    )
    profile = LLMProfile(name="alias", model="same", backend_type="fake_test")
    provider = coerce_llm_provider(profile, AgentConfig(name="probe"))
    provider.provider_name = "transport-default"
    controller = SimpleNamespace(llm=provider)
    ctx = PluginContext(model="old", _host_agent=SimpleNamespace(controller=controller))
    assert ctx.model_identity.provider_name is None
    assert ctx.model_identity.selected_variations == {}
    controller.llm = SimpleNamespace(model="same", provider_name="transport-default")
    live = ctx.model_identity
    assert live.model == "same"
    assert live.preset is live.provider is live.provider_name is None
    assert live.selected_variations is None
    assert PluginContext().model_identity.model is None
    assert PluginContext(model="detached").model_identity.model == "detached"
