"""Small Live2D resource exports shared by store and HTTP workflows."""

import inspect
import io
import json
import zipfile

import pytest
from PIL import Image

from examples.packages.live2d_pet.kt_live2d import node as node_code
from examples.packages.live2d_pet.kt_live2d.model_adapters import (
    DEEPSEEK_EXPRESSIONS,
    DEEPSEEK_WORK,
    DRAGON_EXPRESSIONS,
    DRAGON_MOTIONS,
)


class _Node:
    """The package's own functions beside the creatures, in this process."""

    def __init__(self, engine):
        self._engine = engine

    async def call(self, function, /, **args):
        answer = getattr(node_code, function)(self._engine, **args)
        return await answer if inspect.isawaitable(answer) else answer


@pytest.fixture
def pet_node():
    """What the routes of the package ask, for an engine."""
    return _Node


@pytest.fixture
def model_zip(tmp_path):
    """Small exported asset files; real Cubism validation has separate coverage."""
    image = io.BytesIO()
    Image.new("RGBA", (16, 32), (180, 100, 30, 120)).save(image, format="PNG")
    entries = {
        "fish.model3.json": json.dumps(
            {
                "Version": 3,
                "FileReferences": {
                    "Moc": "fish.moc3",
                    "Physics": "fish.physics3.json",
                    "Textures": ["texture.png"],
                },
            }
        ).encode(),
        "fish.moc3": b"MOC3" + bytes(100),
        "fish.physics3.json": b'{"Version":3}',
        "texture.png": image.getvalue(),
        "NOTICE.txt": b"Keep the supplied notice.",
        "unrelated.html": b"<script>bad()</script>",
    }
    entries.update(
        {
            f"Exp3/{name}.exp3.json": b'{"Parameters":[]}'
            for name in DEEPSEEK_EXPRESSIONS
        }
    )
    entries.update(
        {
            name: b'{"Curves":[],"Meta":{"Duration":1}}'
            for name in (*DEEPSEEK_WORK, "Animation/IDLE.motion3.json")
        }
    )

    dragon = {
        "kohaku.model3.json": json.dumps(
            {
                "Version": 3,
                "FileReferences": {
                    "Moc": "kohaku.moc3",
                    "Physics": "kohaku.physics3.json",
                    "Textures": ["texture.png"],
                },
            }
        ).encode(),
        "kohaku.moc3": b"MOC3" + bytes(100),
        "kohaku.physics3.json": b'{"Version":3}',
        "texture.png": image.getvalue(),
        **{f"{name}.exp3.json": b'{"Parameters":[]}' for name in DRAGON_EXPRESSIONS},
        **{name: b'{"Curves":[],"Meta":{"Duration":1}}' for name in DRAGON_MOTIONS},
    }

    def write(changes=None, model="deepseek", **metadata):
        source = tmp_path / "model.zip"
        values = {**(dragon if model == "dragon" else entries), **(changes or {})}
        manifest_name = (
            "kohaku.model3.json" if model == "dragon" else "fish.model3.json"
        )
        if metadata:
            manifest = json.loads(values[manifest_name])
            values[manifest_name] = json.dumps({**manifest, **metadata}).encode()
        with zipfile.ZipFile(source, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in values.items():
                if data is not None:
                    archive.writestr(f"export/{name}", data)
        return source

    return write
