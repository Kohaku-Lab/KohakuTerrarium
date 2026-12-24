"""The head and the body of a Markdown document of a skill, however it was saved."""

import pytest

from kohakuterrarium.skill_docs import (
    load_skill_doc,
    load_skill_docs_from_dir,
    parse_frontmatter,
)


@pytest.mark.parametrize(
    "text, head, body",
    [
        ("# Heading\n\nbody", {}, "# Heading\n\nbody"),
        ("---\nname: bash\n---\n\n# Bash", {"name": "bash"}, "# Bash"),
        ("\ufeff---\nname: x\n---\nbody", {"name": "x"}, "body"),
        ("---\r\nname: y\r\n---\r\nbody\r\nmore", {"name": "y"}, "body\nmore"),
        ("---\nname: z\nnever closed", {}, "---\nname: z\nnever closed"),
        # a broken head costs the head, not the document
        ("---\nname: : : broken\n  bad indent\n---\nbody", {}, "body"),
        ("---\njust a string\n---\nbody", {}, "body"),
    ],
)
def test_the_head_is_split_from_the_body(text, head, body):
    assert parse_frontmatter(text) == (head, body)


def test_every_field_of_the_head_is_kept_where_it_belongs(tmp_path):
    path = tmp_path / "read.md"
    path.write_text(
        "---\nname: reader\ndescription: Reads\ncategory: builtin\ntags: file\n"
        "license: MIT\nallowed-tools: [bash]\nown_key: 1\n---\nbody",
        encoding="utf-8",
    )
    doc = load_skill_doc(path)
    assert (doc.name, doc.description, doc.category) == ("reader", "Reads", "builtin")
    assert (doc.tags, doc.content) == (["file"], "body")
    assert doc.standard == {"license": "MIT", "allowed-tools": ["bash"]}
    assert doc.extra == {"own_key": 1}
    assert doc.raw_frontmatter.keys() >= {"name", "license", "own_key"}


def test_a_folder_gives_what_can_be_read_of_it(tmp_path):
    (tmp_path / "plain.md").write_text("no head", encoding="utf-8")
    (tmp_path / "latin.md").write_bytes(b"caf\xe9")
    (tmp_path / "folder.md").mkdir()
    (tmp_path / "other.txt").write_text("not one", encoding="utf-8")
    docs = load_skill_docs_from_dir(tmp_path)
    assert set(docs) == {"plain", "latin"}
    assert docs["latin"].content.startswith("caf")
    assert load_skill_doc(tmp_path / "folder.md") is None
    assert load_skill_doc(tmp_path / "missing.md") is None
    assert load_skill_docs_from_dir(tmp_path / "missing") == {}
