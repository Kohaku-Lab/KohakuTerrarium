"""Torch's own OpenMP library comes first on Windows, and nowhere else."""

import builtins
import ctypes
import importlib.util
import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.session.search.models import embedding, torch_openmp


@pytest.fixture
def torch(tmp_path, monkeypatch):
    """An installed torch that was not imported yet; ``loaded`` lists the libraries."""
    package = tmp_path / "torch"
    (package / "lib").mkdir(parents=True)
    library = package / "lib" / "libiomp5md.dll"
    library.write_bytes(b"")
    made = SimpleNamespace(library=library, loaded=[])
    spec = SimpleNamespace(origin=str(package / "__init__.py"))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delitem(sys.modules, "torch", raising=False)
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda name: spec if name == "torch" else None
    )
    monkeypatch.setattr(ctypes, "WinDLL", made.loaded.append, raising=False)
    return made


def test_the_library_of_torch_is_loaded_without_importing_torch(torch):
    assert torch_openmp.load_torch_openmp() is True
    assert torch.loaded == [str(torch.library)]
    assert "torch" not in sys.modules


def test_nothing_is_loaded_where_it_cannot_help(torch, monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", object())
    assert torch_openmp.load_torch_openmp() is False
    monkeypatch.delitem(sys.modules, "torch")
    monkeypatch.setattr(sys, "platform", "linux")
    assert torch_openmp.load_torch_openmp() is False
    monkeypatch.setattr(sys, "platform", "win32")
    torch.library.unlink()
    assert torch_openmp.load_torch_openmp() is False
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    assert torch_openmp.load_torch_openmp() is False
    assert torch.loaded == []


def test_a_library_that_does_not_load_stops_nothing(torch, monkeypatch):
    def broken(path):
        raise OSError("not a library")

    monkeypatch.setattr(ctypes, "WinDLL", broken)
    assert torch_openmp.load_torch_openmp() is False


@pytest.mark.parametrize(
    "use", [embedding.SentenceTransformerEmbedder, embedding._detect_best_provider]
)
def test_it_comes_before_sentence_transformers(torch, monkeypatch, use):
    seen = []
    real = builtins.__import__

    def importing(name, *args, **kwargs):
        if name in ("model2vec", "sentence_transformers"):
            seen.append((name, len(torch.loaded)))
            raise ImportError(name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", importing)
    try:
        use()
    except ImportError:
        pass
    assert ("sentence_transformers", 1) in seen
