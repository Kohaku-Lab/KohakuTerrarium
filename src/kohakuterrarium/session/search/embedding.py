"""Create local or API embedding providers for the history search."""

import os
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import numpy as np

from kohakuterrarium.core.config.history import history_embedding
from kohakuterrarium.core.config.secrets.home import filled_options
from kohakuterrarium.errors import ClosedPathError, KTError
from kohakuterrarium.llm.recovery.service import service_refusal
from kohakuterrarium.session.own.parts import may_search_with
from kohakuterrarium.session.search.index_files import model_of
from kohakuterrarium.session.search.loaded_models import MODELS
from kohakuterrarium.session.search.torch_openmp import load_torch_openmp
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.env_interp import without_env_vars
from kohakuterrarium.utils.limits import current_limits, keeping_limits
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import client
from kohakuterrarium.utils.refusal import Refusal

httpx = deferred_module("httpx")

logger = get_logger(__name__)


MODEL_HUB = "huggingface.co"
DEFAULT_API_URL = "https://api.openai.com/v1"
# What the library of the hub raises when it has no such model for this user.
_NO_MODEL = ("RepositoryNotFoundError", "GatedRepoError", "RevisionNotFoundError")
# It is not on this computer, and the hub was not asked or did not answer.
_NOT_FETCHED = ("LocalEntryNotFoundError", "OfflineModeIsEnabled")


class EmbeddingRefusedError(KTError, ValueError):
    """The service of an embedding model said no; ``refusal`` says to what."""

    def __init__(self, refusal: Refusal, more: str = "") -> None:
        super().__init__("\n".join(filter(None, [refusal.plain(), more])))
        self.refusal = refusal


@contextmanager
def refusals_of(service: str, model: str) -> Iterator[None]:
    """Raise what ``service`` refuses inside as an :class:`EmbeddingRefusedError`."""
    try:
        yield
    except Exception as exc:
        refusal = _refusal_of(exc, service, model)
        if refusal is None:
            raise
        raise EmbeddingRefusedError(refusal) from exc


def _refusal_of(exc: BaseException, service: str, model: str) -> Refusal | None:
    names = {type(one).__name__ for one in _causes(exc)}
    if names.intersection(_NO_MODEL):
        return Refusal("model", service, model=model)
    if refusal := service_refusal(exc, service, model=model):
        return refusal
    if names.intersection(_NOT_FETCHED):
        return Refusal("unreached", service)
    return None


def _causes(exc: BaseException | None) -> Iterator[BaseException]:
    while exc is not None:
        yield exc
        exc = exc.__cause__ or exc.__context__


def _host_of(url: str) -> str:
    return urlsplit(url).netloc or url


class BaseEmbedder(ABC):
    """Abstract embedding provider."""

    dimensions: int = 0
    model_name: str = ""
    # Tokens a service counted and nobody has recorded yet.
    unrecorded: int = 0

    @property
    def identity(self) -> str:
        """Names what made a vector; only vectors of one identity compare."""
        return f"{type(self).__name__}:{self.model_name}:{self.dimensions}"

    @abstractmethod
    def encode(self, texts: list[str]) -> np.ndarray:
        """Encode texts as a float32 matrix with one row per input."""
        ...

    def encode_one(self, text: str) -> np.ndarray:
        """Encode a single text. Returns 1D vector."""
        return self.encode([text])[0]


class Model2VecEmbedder(BaseEmbedder):
    """Provide lightweight CPU-only static embeddings through Model2Vec."""

    def __init__(self, model_name: str = "minishlab/potion-base-8M"):
        try:
            from model2vec import StaticModel
        except ImportError:
            raise ImportError(
                "model2vec is required for Model2Vec embeddings. "
                "Install: pip install model2vec"
            )

        self.model_name = model_name
        # The hub is asked only for a model that is not on this computer.
        load = partial(StaticModel.from_pretrained, model_name, force_download=False)
        self._model = partial(
            MODELS.use, ("model2vec", model_name), partial(_loaded, load, model_name)
        )
        with self._model() as model:
            self.dimensions = model.dim

    def encode(self, texts: list[str]) -> np.ndarray:
        with self._model() as model:
            return model.encode(texts).astype(np.float32)


def _loaded(load: Any, model_name: str) -> Any:
    logger.info("Loading a search model", model=model_name)
    with refusals_of(MODEL_HUB, model_name):
        model = load()
    logger.info("Search model loaded", model=model_name)
    return model


def _load_for_retrieval(load: Any, model_name: str, device: str) -> Any:
    """Load a model; the Jina ones require a default task, others may refuse it.

    Under limits no program of a model runs but of those that KT offers itself.
    """
    offered = {preset["model"] for preset in ST_PRESETS.values()}
    trusted = current_limits() is None or model_name in offered
    if not trusted and Path(model_name).is_dir():
        raise ClosedPathError(f"A model in a folder may run a program: {model_name}")
    options = {"device": device, "trust_remote_code": trusted}
    # Weights in the other format are a program too.
    weights = {} if trusted else {"use_safetensors": True}
    tasked = {"default_task": "retrieval", **weights}
    try:
        return load(model_name, model_kwargs=tasked, **options)
    except TypeError as error:
        if "default_task" not in str(error):
            raise
        return load(model_name, model_kwargs=weights, **options)


class SentenceTransformerEmbedder(BaseEmbedder):
    """Provide configurable SentenceTransformer embeddings."""

    def __init__(
        self,
        model_name: str = "google/embeddinggemma-300m",
        dimensions: int | None = None,
        device: str = "cpu",
    ):
        load_torch_openmp()
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise ImportError(
                "sentence-transformers is required. "
                "Install: pip install sentence-transformers"
            )

        self.model_name = model_name
        load = partial(_load_for_retrieval, SentenceTransformer, model_name, device)
        # One that was loaded without limits is not for who has some.
        key = ("sentence-transformer", model_name, device, current_limits() is None)
        self._model = partial(
            MODELS.use, key, keeping_limits(partial(_loaded, load, model_name))
        )
        self._truncate_dim = dimensions
        with self._model() as model:
            # Probe models whose dimension accessor is unavailable.
            auto_dim = model.get_sentence_embedding_dimension()
            if auto_dim is None:
                auto_dim = model.encode(["test"]).shape[1]
        self.dimensions = dimensions or auto_dim

    def encode(self, texts: list[str]) -> np.ndarray:
        with self._model() as model:
            vecs = model.encode(texts, normalize_embeddings=True)
        if self._truncate_dim and vecs.shape[1] > self._truncate_dim:
            vecs = vecs[:, : self._truncate_dim]
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            norms[norms == 0] = 1
            vecs = vecs / norms
        return vecs.astype(np.float32)


class APIEmbedder(BaseEmbedder):
    """Use an OpenAI-compatible HTTP embeddings endpoint."""

    def __init__(
        self,
        api_key: str,
        model: str = "text-embedding-3-small",
        base_url: str = DEFAULT_API_URL,
        dimensions: int | None = None,
    ):
        self._client = client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=30.0,
        )
        self._service = self.provider_name = _host_of(base_url)
        self._model = self.model_name = model
        self.dimensions = dimensions or 1536
        self._request_dims = dimensions

    def encode(self, texts: list[str]) -> np.ndarray:
        body: dict[str, Any] = {
            "input": texts,
            "model": self._model,
        }
        if self._request_dims:
            body["dimensions"] = self._request_dims

        with refusals_of(self._service, self._model):
            resp = self._client.post("/embeddings", json=body)
            resp.raise_for_status()
        try:
            answer = resp.json()
            self.unrecorded += _tokens_of(answer)
            rows = sorted(answer["data"], key=lambda row: row["index"])
            vecs = [row["embedding"] for row in rows]
        except (ValueError, KeyError, TypeError) as exc:
            raise EmbeddingRefusedError(Refusal("address", self._service)) from exc

        result = np.array(vecs, dtype=np.float32)
        if self.dimensions == 0:
            self.dimensions = result.shape[1]
        return result


def _tokens_of(answer: Any) -> int:
    """The tokens an answer of an embeddings endpoint says it took."""
    usage = answer.get("usage") if isinstance(answer, dict) else None
    usage = usage if isinstance(usage, dict) else {}
    count = usage.get("prompt_tokens") or usage.get("total_tokens")
    return count if type(count) is int and count > 0 else 0


class NullEmbedder(BaseEmbedder):
    """Represent sessions where only keyword search is available."""

    dimensions = 0

    def encode(self, texts: list[str]) -> np.ndarray:
        raise RuntimeError(
            "No embedding model configured. "
            "Use keyword search (mode='fts') or configure an embedding provider."
        )


MODEL2VEC_PRESETS: dict[str, dict[str, Any]] = {
    # Compact static models trade retrieval quality for size and latency.
    "tiny": {"model": "minishlab/potion-base-2M"},  # 64 dimensions, about 2 MB
    "base": {"model": "minishlab/potion-base-8M"},  # 256 dimensions, about 8 MB
    "retrieval": {"model": "minishlab/potion-retrieval-32M"},  # 512 dimensions
    # Matryoshka dimensions support smaller indexes without changing models.
    "best": {
        "model": "sentence-transformers/static-retrieval-mrl-en-v1",
    },
    "multilingual": {
        "model": "minishlab/potion-multilingual-128M",  # 101 languages
    },
    "multilingual-best": {
        "model": "sentence-transformers/static-similarity-mrl-multilingual-v1",
    },  # 51 languages
    "science": {"model": "minishlab/potion-science-32M"},  # arXiv and PubMed
}

ST_PRESETS: dict[str, dict[str, Any]] = {
    "tiny": {
        "model": "ibm-granite/granite-embedding-30m-english",  # 512-token context
    },
    "small": {
        "model": "ibm-granite/granite-embedding-small-english-r2",  # 8K context
    },
    "base": {
        "model": "Alibaba-NLP/gte-modernbert-base",  # 8K context
    },
    "nomic": {
        "model": "nomic-ai/nomic-embed-text-v1.5",  # 8K Matryoshka model
    },
    "gemma": {
        "model": "google/embeddinggemma-300m",  # multilingual, 2K context
    },
    "multilingual": {
        "model": "Alibaba-NLP/gte-multilingual-base",  # 70+ languages, 8K context
    },
}

DEFAULT_M2V_MODEL = "sentence-transformers/static-similarity-mrl-multilingual-v1"
DEFAULT_ST_MODEL = "Alibaba-NLP/gte-modernbert-base"
DEFAULT_API_MODEL = "text-embedding-3-small"


def _resolve_preset(
    model: str, presets: dict[str, dict[str, Any]]
) -> dict[str, Any] | None:
    """Resolve an ``@preset`` reference, returning ``None`` when unknown."""
    if model.startswith("@"):
        name = model[1:]
        if name in presets:
            return presets[name]
        logger.warning("Unknown embedding preset", preset=name)
    return None


def _detect_best_provider() -> str:
    """Detect the best available embedding provider.

    Prefer Model2Vec, then SentenceTransformers, then keyword-only search.
    """
    try:
        import model2vec  # noqa: F401

        return "model2vec"
    except ImportError:
        pass
    load_torch_openmp()
    try:
        import sentence_transformers  # noqa: F401

        return "sentence-transformer"
    except ImportError:
        pass
    return "none"


def list_embedding_presets() -> dict[str, dict[str, dict[str, Any]]]:
    """Return all available presets grouped by provider."""
    return {"model2vec": MODEL2VEC_PRESETS, "sentence-transformer": ST_PRESETS}


def session_embedding(store: Any, config: Any = None) -> dict[str, Any]:
    """The embedding settings a session is searched with.

    Those of the creature's config, else those its vectors were made with, unless only
    the file of the session names their address. Under
    limits the session file does not say which key goes to which address.
    """
    if chosen := history_embedding(config) or model_of(store.path):
        return chosen
    try:
        saved = store.state.get("embedding_config")
    except Exception as e:
        logger.warning("Saved embedding settings unreadable", error=str(e))
        saved = None
    if isinstance(saved, dict) and may_search_with(store, saved):
        return saved if current_limits() is None else without_env_vars(saved)
    return {"provider": "auto"}


def configured_model(config: Any) -> str:
    """The model name a provider-specific embedding config stands for, or empty."""
    if not isinstance(config, dict):
        return ""
    match config.get("provider"):
        case "model2vec":
            presets, default = MODEL2VEC_PRESETS, DEFAULT_M2V_MODEL
        case "sentence-transformer":
            presets, default = ST_PRESETS, DEFAULT_ST_MODEL
        case "api":
            presets, default = {}, DEFAULT_API_MODEL
        case _:
            return ""
    model = config.get("model") or default
    preset = _resolve_preset(model, presets) if presets else None
    return preset["model"] if preset else model


def create_embedder(config: dict[str, Any] | None = None) -> BaseEmbedder:
    """Create an embedder from provider, model, dimension, and device settings.

    ``auto`` selects the best installed local provider. ``none`` or missing config
    returns :class:`NullEmbedder`; API providers may load their key from an
    environment variable. Legacy saved configs may contain a null model:
    missing, null and empty model names select the provider's default.
    """
    if not config:
        return NullEmbedder()
    config = filled_options(config)[0]

    provider = config.get("provider", "auto")

    if provider == "auto":
        provider = _detect_best_provider()

    match provider:
        case "model2vec":
            model = config.get("model") or DEFAULT_M2V_MODEL
            preset = _resolve_preset(model, MODEL2VEC_PRESETS)
            if preset:
                model = preset["model"]
            return Model2VecEmbedder(model_name=model)

        case "sentence-transformer":
            model = config.get("model") or DEFAULT_ST_MODEL
            dims = config.get("dimensions")
            device = config.get("device", "cpu")
            preset = _resolve_preset(model, ST_PRESETS)
            if preset:
                model = preset["model"]
                dims = dims or preset.get("dimensions")
            return SentenceTransformerEmbedder(
                model_name=model, dimensions=dims, device=device
            )

        case "api":
            api_key = config.get("api_key", "")
            base_url = config.get("base_url") or DEFAULT_API_URL
            api_key_env = config.get("api_key_env") or "OPENAI_API_KEY"
            if not api_key:
                api_key = os.environ.get(api_key_env, "")
            if not api_key:
                raise EmbeddingRefusedError(
                    Refusal("no_key", _host_of(base_url)),
                    f"Give api_key, or set the environment variable {api_key_env}.",
                )
            return APIEmbedder(
                api_key=api_key,
                model=config.get("model") or DEFAULT_API_MODEL,
                base_url=base_url,
                dimensions=config.get("dimensions"),
            )

        case "none":
            return NullEmbedder()

        case _:
            logger.warning("Unknown embedding provider, using none", provider=provider)
            return NullEmbedder()
