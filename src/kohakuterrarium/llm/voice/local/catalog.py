"""The models for one's own computer, as files of a fixed version."""

import os
from dataclasses import dataclass

_HOST = "https://huggingface.co"
_GB = 1_000_000_000


@dataclass(frozen=True)
class LocalModel:
    """One model: where its file is, what it may be used for, and what it is good at.

    ``languages`` are those it was made for, ``memory`` is what it needs while it runs.
    """

    id: str
    name: str
    maker: str
    repo: str
    revision: str
    file: str
    sha256: str
    size: int
    licence: str
    memory: int
    languages: tuple[str, ...] = ()

    @property
    def url(self) -> str:
        # The variable by which every program of Hugging Face takes a mirror.
        host = (os.environ.get("HF_ENDPOINT") or _HOST).rstrip("/")
        return f"{host}/{self.repo}/resolve/{self.revision}/{self.file}"

    @property
    def page(self) -> str:
        return f"{_HOST}/{self.repo}"


MODELS = (
    LocalModel(
        "qwen3-asr-0.6b-zh-tw",
        "Qwen3-ASR 0.6B Taiwan",
        "Maxkuo",
        "Maxkuo/Qwen3-ASR-0.6B-zh-TW-GGUF",
        "a520190e2edf9d0065cfaed69318842addf9d5c6",
        "Qwen3-ASR-0.6B-zh-TW-Q8_0.gguf",
        "b8274f47d1024c54eb0436d98fffefa6ed933b9950db3b3baeb64e60889017b1",
        850_423_840,
        "CC BY-SA 4.0",
        int(1.3 * _GB),
        ("zh-TW", "en"),
    ),
    LocalModel(
        "qwen3-asr-0.6b",
        "Qwen3-ASR 0.6B",
        "Qwen",
        "handy-computer/Qwen3-ASR-0.6B-gguf",
        "7e7c69a577fa2725dfedbe34b5e999336e30a19b",
        "Qwen3-ASR-0.6B-Q8_0.gguf",
        "f081b2d5e23bd669d92cc331d722a8a0681943b8e6f34b48996fd5c319b5acd8",
        850_423_456,
        "Apache-2.0",
        int(1.3 * _GB),
    ),
    LocalModel(
        "breeze-asr-25",
        "Breeze ASR 25",
        "MediaTek Research",
        "handy-computer/Breeze-ASR-25-gguf",
        "c827f209c3fcb4956f49f9935ae04a0d88b7fae9",
        "Breeze-ASR-25-Q5_K_M.gguf",
        "c871fc811b33a16a5607c4d4166cfa2c0a1d359f7796e3da255e3e922f59139b",
        1_160_366_080,
        "Apache-2.0",
        int(1.6 * _GB),
        ("zh-TW", "en"),
    ),
    LocalModel(
        "whisper-large-v3-turbo",
        "Whisper large v3 turbo",
        "OpenAI",
        "ggerganov/whisper.cpp",
        "5359861c739e955e79d9a303bcbc70fb988958b1",
        "ggml-large-v3-turbo-q5_0.bin",
        "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2",
        574_041_195,
        "MIT",
        int(0.8 * _GB),
    ),
)

BY_ID = {model.id: model for model in MODELS}

__all__ = ["BY_ID", "MODELS", "LocalModel"]
