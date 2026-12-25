"""Which commands of the keeper and the trial run without a question."""

import pytest

from kohakuterrarium.studio.raising.keeper.within import stays_in


@pytest.fixture
def folders(tmp_path):
    creature, trial = tmp_path / "creatures" / "tea", tmp_path / "trials" / "t 1"
    creature.mkdir(parents=True)
    trial.mkdir(parents=True)
    return creature, trial


@pytest.mark.parametrize(
    ("command", "stays"),
    [
        ("python sort.py bills.csv > out.txt 2>/dev/null", True),
        ("rows = open('bills.csv').read(); print(3/4, 'a/b', r'\\d+')", True),
        ("curl https://example.com/etc/x -o x.json", True),
        ("print(sum([1, 2])); x = [*range(3)]; '...'", True),
        ("open(r'{trial}/bills.csv')", True),
        ("cat '{trial}/bills.csv' '{creature}/config.yaml'", True),
        ("cat ../other/bills.csv", False),
        ("ls ..", False),
        ("cat x/../../bills.csv", False),
        ("cat '{trial}/../notes'", False),
        ("cat '{trial}2/bills.csv'", False),
        ("rm -r ~/notes", False),
        ("cat $HOME/.ssh/id", False),
        ("Path.home().iterdir()", False),
        ("cat {outside}/secret.txt", False),
        ("pip install pandas", False),
        ("python -m pip install pandas", False),
    ],
)
def test_a_command_stays_until_it_names_another_place(folders, command, stays):
    creature, trial = folders
    command = (
        command.replace("{trial}", trial.as_posix())
        .replace("{creature}", str(creature))
        .replace("{outside}", creature.parent.as_posix())
    )
    assert stays_in(command, trial, folders) is stays
    # The same command elsewhere is asked about, unless it enters one of them first.
    assert not stays_in(command, trial.parent, folders)
    assert stays_in(f'cd "{trial}" && {command}', trial.parent, folders) is stays
    assert not stays_in(f"cd /tmp && {command}", trial, folders)
