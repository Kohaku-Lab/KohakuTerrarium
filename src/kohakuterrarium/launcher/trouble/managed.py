"""What a person does with the package manager of a KT whose commands KT does not know."""

from kohakuterrarium.launcher.package_install import PackageInstall
from kohakuterrarium.launcher.trouble import words


def _said(package: PackageInstall, named: str, unnamed: str) -> str:
    sentence = named if package.called else unnamed
    return words.say(sentence, manager=package.called, package=package.package)


def update_there(package: PackageInstall) -> str:
    """That the package manager updates KT."""
    return _said(package, words.UPDATE_THERE, words.UPDATE_ELSEWHERE)


def repair_there(package: PackageInstall) -> str:
    """That the package manager repairs KT, by installing the package again."""
    return _said(package, words.REPAIR_THERE, words.REPAIR_ELSEWHERE)


def remove_there(package: PackageInstall) -> str:
    """That the package manager removes KT."""
    return _said(package, words.REMOVE_THERE, words.REMOVE_ELSEWHERE)


__all__ = ["remove_there", "repair_there", "update_there"]
