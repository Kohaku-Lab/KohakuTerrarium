"""Other names that models give to the arguments of a tool.

A name holds only where the tool does not take it itself and the argument it
stands for was not given. Case, ``-`` and ``_`` make no difference.
"""

# Argument -> what models call it, for every tool that has the argument.
OTHER_NAMES: dict[str, tuple[str, ...]] = {
    "path": (
        "file_path",
        "file",
        "filename",
        "absolute_path",
        "relative_path",
        "target_file",
        "notebook_path",
        "directory",
        "dir",
        "folder",
    ),
    "old": ("old_string", "old_str", "old_text", "find", "search"),
    "new": ("new_string", "new_str", "new_text", "replace", "replacement"),
    "find": ("old", "old_string", "old_str", "old_text", "search"),
    "replace": ("new", "new_string", "new_str", "new_text", "replacement"),
    "new_source": ("source", "content"),
    "content": ("contents", "text", "file_text", "file_content"),
    "diff": ("patch", "unified_diff"),
    "command": ("cmd", "script", "shell_command"),
    "code": ("script", "source", "python_code"),
    "expression": ("code", "script", "javascript", "js"),
    "pattern": ("regex", "query", "glob", "glob_pattern", "search"),
    "glob": ("include", "file_pattern"),
    "ignore_case": ("case_insensitive", "i"),
    "offset": ("start_line", "line_start"),
    "limit": ("max_results", "head_limit", "max_matches", "num_lines"),
    "max_results": ("limit", "num_results", "count"),
    "k": ("limit", "max_results", "top_k", "num_results"),
    "depth": ("max_depth", "level"),
    "timeout": ("timeout_s", "timeout_seconds"),
    "timeout_s": ("timeout", "timeout_seconds"),
    "query": ("q", "search_query", "search_term"),
    "url": ("uri", "link", "href"),
    "uri": ("url",),
    "message": ("content", "text", "body", "msg"),
    "channel": ("channel_name",),
    "creature_id": ("creature", "id"),
    "config_path": ("config_ref", "config"),
    "job_id": ("id", "task_id", "job"),
    "drive_id": ("id", "drive"),
    "server": ("server_name",),
    "tool": ("tool_name",),
    "args": ("arguments", "input", "params", "parameters", "tool_args"),
    "task": ("prompt", "query", "instructions", "instruction", "message", "content"),
    "prompt": ("description", "text"),
    "actions": ("steps",),
    "steps": ("actions",),
    "run_in_background": ("background",),
}

# The same for a name that means this in one tool only.
OTHER_NAMES_OF: dict[str, dict[str, tuple[str, ...]]] = {
    "info": {"name": ("tool_name", "tool", "topic", "skill")},
    "skill": {"name": ("skill_name", "skill")},
    "memory": {
        "name": ("key", "note", "title"),
        "content": ("new", "new_string", "new_text", "value", "text"),
    },
    "scratchpad": {"key": ("name",), "value": ("content", "text")},
    # A name of a file beside the content is no file to read it from.
    "canvas": {"path": ()},
    "group_remove_node": {"creature_id": ("creature", "id", "name")},
    "group_control_node": {"creature_id": ("creature", "id", "name")},
    "mcp_call": {"tool": ("tool_name", "name")},
    "mcp_disconnect": {"server": ("server_name", "name")},
    "mcp_list_resources": {"server": ("server_name", "name")},
    "mcp_read_resource": {"server": ("server_name", "name")},
}

_WRITE = "It writes the whole file: use edit or multi_edit to change a part of one"
_RUN = (
    "It runs in the working folder: begin with a change of folder, or give full paths"
)
# Names of the folder a command should run in.
FOLDERS = ("cwd", "workdir", "working_directory", "working_dir", "directory")

# Arguments a tool does not have and may not pass over, because it would do
# something else than was meant; with what to do instead.
MEANS_MORE: dict[str, dict[str, str]] = {
    "write": dict.fromkeys(
        ("append", "mode", "old", "old_string", "old_str", "diff", "patch", "edits"),
        _WRITE,
    ),
    "bash": dict.fromkeys(FOLDERS, _RUN),
    "python": dict.fromkeys(FOLDERS, _RUN),
}

# Values of these that ask for nothing else than what the tool does.
MEANS_NOTHING = frozenset(
    {"", "false", "none", "null", ".", "./", "w", "write", "overwrite", "create"}
)
