"""The folder rights of a caller who may use every folder."""

from kohakuterrarium.api.auth.host_paths import HostPaths
from kohakuterrarium.api.caller.work_folders import WorkFolders

ALL_PATHS = HostPaths(everything=True)
ALL_FOLDERS = WorkFolders(ALL_PATHS)
