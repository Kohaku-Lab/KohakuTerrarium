"""The TOML reader of the standard library, or its older self on Python 3.10."""

try:
    import tomllib
except ImportError:
    import tomli as tomllib

__all__ = ["tomllib"]
