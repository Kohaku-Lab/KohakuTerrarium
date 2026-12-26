"""Chinese as a person of the page's language writes it, whatever the model wrote."""

import pytest

from kohakuterrarium.llm.voice.written.chinese import in_script_of, with_gaps


@pytest.mark.parametrize(
    ("language", "heard", "written"),
    [
        ("zh-TW", "这个文件里面没有图", "這個文件裡面沒有圖"),
        ("zh-TW", "台灣的后里很遠", "台灣的后里很遠"),
        ("zh-TW", "要怎么做,先看看", "要怎麼做，先看看"),
        ("zh-TW", "改成 8080,然後 revert,再看", "改成 8080，然後 revert，再看"),
        ("zh-CN", "這個檔案裡沒有圖", "这个档案里没有图"),
        ("zh-TW", "f(a,b) 在 1,000 行", "f(a,b) 在 1,000 行"),
        ("ja", "国の図書館", "国の図書館"),
        ("en", "rebase, then push", "rebase, then push"),
    ],
)
def test_the_characters_and_marks(language: str, heard: str, written: str):
    assert in_script_of(heard, language) == written


@pytest.mark.parametrize(
    ("heard", "written"),
    [
        ("把Docker的port改成8080", "把 Docker 的 port 改成 8080"),
        ("先 git merge 再說", "先 git merge 再說"),
        ("看store.py。", "看 store.py。"),
    ],
)
def test_the_gaps_between_the_letters(heard: str, written: str):
    assert with_gaps(heard) == written
