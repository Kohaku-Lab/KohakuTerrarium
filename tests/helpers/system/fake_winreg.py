"""The ``winreg`` functions KT calls for the start at login, over a dictionary."""

from contextlib import contextmanager


class FakeWinreg:
    HKEY_CURRENT_USER = "HKCU"
    KEY_READ, KEY_SET_VALUE = "read", "write"
    REG_SZ, REG_BINARY, REG_DWORD = 1, 3, 4

    def __init__(self) -> None:
        self.keys: dict[str, dict[str, tuple]] = {}

    @contextmanager
    def OpenKey(self, hive, path, _reserved=0, access=KEY_READ):
        assert hive == self.HKEY_CURRENT_USER
        if path not in self.keys:
            raise FileNotFoundError(path)
        yield self.keys[path], access

    @contextmanager
    def CreateKeyEx(self, hive, path, _reserved=0, access=KEY_READ):
        assert hive == self.HKEY_CURRENT_USER
        yield self.keys.setdefault(path, {}), access

    def DeleteKey(self, hive, path):
        assert hive == self.HKEY_CURRENT_USER
        if path not in self.keys:
            raise FileNotFoundError(path)
        del self.keys[path]

    def SetValueEx(self, key, name, _reserved, kind, value):
        assert key[1] == self.KEY_SET_VALUE
        key[0][name] = (value, kind)

    def DeleteValue(self, key, name):
        assert key[1] == self.KEY_SET_VALUE
        if name not in key[0]:
            raise FileNotFoundError(name)
        del key[0][name]

    def QueryValueEx(self, key, name):
        if name not in key[0]:
            raise FileNotFoundError(name)
        return key[0][name]

    def QueryInfoKey(self, key):
        return 0, len(key[0]), 0

    def EnumValue(self, key, index):
        name = list(key[0])[index]
        return name, *key[0][name]
