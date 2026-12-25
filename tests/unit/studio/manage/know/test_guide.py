"""``studio/manage/know/guide.py``: the documentation, listed, searched and read."""

import os
import re

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.identity.ui_prefs import save_prefs
from kohakuterrarium.studio.manage.know import guide

LANGUAGES = ("en", "zh-TW", "zh-CN")


@pytest.fixture
def docs(tmp_path, monkeypatch):
    """A documentation of two languages; the second has one page of three."""
    pages = {
        "en/guides/README.md": "# Guides\n\nteapot teapot teapot\n",
        "en/guides/tea.md": (
            '---\ntitle: "Tea: a drink"\nsummary: How tea is made.\n---\n\n# Tea\n\n'
            "Take water.\n\n## Where to set it\n\n| To do | Web |\n|---|---|\n"
            "| The pot | Kitchen → **Teapot** |\n\nMore words.\n\n## Black tea\n\n"
            "Leaves.\n\n```sh\n# not a heading\n```\n\n### With milk\n\nMilk last.\n"
        ),
        "en/concepts/deep/water.md": "# Water\n\nWet, never boiled twice.\n",
        "en/dev/secret.md": "# For developers\n\nteapot\n",
        "zh-TW/guides/tea.md": (
            "---\ntitle: 茶\nsummary: 怎麼泡茶。\n---\n\n# 茶\n\n## 在哪裡設定\n\n"
            "| 要做的事 | 網頁 |\n|---|---|\n| 茶壺 | 廚房 |\n"
        ),
    }
    for name, text in pages.items():
        file = tmp_path / "docs" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    monkeypatch.setattr(guide, "docs_root", lambda: tmp_path / "docs")
    return tmp_path / "docs"


def test_the_list_has_title_and_summary_and_leaves_out_dev(docs):
    listed = guide.contents("en")
    assert "- tea: Tea: a drink. How tea is made." in listed
    assert "concepts/deep/water" in listed and "secret" not in listed
    assert "Water" in guide.read("en", "concepts")


def test_a_page_is_read_in_the_users_language_and_in_english_without_one(docs):
    assert guide.read("zh-TW", "tea").startswith("# 茶")
    assert guide.read("zh-TW", "water").startswith("# Water")
    for name in ("guides/tea", "tea.md", "../guides/tea.md"):
        assert guide.find("en", name).title == "Tea: a drink"
    with pytest.raises(NotFoundError, match="'coffee'"):
        guide.read("en", "coffee")


def test_one_heading_is_read_with_those_below_it(docs):
    text = guide.read("en", "tea#black-tea")
    assert text.startswith("## Black tea") and "Milk last." in text
    assert "# not a heading" in text and "Take water." not in text
    with pytest.raises(NotFoundError, match="Black tea, With milk"):
        guide.read("en", "tea#green")


def test_an_english_heading_is_read_in_the_language_of_the_user(docs):
    """A search finds English sections too, whose names the translation has not."""
    text = guide.read("zh-TW", "tea#Black tea")
    assert text.startswith("## Black tea"), "the translation lacks a heading"
    file = docs / "zh-TW/guides/tea.md"
    more = "\n## 紅茶\n\n茶葉。\n\n### 加奶\n\n奶最後放。\n"
    file.write_text(file.read_text(encoding="utf-8") + more, encoding="utf-8")
    assert guide.read("zh-TW", "tea#Black tea").startswith("## 紅茶\n\n茶葉。")
    assert guide.read("zh-TW", "tea#加奶").startswith("### 加奶")
    with pytest.raises(NotFoundError, match="在哪裡設定, 紅茶"):
        guide.read("zh-TW", "tea#green")


def test_a_long_page_says_how_to_read_on(docs, monkeypatch):
    monkeypatch.setattr(guide, "PAGE_CHARS", 60)
    text = guide.read("en", "tea")
    assert text.startswith("# Tea") and "Leaves." not in text
    assert "at='guide/tea#HEADING'" in text and "- Black tea" in text


def test_where_to_set_gives_only_the_table(docs):
    assert guide.where_to_set("en", "tea").splitlines()[-1].endswith("**Teapot** |")
    assert "| 茶壺 | 廚房 |" in guide.where_to_set("zh-TW", "tea")
    assert guide.where_to_set("en", "water") == ""


@pytest.mark.parametrize("language", LANGUAGES)
def test_with_the_page_open_a_table_tells_only_the_ways_of_the_page(language):
    whole = guide.where_to_set(language, "serving").splitlines()
    page = guide.where_to_set(language, "serving", page_only=True).splitlines()
    assert 3 < len(page) < len(whole) and not any("`kt " in row for row in page)


def test_a_search_finds_the_section_and_other_languages(docs):
    text, page = guide.search("en", "How do I set the teapots?")
    found = text.splitlines()
    assert page == "tea"
    assert found[1].startswith("- tea#Where to set it: Tea: a drink.")
    assert not any("README" in line or "secret" in line for line in found)
    # One that fits better than the table brings its text, in the language of the user.
    assert "Milk last." in guide.search("en", "black tea with milk")[0]
    assert "- tea" in guide.search("zh-TW", "茶壺在哪裡")[0]
    assert "- concepts/deep/water: Water" in guide.search("zh-TW", "boiled")[0]
    none, page = guide.search("en", "zebra")
    assert none.startswith("No page has these words.") and page == ""


def test_a_changed_page_is_read_again(docs):
    assert "Oolong" not in guide.read("en", "tea")
    file = docs / "en/guides/tea.md"
    before = file.stat().st_mtime_ns
    file.write_text("# Oolong\n", encoding="utf-8")
    os.utime(file, ns=(before + 10**9, before + 10**9))
    assert "Oolong" in guide.read("en", "tea")


def test_the_language_is_the_one_of_the_page():
    save_prefs({"kt-locale": "ja"})
    assert guide.language_of_user(None) == "en"
    save_prefs({"kt-locale": "zh-CN"})
    assert guide.language_of_user(None) == "zh-CN"


def test_without_documentation_it_says_so(tmp_path, monkeypatch):
    package = tmp_path / "lib" / "site-packages" / "kohakuterrarium"
    package.mkdir(parents=True)
    monkeypatch.setattr(guide.kohakuterrarium, "__file__", str(package / "x.py"))
    assert guide.docs_root() is None
    with pytest.raises(NotFoundError, match="without its documentation"):
        guide.contents("en")
    (package / "bundled_docs" / "en" / "guides").mkdir(parents=True)
    assert guide.docs_root() == package / "bundled_docs"


@pytest.mark.parametrize(
    ("asked", "page"),
    [
        ("add a model", "models-and-keys"),
        ("why does it ask before every change", "asking-before-changes"),
        ("use it from my phone", "use-from-outside"),
        ("where are my old sessions", "sessions"),
        ("second machine", "laboratory"),
        ("install a package", "packages"),
        ("what does it cost", "cost"),
        ("turn a tool off", "plugins"),
        ("make my own creature", "creatures"),
        ("how long are log files kept", "settings"),
        ("why did it stop", "sessions"),
        ("the file was damaged", "sessions"),
        ("dragon girl", "settings"),
        ("compaction model", "sessions"),
        ("live screen", "computer-use"),
        ("does it go on when I close the window", "sessions"),
        ("can I recover a deleted session", "sessions"),
        ("training privacy", "models-and-keys"),
        ("two creatures together", "terrariums"),
        ("text too small", "settings"),
        ("費用", "cost"),
        ("關掉視窗", "sessions"),
        ("刪掉 救回", "sessions"),
        ("拿去訓練", "models-and-keys"),
        ("讓兩隻一起做", "terrariums"),
        ("字太小", "settings"),
        ("為什麼它停了", "sessions"),
        ("生物的圖片", "settings"),
        ("看得到我的螢幕嗎", "computer-use"),
        ("手機", "use-from-outside"),
    ],
)
def test_the_documentation_answers_what_newcomers_ask(asked, page):
    language = "en" if asked.isascii() else "zh-TW"
    first = guide.search(language, asked)[0].splitlines()[1:4]
    assert any(line[2:].split(":")[0].split("#")[0] == page for line in first), first


def test_the_page_whose_settings_follow_is_the_one_tagged_with_the_word():
    assert guide.search("en", "connect my phone")[1] == "use-from-outside"
    assert guide.search("en", "how long are log files kept")[1] == "settings"


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_page_has_a_title_and_a_summary(language):
    for page in guide.pages(language).values():
        assert page.title and page.summary, page.path


def test_the_page_knows_what_has_no_translation():
    """``platform/links/guide.js`` opens these in English."""
    frontend = guide.docs_root().parent / "src/kohakuterrarium-frontend/src"
    script = (frontend / "platform/links/guide.js").read_text("utf-8")
    listed = re.search(r"ENGLISH_ONLY = \[(.*?)\]", script, re.S)[1]
    for language in ("zh-TW", "zh-CN"):
        folder = guide.docs_root() / language
        missing = {p for p in guide.pages("en") if not (folder / f"{p}.md").exists()}
        assert set(re.findall(r'"([^"]+)"', listed)) == missing
