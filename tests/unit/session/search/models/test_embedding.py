"""Which embedding model a config stands for, and what its vectors look like."""

import builtins
import sys
from types import SimpleNamespace

import model2vec
import numpy as np
import pytest

from kohakuterrarium.errors import ClosedPathError
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.models import embedding as emb_mod
from kohakuterrarium.session.search.models.embedding import (
    DEFAULT_API_MODEL,
    DEFAULT_M2V_MODEL,
    DEFAULT_ST_MODEL,
    MODEL2VEC_PRESETS,
    ST_PRESETS,
    APIEmbedder,
    Model2VecEmbedder,
    NullEmbedder,
    SentenceTransformerEmbedder,
    configured_model,
    create_embedder,
    session_embedding,
)
from kohakuterrarium.session.search.models.loaded import LoadedModels
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits, under


@pytest.fixture(autouse=True)
def nothing_loaded(monkeypatch):
    monkeypatch.setattr(emb_mod, "MODELS", LoadedModels())


@pytest.fixture
def libraries(monkeypatch):
    """Choose which of the two local libraries can be imported."""
    real = builtins.__import__

    def install(*names):
        def importing(name, *args, **kwargs):
            if name in ("model2vec", "sentence_transformers") and name not in names:
                raise ImportError("not installed")
            return real(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", importing)

    return install


class _StaticModel:
    dim = 4

    def __init__(self, name, *, force_download):
        assert not force_download
        self.name = name

    def encode(self, texts):
        return np.asarray([[len(t), 1, 2, 3] for t in texts], dtype=np.float64)


class _SentenceModel:
    """Like transformers: a model class refuses an argument it does not know."""

    tasks = {}
    trusted = {}

    def __init__(self, name, *, device, trust_remote_code, model_kwargs=None):
        self.trusted[name] = trust_remote_code
        task = (model_kwargs or {}).get("default_task")
        if task and "jina" not in name:
            raise TypeError("__init__() got an unexpected argument 'default_task'")
        if "broken" in name:
            raise TypeError("another mistake")
        self.tasks[name] = task

    def get_sentence_embedding_dimension(self):
        return 2

    def encode(self, texts, normalize_embeddings=True):
        return np.asarray([[0.6, 0.8]] * len(texts))


@pytest.fixture
def local_models(monkeypatch):
    """Both libraries, with models that need no download."""
    monkeypatch.setattr(model2vec.StaticModel, "from_pretrained", _StaticModel)
    module = SimpleNamespace(SentenceTransformer=_SentenceModel)
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)


@pytest.mark.parametrize("config", [None, {}, {"provider": "none"}, {"provider": "?"}])
def test_without_a_known_provider_there_are_only_words(config):
    embedder = create_embedder(config)
    assert isinstance(embedder, NullEmbedder) and embedder.dimensions == 0
    with pytest.raises(RuntimeError, match="No embedding model"):
        embedder.encode(["x"])


@pytest.mark.parametrize(
    "installed, chosen",
    [
        (("model2vec", "sentence_transformers"), Model2VecEmbedder),
        (("sentence_transformers",), SentenceTransformerEmbedder),
        ((), NullEmbedder),
    ],
)
def test_auto_takes_what_is_installed(local_models, libraries, installed, chosen):
    libraries(*installed)
    assert type(create_embedder({"provider": "auto"})) is chosen


@pytest.mark.parametrize("provider", ["model2vec", "sentence-transformer"])
def test_a_missing_library_is_named(libraries, provider):
    libraries()
    with pytest.raises(ImportError, match=provider):
        create_embedder({"provider": provider})


@pytest.mark.parametrize(
    "provider, model, name",
    [
        ("model2vec", "@retrieval", MODEL2VEC_PRESETS["retrieval"]["model"]),
        ("model2vec", "own/model", "own/model"),
        ("model2vec", None, DEFAULT_M2V_MODEL),
        ("model2vec", "", DEFAULT_M2V_MODEL),
        ("sentence-transformer", "@gemma", ST_PRESETS["gemma"]["model"]),
        ("sentence-transformer", None, DEFAULT_ST_MODEL),
        ("sentence-transformer", "", DEFAULT_ST_MODEL),
        ("api", None, DEFAULT_API_MODEL),
        ("api", "@gemma", "@gemma"),
    ],
)
def test_the_model_of_a_config(local_models, provider, model, name):
    config = {"provider": provider, "model": model, "api_key": "k"}
    assert create_embedder(config).model_name == name == configured_model(config)


def test_a_static_model_gives_one_row_per_text(local_models):
    embedder = create_embedder({"provider": "model2vec", "model": "own/model"})
    rows = embedder.encode(["a", "bcd"])
    assert rows.tolist() == [[1, 1, 2, 3], [3, 1, 2, 3]] and rows.dtype == np.float32
    assert embedder.encode_one("ab").tolist() == [2, 1, 2, 3]
    assert embedder.dimensions == 4


@pytest.mark.parametrize(
    ("name", "task"), [("jina-embeddings", "retrieval"), ("all-MiniLM", None)]
)
def test_a_model_without_tasks_loads_too(local_models, name, task):
    embedder = SentenceTransformerEmbedder(name)
    assert _SentenceModel.tasks[name] == task
    assert embedder.encode(["a", "b"]).shape == (2, 2)
    with pytest.raises(TypeError, match="another mistake"):
        SentenceTransformerEmbedder("broken-model")


def test_an_api_needs_a_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="api_key"):
        create_embedder({"provider": "api"})
    monkeypatch.setenv("MY_KEY", "from-env")
    embedder = create_embedder({"provider": "api", "api_key_env": "MY_KEY"})
    assert embedder._client.headers["Authorization"] == "Bearer from-env"


@pytest.mark.parametrize("dimensions", [2, 0])
def test_an_api_answer_is_put_in_the_order_of_the_texts(monkeypatch, dimensions):
    data = [{"index": 1, "embedding": [1, 2]}, {"index": 0, "embedding": [3, 4]}]
    answer = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"data": data})
    client = SimpleNamespace(post=lambda url, json: answer)
    monkeypatch.setattr(emb_mod.httpx, "Client", lambda **options: client)
    embedder = APIEmbedder(api_key="k", model="m")
    embedder.dimensions = dimensions
    assert embedder.encode(["a", "b"]).tolist() == [[3, 4], [1, 2]]
    assert embedder.dimensions == 2


class _Unreadable:
    def get(self, key):
        raise RuntimeError("state failed")


@pytest.mark.parametrize(
    "state, configured, chosen",
    [
        ({"embedding_config": {"provider": "x"}}, True, "y"),
        ({"embedding_config": {"provider": "x"}}, False, "x"),
        (_Unreadable(), True, "y"),
        ({}, False, "auto"),
    ],
    ids=["config", "made-with", "unreadable", "nothing"],
)
def test_the_config_of_the_creature_comes_first(state, configured, chosen):
    history = {"embedding": {"provider": "y"}}
    config = SimpleNamespace(history=history) if configured else None
    store = SimpleNamespace(state=state, path="no-such-session.kohakutr")
    found = session_embedding(store, config)
    assert found == {"provider": chosen}


def test_a_limited_creature_runs_no_program_of_a_model(monkeypatch, tmp_path):
    module = SimpleNamespace(SentenceTransformer=_SentenceModel)
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    offered = ST_PRESETS["nomic"]["model"]
    SentenceTransformerEmbedder("some/model")
    assert _SentenceModel.trusted["some/model"] is True
    with under(Limits(FolderScope)):
        for name in ("some/model", offered):
            SentenceTransformerEmbedder(name)
        with pytest.raises(ClosedPathError):
            SentenceTransformerEmbedder(str(tmp_path))
    assert _SentenceModel.trusted["some/model"] is False
    assert _SentenceModel.trusted[offered] is True


def test_no_file_keeps_the_key_of_the_config(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    file = tmp_path / "s.search"
    history = HistoryIndex(str(file))
    history.remember_model(
        {"provider": "api", "base_url": "http://a", "api_key": "Key-Of-The-Config"}
    )
    kept = history.model
    history.close()
    assert b"Key-Of-The-Config" not in file.read_bytes()
    # The search in a closed session still reaches the same service.
    assert create_embedder(kept).identity
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "elsewhere"))
    with pytest.raises(ValueError, match="api_key"):
        create_embedder(kept)
