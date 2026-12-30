"""Builtin tool parameter schemas.

Define native function-calling schemas for built-in tools.

Every registered built-in tool must have an entry so structured arguments are
preserved instead of falling back to a generic content string.
"""

_BUILTIN_SCHEMAS: dict[str, dict] = {
    "bash": {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "Shell command to execute"},
            "type": {
                "type": "string",
                "description": "Shell type (default: bash). Options: bash, zsh, sh, fish, pwsh",
            },
            "timeout": {
                "type": "number",
                "description": (
                    "End the command after it ran this many seconds (0 = never). "
                    "Unset, it moves to the background after 60 s."
                ),
            },
        },
        "required": ["command"],
    },
    "python": {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "Python code to execute"},
            "timeout": {
                "type": "number",
                "description": (
                    "End the code after this many seconds (0 = never). "
                    "Unset, it moves to the background after 60 s."
                ),
            },
        },
        "required": ["code"],
    },
    "read": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path to read"},
            "offset": {
                "type": "integer",
                "description": "First line to read (PDF: page; sound, video: second)",
            },
            "limit": {
                "type": "integer",
                "description": "Lines to read (PDF: pages; sound, video: seconds)",
            },
        },
        "required": ["path"],
    },
    "write": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path to write"},
            "content": {"type": "string", "description": "File content"},
        },
        "required": ["path", "content"],
    },
    "edit": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path to edit"},
            "old": {
                "type": "string",
                "description": "Exact text to find (search/replace mode)",
            },
            "new": {
                "type": "string",
                "description": "Replacement text (search/replace mode)",
            },
            "replace_all": {
                "type": "boolean",
                "description": "Replace all occurrences (default false)",
            },
            "diff": {
                "type": "string",
                "description": "Unified diff content (diff mode, alternative to old/new)",
            },
        },
        "required": ["path"],
    },
    "multi_edit": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path to edit"},
            "edits": {
                "type": "array",
                "description": "Ordered list of search/replace edits applied to one file",
                "items": {
                    "type": "object",
                    "properties": {
                        "old": {"type": "string", "description": "Exact text to find"},
                        "new": {"type": "string", "description": "Replacement text"},
                        "replace_all": {
                            "type": "boolean",
                            "description": "Replace all occurrences for this edit (default false)",
                        },
                    },
                    "required": ["old", "new"],
                },
            },
            "strict": {
                "type": "boolean",
                "description": "If true (default), any failed edit aborts the whole operation and leaves the file unchanged",
            },
            "best_effort": {
                "type": "boolean",
                "description": "If true, keep going after failed edits. Cannot be combined with strict=true",
            },
        },
        "required": ["path", "edits"],
    },
    "notebook_read": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Jupyter .ipynb file path"},
            "cell_id": {
                "type": "string",
                "description": "Optional real cell id or synthetic cell-N reference",
            },
            "offset": {"type": "integer", "description": "Cell offset (optional)"},
            "limit": {"type": "integer", "description": "Max cells to read (optional)"},
            "include_outputs": {
                "type": "string",
                "enum": ["none", "summary", "all"],
                "description": "Output detail level (default summary)",
            },
            "include_metadata": {
                "type": "boolean",
                "description": "Include cell metadata (default false)",
            },
            "max_source_chars": {
                "type": "integer",
                "description": "Max source characters per cell (default 8000)",
            },
            "max_output_chars": {
                "type": "integer",
                "description": "Max output characters per output (default 4000)",
            },
        },
        "required": ["path"],
    },
    "notebook_edit": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Jupyter .ipynb file path; inserts alone may name a new file",
            },
            "cell_id": {
                "type": "string",
                "description": "Cell id for single replace/delete or insertion anchor",
            },
            "new_source": {
                "type": "string",
                "description": "New source for single replace/insert edit",
            },
            "cell_type": {
                "type": "string",
                "enum": ["code", "markdown", "raw"],
                "description": "Cell type for insert, or optional type conversion for replace",
            },
            "edit_mode": {
                "type": "string",
                "enum": ["replace", "insert", "delete"],
                "description": "Single edit mode (default replace)",
            },
            "insert_location": {
                "type": "string",
                "enum": ["after", "before", "beginning", "end"],
                "description": "Where to insert relative to cell_id (default after; end if no cell_id)",
            },
            "clear_outputs": {
                "type": "boolean",
                "description": "Clear outputs/execution count for code replacements (default true)",
            },
            "edits": {
                "type": "array",
                "description": "Ordered notebook cell edits; if present, replaces single-edit args",
                "items": {
                    "type": "object",
                    "properties": {
                        "cell_id": {
                            "type": "string",
                            "description": "Real cell id or synthetic cell-N reference",
                        },
                        "new_source": {
                            "type": "string",
                            "description": "New cell source",
                        },
                        "cell_type": {
                            "type": "string",
                            "enum": ["code", "markdown", "raw"],
                            "description": "Cell type for insert or optional conversion",
                        },
                        "edit_mode": {
                            "type": "string",
                            "enum": ["replace", "insert", "delete"],
                            "description": "replace, insert, or delete (default replace)",
                        },
                        "insert_location": {
                            "type": "string",
                            "enum": ["after", "before", "beginning", "end"],
                            "description": "Insertion location (default after)",
                        },
                        "clear_outputs": {
                            "type": "boolean",
                            "description": "Clear outputs for code replacements (default true)",
                        },
                    },
                },
            },
            "strict": {
                "type": "boolean",
                "description": "If true (default), any failed edit aborts and leaves file unchanged",
            },
            "best_effort": {
                "type": "boolean",
                "description": "If true, keep going after failed edits. Cannot be combined with strict=true",
            },
        },
        "required": ["path"],
    },
    "glob": {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "Glob pattern (e.g. **/*.py)"},
            "path": {"type": "string", "description": "Base directory (optional)"},
            "limit": {
                "type": "integer",
                "description": "Max paths to return (default 100, 0 = unlimited)",
            },
            "gitignore": {
                "type": "boolean",
                "description": "Follow .gitignore rules (default true)",
            },
            "timeout": {
                "type": "number",
                "description": "Seconds to search (default 60, 0 = no limit)",
            },
        },
        "required": ["pattern"],
    },
    "grep": {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "Regex pattern to search"},
            "path": {"type": "string", "description": "Directory or file to search"},
            "glob": {"type": "string", "description": "File glob filter (optional)"},
            "limit": {
                "type": "integer",
                "minimum": 1,
                "description": "Max matches to return (default 50)",
            },
            "ignore_case": {
                "type": "boolean",
                "description": "Case-insensitive matching (default false)",
            },
            "gitignore": {
                "type": "boolean",
                "description": "Follow .gitignore rules (default true)",
            },
            "timeout": {
                "type": "number",
                "description": "Seconds to search (default 60, 0 = no limit)",
            },
        },
        "required": ["pattern"],
    },
    "tree": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Directory path"},
            "depth": {"type": "integer", "description": "Max depth (default 3)"},
            "limit": {
                "type": "integer",
                "description": "Max output lines (default 100, 0 = unlimited)",
            },
            "hidden": {
                "type": "boolean",
                "description": "Include dot-prefixed entries (default false)",
            },
            "gitignore": {
                "type": "boolean",
                "description": "Follow .gitignore rules (default true)",
            },
        },
    },
    "memory": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["write", "edit", "read", "delete"],
                "description": "read without a name lists the notes",
            },
            "name": {"type": "string", "description": "Short name, such as plan"},
            "content": {
                "type": "string",
                "description": "Whole text (write), or what replaces old (edit)",
            },
            "old": {
                "type": "string",
                "description": "Exact text to replace, found once (edit)",
            },
            "find": {
                "type": "string",
                "description": "Words to look for in all notes, or in name (read)",
            },
            "line": {
                "type": "integer",
                "description": "Where to begin in a long note (read)",
            },
            "where": {
                "type": "string",
                "enum": ["session", "kept"],
                "description": "Leave out for the work at hand. kept: only what "
                "later sessions on other work need, such as how the project is built",
            },
        },
        "required": ["action"],
    },
    "scratchpad": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["get", "set", "delete", "list"],
                "description": "Operation to perform",
            },
            "key": {"type": "string", "description": "Key name"},
            "value": {"type": "string", "description": "Value (for set)"},
        },
        "required": ["action"],
    },
    "send_message": {
        "type": "object",
        "properties": {
            "channel": {"type": "string", "description": "Channel name"},
            "message": {"type": "string", "description": "Message content"},
            "reply_to": {"type": "string", "description": "Message ID to reply to"},
        },
        "required": ["channel", "message"],
    },
    "info": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Name of the tool, sub-agent, or procedural skill to get documentation for",
            },
        },
        "required": ["name"],
    },
    "skill": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Name of the procedural skill to invoke",
            },
            "arguments": {
                "type": "string",
                "description": "Optional user/task arguments to pass along to the skill",
            },
            "query": {
                "type": "string",
                "description": (
                    "Search skill names and descriptions without loading bodies; "
                    "omit name to browse or search available skills"
                ),
            },
            "offset": {
                "type": "integer",
                "minimum": 0,
                "description": (
                    "Starting result index for browsing or searching (default: 0)"
                ),
            },
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": 50,
                "description": "Maximum results per page (default: 10, max: 50)",
            },
        },
        "required": [],
    },
    "search_history": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "What to look for; provide this or anchor, not both",
            },
            "anchor": {
                "type": "string",
                "description": "Handle of an event from an earlier result",
            },
            "types": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": [
                        "user",
                        "text",
                        "tool_call",
                        "tool_result",
                        "trigger",
                        "channel",
                        "subagent",
                    ],
                },
                "description": "Only these event types",
            },
            "tool": {"type": "string", "description": "Only events of this tool"},
            "rounds": {"type": "string", "description": 'Such as "7" or "5-9"'},
            "before": {
                "type": "integer",
                "minimum": 0,
                "maximum": 10,
                "description": "Events shown before each hit",
            },
            "after": {"type": "integer", "minimum": 0, "maximum": 10},
            "full": {
                "type": "boolean",
                "description": "Show tool events in full, not as one line",
            },
            "offset": {"type": "integer", "minimum": 0},
            "scope": {
                "type": "string",
                "enum": ["selected", "raw"],
                "description": "Anchor only: raw reads across branches",
            },
            "mode": {"type": "string", "enum": ["fts", "semantic", "hybrid", "auto"]},
            "k": {"type": "integer", "description": "Max results (default: 5)"},
            "agent": {"type": "string", "description": "Only this agent's events"},
        },
        "required": [],
    },
    "web_fetch": {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "URL to fetch and read"},
            "max_length": {
                "type": "integer",
                "minimum": 1,
                "maximum": 100000,
                "description": "Maximum characters of the page; default as many as fit",
            },
            "offset": {
                "type": "integer",
                "description": (
                    "Character to start at, to go on in a long page; of a PDF the page"
                ),
            },
            "links": {
                "type": "boolean",
                "description": "Also list the links outside the text, as in menus",
            },
        },
        "required": ["url"],
    },
    "web_search": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "What to search for",
            },
            "max_results": {
                "type": "integer",
                "minimum": 1,
                "description": "Max results (default 10)",
            },
            "need_content": {
                "type": "boolean",
                "description": "Include page content; default as the user set it",
            },
            "ori_question": {
                "type": "string",
                "description": "The question behind the query, 1-128 characters",
            },
        },
        "required": ["query"],
    },
    "ask": {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "What the user decides, as a question",
            },
            "text": {
                "type": "string",
                "description": (
                    "For a reader who did not follow, in short paragraphs: what was "
                    "wrong or wanted, what is new, how you checked, what is uncertain"
                ),
            },
            "show": {
                "type": "array",
                "items": {"type": "string"},
                "description": ("Files, pearl ids, links, `git diff main`"),
            },
            "options": {
                "type": "array",
                "description": "Choices, not yes and no",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "note": {"type": "string"},
                        "show": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["name"],
                },
            },
            "wait": {
                "type": "boolean",
                "description": (
                    "True only if you cannot go on without the answer. Else it comes "
                    "as a message"
                ),
            },
            "folder": {
                "type": "boolean",
                "description": "The answer is a folder they pick",
            },
            "yes": {
                "type": "string",
                "description": "What a yes does, in plain words",
            },
            "then": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Calls you make after a yes, exact: a command, or TOOL {json "
                    "arguments}"
                ),
            },
            "ran": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Commands that prove it, as you ran them",
            },
            "undo": {"type": "string", "description": "How to undo it"},
            "until": {"type": "string", "description": "Latest time to answer"},
            "id": {
                "type": "string",
                "description": "To renew or close a question: its id",
            },
            "close": {
                "type": "string",
                "description": ("Ends that one: their answer, or why"),
            },
        },
    },
    "canvas": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["make", "edit", "read"]},
            "kind": {
                "type": "string",
                "enum": ["page", "doc", "code", "image"],
                "description": "make: HTML page, Markdown doc, code or image",
            },
            "title": {
                "type": "string",
                "description": "Name the user sees; for code a file name",
            },
            "content": {
                "type": "string",
                "description": "The whole text; for an image SVG",
            },
            "path": {
                "type": "string",
                "description": "Local file instead of content",
            },
            "pearl": {"type": "string", "description": "edit, read: id from make"},
            "version": {
                "type": "integer",
                "description": "edit: the version your change starts from",
            },
            "edits": {
                "type": "array",
                "description": "edit: exact replacements instead of content",
                "items": {
                    "type": "object",
                    "properties": {
                        "find": {"type": "string"},
                        "replace": {"type": "string"},
                    },
                    "required": ["find", "replace"],
                },
            },
            "data": {
                "type": "object",
                "description": "page: JSON it reads as kt.data",
            },
            "surface": {
                "type": "string",
                "enum": ["canvas", "chat"],
                "description": "page: default canvas",
            },
            "wait_for": {
                "type": "array",
                "items": {"type": "string"},
                "description": "page: kt.send names to wait for",
            },
            "timeout_s": {"type": "number", "description": "Bound the wait"},
        },
        "required": ["action"],
    },
    "adjust_view": {
        "type": "object",
        "properties": {
            "change": {
                "type": "string",
                "description": "A name the page can change, such as tab; "
                "omit to read what it shows",
            },
            "to": {"type": "string", "description": "One of its values"},
            "window": {
                "type": "integer",
                "description": "Only when a result asks which window",
            },
        },
    },
    "stop_task": {
        "type": "object",
        "properties": {
            "job_id": {
                "type": "string",
                "description": "ID of the background job, tool, or sub-agent to cancel.",
            },
        },
        "required": ["job_id"],
    },
    "group_send": {
        "type": "object",
        "properties": {
            "to": {
                "type": "string",
                "description": "Its name or id.",
            },
            "message": {"type": "string"},
        },
        "required": ["to", "message"],
    },
    "send_channel": {
        "type": "object",
        "properties": {
            "channel": {
                "type": "string",
                "description": "A channel you may send on, as listed in your prompt.",
            },
            "message": {
                "type": "string",
                "description": "@name or @all has them read it at once, the others when "
                "the talk pauses.",
            },
            "metadata": {
                "type": "object",
                "description": "Extra data sent along.",
            },
            "reply_to": {
                "type": "string",
                "description": "Id of the message this answers.",
            },
            "decision": {
                "type": "boolean",
                "description": "True when it says what was decided.",
            },
        },
        "required": ["channel", "message"],
    },
    "mcp_list": {
        "type": "object",
        "properties": {
            "server": {
                "type": "string",
                "description": (
                    "Optional MCP server name. With tool: inspect that tool. "
                    "Otherwise list its tools or scope query."
                ),
            },
            "tool": {
                "type": "string",
                "description": "Tool name to inspect; requires server.",
            },
            "query": {
                "type": "string",
                "description": (
                    "Words to look for in server names, tool names and "
                    "descriptions. The best matches come first."
                ),
            },
            "offset": {
                "type": "integer",
                "minimum": 0,
                "description": "Pagination offset (default 0).",
            },
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": 200,
                "description": "Maximum items to return (default 50, max 200).",
            },
        },
    },
    "mcp_call": {
        "type": "object",
        "properties": {
            "server": {"type": "string", "description": "MCP server name."},
            "tool": {"type": "string", "description": "Tool name on the server."},
            "args": {
                "type": "object",
                "description": (
                    "Arguments to pass to the MCP tool. Shape depends on the "
                    "tool — call ``mcp_list`` first to discover its schema."
                ),
            },
        },
        "required": ["server", "tool"],
    },
    "mcp_list_resources": {
        "type": "object",
        "properties": {
            "server": {
                "type": "string",
                "description": "MCP server name (see mcp_list).",
            },
            "offset": {
                "type": "integer",
                "minimum": 0,
                "description": "Pagination offset (default 0).",
            },
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": 200,
                "description": "Maximum items to return (default 50, max 200).",
            },
        },
        "required": ["server"],
    },
    "mcp_read_resource": {
        "type": "object",
        "properties": {
            "server": {
                "type": "string",
                "description": "MCP server name (see mcp_list).",
            },
            "uri": {
                "type": "string",
                "description": (
                    "Resource URI from mcp_list_resources, with any template "
                    "{placeholders} filled in."
                ),
            },
        },
        "required": ["server", "uri"],
    },
    "mcp_connect": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Local name to register this server under.",
            },
            "transport": {
                "type": "string",
                "enum": ["stdio", "streamable_http", "sse"],
                "description": (
                    "Default stdio with command, streamable_http with url."
                ),
            },
            "command": {
                "type": "string",
                "description": "Executable to launch (stdio transport).",
            },
            "args": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Command-line arguments (stdio transport).",
            },
            "url": {
                "type": "string",
                "description": "Server URL (streamable_http / sse transport).",
            },
            "env": {
                "type": "object",
                "description": "Extra environment variables for stdio transport.",
            },
            "headers": {
                "type": "object",
                "description": "HTTP headers for streamable_http / sse transport.",
            },
            "connect_timeout": {
                "type": "number",
                "description": (
                    "Seconds to wait for its answer (default 20 with url, 180 with "
                    "command: a first start may download the program)."
                ),
            },
        },
        "required": ["name"],
    },
    "mcp_disconnect": {
        "type": "object",
        "properties": {
            "server": {
                "type": "string",
                "description": "Name of the MCP server to disconnect.",
            },
        },
        "required": ["server"],
    },
}
