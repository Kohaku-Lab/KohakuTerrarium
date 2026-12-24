"""Whether a package, a creature or a recipe can be used, told by file and line."""

from kohakuterrarium.package_check.check import Checked, check, is_package
from kohakuterrarium.package_check.fault import Fault

__all__ = ["Checked", "Fault", "check", "is_package"]
