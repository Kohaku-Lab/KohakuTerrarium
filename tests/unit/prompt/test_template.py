"""Fragments a prompt includes by name or by path."""

import os

import pytest
from jinja2 import TemplateNotFound

from kohakuterrarium.prompt import template
from kohakuterrarium.prompt.template import PackagePromptLoader, render_template


def test_values_are_not_escaped_and_a_missing_one_is_empty():
    assert render_template("{{ v }}|{{ gone }}|", v="<a> & 'q'") == "<a> & 'q'||"


def test_a_changed_or_deleted_fragment_is_read_again(tmp_path):
    fragment = tmp_path / "part.md"
    fragment.write_text("v1", encoding="utf-8")
    source, _, current = PackagePromptLoader().get_source(None, str(fragment))
    assert source == "v1" and current()
    later = fragment.stat().st_mtime + 100
    os.utime(fragment, (later, later))
    assert not current()
    fragment.unlink()
    assert not current()


def test_a_name_of_two_packages_is_not_found_rather_than_one_of_them(monkeypatch):
    def twice(name):
        raise ValueError(f"fragment {name!r} defined in 2 packages")

    monkeypatch.setattr(template, "resolve_package_prompt", twice)
    with pytest.raises(TemplateNotFound, match="2 packages"):
        PackagePromptLoader().get_source(None, "git-safety")
