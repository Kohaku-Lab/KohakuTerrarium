"""A computer whose emulator and ADB server are :class:`FakeAndroid`."""

import pytest

from tests.helpers.computer.fake_android import fake_android_place, use_fake_android


@pytest.fixture
async def android(monkeypatch, tmp_path):
    fake = use_fake_android(monkeypatch, tmp_path)
    yield fake
    fake.end()


@pytest.fixture
def place(android, tmp_path):
    return fake_android_place(tmp_path)
