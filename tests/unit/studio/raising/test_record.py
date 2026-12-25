"""What Studio remembers of a creature outlasts the end of KT."""

from kohakuterrarium.studio.raising.record import Raised, Records


def test_a_record_comes_back_as_it_was(tmp_path):
    """The keeper compares ``heard`` with the turns of the trial after a restart too."""
    kept = Records.at(tmp_path / "sessions")
    one = kept.of(tmp_path / "creatures" / "bird")
    one.trial, one.heard, one.works_in = "a.kohakutr", 3, str(tmp_path)
    kept.save()
    back = Records.at(tmp_path / "sessions").of(tmp_path / "creatures" / "bird")
    again = Raised(one.folder, trial="a.kohakutr", heard=3, works_in=str(tmp_path))
    assert back == again
