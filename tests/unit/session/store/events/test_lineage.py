"""Unit tests for :mod:`kohakuterrarium.session.store.events.lineage`."""

from kohakuterrarium.session.store.events.lineage import ROOT, LineageTree


def test_equal_paths_share_a_node_and_read_back():
    tree = LineageTree()
    path = ((1, 1), (2, 3))
    node = tree.node_for(path)
    assert tree.node_for(path) == node and tuple(tree.path_of(node)) == path
    assert tree.node_for(()) == ROOT and tuple(tree.path_of(ROOT)) == ()
    assert tree.node_for(path[:1]) != node


def test_a_restored_tree_goes_on_like_the_original():
    tree = LineageTree()
    first = tree.node_for(((1, 1), (2, 1)))
    copy = LineageTree()
    copy.add_nodes(tree.nodes)
    assert copy.node_for(((1, 1), (2, 1))) == first
    assert copy.node_for(((1, 1), (2, 2))) == tree.node_for(((1, 1), (2, 2)))


def test_the_newest_branch_that_fits_its_parents_is_selected():
    tree = LineageTree()
    rows = [
        (1, 1, ROOT),
        (2, 1, tree.node_for(((1, 1),))),
        (1, 2, ROOT),
        (2, 2, tree.node_for(((1, 2),))),
        (2, 3, tree.node_for(((1, 1),))),
    ]
    assert tree.select_branches(rows, None) == {1: 2, 2: 2}
    assert tree.select_branches(rows, {1: 1}) == {1: 1, 2: 3}
