"""Rows of the list that are made of what older versions of KT have left."""

from kohakuterrarium.studio.persistence.session_index.entry import SessionIndexEntry
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY


def _entry(tmp_path, meta):
    path = tmp_path / "a.kohakutr.v3"
    path.touch()
    return SessionIndexEntry.from_meta(
        path=path, meta=meta, preview="", has_vector_index=False
    )


def test_who_started_it(tmp_path):
    mark = {"kind": "symbiont", "id": "s1", "name": "claude"}
    kept = SessionIndexEntry.from_dict(_entry(tmp_path, {"started_by": mark}).to_dict())
    assert kept.to_listing_dict()["started_by"] == "claude"
    # Made the user's own again, marked before the name was kept, never marked.
    for meta in ({"started_by": {}}, {"started_by": {"kind": "gem", "id": "r"}}, {}):
        assert _entry(tmp_path, meta).started_by == ""


def test_who_left_the_session_does_not_count(tmp_path):
    there = [{"name": "bob"}, {"name": "dave", "display_name": "Dee"}]
    meta = {"agents": ["bob", "carol", "dave"], MANIFEST_KEY: {"creatures": there}}
    assert _entry(tmp_path, meta).to_listing_dict()["creatures"] == ["bob", "Dee"]


def test_a_session_whose_lineage_is_a_list_is_listed(tmp_path):
    """Sessions of an earlier KT have ``[]`` there."""
    entry = _entry(tmp_path, {"lineage": []})
    assert (entry.parent_session_id, entry.fork_point) == (None, None)


def test_a_row_without_the_later_fields_is_read():
    words = "filename name preview config_path pwd config_type status last_active"
    row = dict.fromkeys(f"{words} created_at node_id".split(), "")
    row |= {"file_mtime": 1.0, "file_size": 1, "agents": [], "format_version": 1}
    entry = SessionIndexEntry.from_dict(row)
    assert (entry.terrarium_name, entry.kept_from, entry.forked_children) == (
        "",
        "",
        [],
    )
