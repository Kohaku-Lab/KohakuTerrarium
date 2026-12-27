"""Read-only export builders for the Session Viewer.

Supports human-readable Markdown, self-contained HTML with collapsible tool
calls, and event-per-line JSONL. Every format is returned as text. HTML and JSONL
hold the pictures of messages; Markdown gives their names.
"""

import html as _html_lib
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.conversation.chosen import load_persisted_branch_view
from kohakuterrarium.session.given import WRITTEN_BY
from kohakuterrarium.session.history.record_json import RecordEncoder
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.private_fields import without_private
from kohakuterrarium.studio.persistence.files.known_as import title_in
from kohakuterrarium.studio.persistence.viewer.export_pictures import (
    files_of,
    pictures_of,
    with_picture_bytes,
)
from kohakuterrarium.utils.wording.answered import answered_line, split_answered

SUPPORTED_FORMATS = ("md", "html", "jsonl")

CONTENT_TYPES = {
    "md": "text/markdown; charset=utf-8",
    "html": "text/html; charset=utf-8",
    "jsonl": "application/jsonl; charset=utf-8",
}


def _flatten_content(content: Any) -> str:
    """Extract text from the stored message-content shapes readers accept.

    Matching compact-text tolerance keeps exports consistent with summaries
    and trace views for mixed or legacy content records.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for part in content:
            if isinstance(part, dict):
                if isinstance(part.get("text"), str):
                    chunks.append(part["text"])
                elif isinstance(part.get("content"), str):
                    chunks.append(part["content"])
            elif hasattr(part, "text"):
                t = getattr(part, "text") or ""
                if t:
                    chunks.append(t)
        return " ".join(chunks)
    return ""


def _agents_for(meta: dict[str, Any], requested: str | None) -> list[str]:
    all_agents = list(meta.get("agents") or [])
    if requested is None:
        return all_agents
    if requested not in all_agents:
        raise NotFoundError(f"Agent not found in session: {requested}")
    return [requested]


def _conversation(store: SessionStore, agent: str) -> list[dict[str, Any]]:
    """The agent's messages in the versions chosen with ``/branch``, else the latest ones.

    ``written_by`` names another person than the user who wrote one.
    """
    events = store.get_events(agent)
    if not events:
        return []
    view = load_persisted_branch_view(store, agent)
    writers = {
        event["event_id"]: event[WRITTEN_BY] for event in events if WRITTEN_BY in event
    }
    messages = replay_conversation(events, branch_view=view, include_metadata=True)
    for message in messages:
        written = (message.get("metadata") or {}).get("event_id")
        if message.get("role") == "user" and written in writers:
            message[WRITTEN_BY] = writers[written]
    return messages


def _render_markdown(store: SessionStore, session_name: str, agent: str | None) -> str:
    meta = store.load_meta()
    agents = _agents_for(meta, agent)

    lines: list[str] = []
    lines.append(f"# Session: {session_name}")
    lines.append("")
    lines.append(
        "> Created: {c}  ·  Last active: {l}  ·  Format: v{v}".format(
            c=meta.get("created_at", "—"),
            l=meta.get("last_active", "—"),
            v=meta.get("format_version", 1),
        )
    )
    lines.append("")

    for ag in agents:
        lines.append(f"## Agent: `{ag}`")
        lines.append("")
        messages = _conversation(store, ag)
        if not messages:
            lines.append("_(no recorded conversation)_")
            lines.append("")
            continue

        for msg in messages:
            role = msg.get("role", "user")
            said = msg.get("content", "")
            names = [f"[image: {name}]" for name, _ in pictures_of(said, store)]
            names += [f"[file: {name}]" for name, _ in files_of(said, store)]
            content = " ".join(filter(None, [_flatten_content(said), *names]))
            tool_calls = msg.get("tool_calls") or []
            if role == "system":
                lines.append("**System:**")
                lines.append("")
                if content:
                    lines.append("```")
                    lines.append(content)
                    lines.append("```")
                lines.append("")
            elif role == "user":
                if quote := split_answered(said)[0]:
                    lines += [f"> {answered_line(quote)}", ""]
                lines.append(f"**{msg.get(WRITTEN_BY) or 'User'}:** {content}")
                lines.append("")
            elif role == "assistant":
                if content:
                    lines.append(f"**Assistant:** {content}")
                    lines.append("")
                for tc in tool_calls:
                    fn = (tc or {}).get("function", {}) or {}
                    name = fn.get("name", "")
                    args = fn.get("arguments", "")
                    lines.append(f"> 🔧 `{name}`({args})")
                    lines.append("")
            elif role == "tool":
                name = msg.get("name", "tool")
                lines.append(f"> ↪ result of `{name}`:")
                lines.append("")
                if content:
                    lines.append("```")
                    lines.append(content)
                    lines.append("```")
                    lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# Keeping CSS outside ``str.format`` prevents literal braces from being parsed.
_HTML_CSS = """<style>
body { font: 14px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
       max-width: 880px; margin: 2em auto; padding: 0 1em; color: #1a1816; }
h1 { font-size: 1.4em; }
h2 { font-size: 1.15em; margin-top: 1.5em; }
.meta { color: #666; font-size: 12px; margin-bottom: 1em; }
.role { font-weight: 600; margin-top: 0.7em; display: inline-block; }
.role-user { color: #4a7a3e; }
.role-assistant { color: #555; }
.role-system { color: #999; }
.role-tool { color: #b06000; }
pre { background: #f5f3ef; padding: 0.6em 0.8em; border-radius: 4px; overflow: auto; }
.tool { color: #b06000; font-family: monospace; font-size: 12px; }
details { margin: 0.4em 0; }
summary { cursor: pointer; color: #555; }
blockquote { margin: 0.2em 0; padding-left: 0.7em; border-left: 3px solid #ddd; color: #666; }
img { max-width: 100%; }
hr { border: 0; border-top: 1px solid #ddd; margin: 2em 0; }
</style>"""

_HTML_FOOT = "</body></html>\n"


def _esc(s: Any) -> str:
    return _html_lib.escape(str(s or ""), quote=True)


def _html_head(session_name: str) -> str:
    return (
        "<!doctype html>\n<html><head>\n"
        '<meta charset="utf-8">\n'
        f"<title>Session: {_esc(session_name)}</title>\n"
        f"{_HTML_CSS}\n"
        "</head><body>\n"
    )


def _render_html(store: SessionStore, session_name: str, agent: str | None) -> str:
    meta = store.load_meta()
    agents = _agents_for(meta, agent)

    out: list[str] = [_html_head(session_name)]
    out.append(f"<h1>Session: {_esc(session_name)}</h1>")
    out.append(
        '<div class="meta">Created: {c} · Last active: {l} · Format: v{v}</div>'.format(
            c=_esc(meta.get("created_at", "—")),
            l=_esc(meta.get("last_active", "—")),
            v=_esc(meta.get("format_version", 1)),
        )
    )

    for ag in agents:
        out.append(f"<h2>Agent: <code>{_esc(ag)}</code></h2>")
        messages = _conversation(store, ag)
        if not messages:
            out.append("<p><em>(no recorded conversation)</em></p>")
            continue
        for msg in messages:
            role = msg.get("role", "user")
            content = _flatten_content(msg.get("content", ""))
            tool_calls = msg.get("tool_calls") or []
            cls = f"role role-{_esc(role)}"
            label = msg.get(WRITTEN_BY) or role.capitalize()
            out.append(f'<div class="{cls}">{_esc(label)}:</div>')
            if quote := split_answered(msg.get("content"))[0]:
                out.append(f"<blockquote>{_esc(answered_line(quote))}</blockquote>")
            if content:
                if role in ("system", "tool"):
                    out.append(f"<pre>{_esc(content)}</pre>")
                else:
                    out.append(f"<p>{_esc(content)}</p>")
            for name, data in pictures_of(msg.get("content", ""), store):
                out.append(
                    f'<p><img src="{_esc(data)}" alt="{_esc(name)}"></p>'
                    if data
                    else f"<p>[image: {_esc(name)}]</p>"
                )
            for name, data in files_of(msg.get("content", ""), store):
                out.append(
                    f'<p><a download="{_esc(name)}" href="{_esc(data)}">{_esc(name)}</a></p>'
                    if data
                    else f"<p>[file: {_esc(name)}]</p>"
                )
            for tc in tool_calls:
                fn = (tc or {}).get("function", {}) or {}
                name = fn.get("name", "")
                args = fn.get("arguments", "")
                preview = _esc(args)[:80]
                out.append(
                    f"<details><summary class='tool'>🔧 {_esc(name)}({preview})</summary>"
                    f"<pre>{_esc(args)}</pre></details>"
                )
        out.append("<hr>")

    out.append(_HTML_FOOT)
    return "".join(out)


def _render_jsonl(store: SessionStore, session_name: str, agent: str | None) -> str:
    meta = store.load_meta()
    agents = _agents_for(meta, agent)
    out: list[str] = []
    encoder = RecordEncoder(ensure_ascii=False)
    for ag in agents:
        for evt in store.get_events(ag):
            payload = dict(without_private(evt))
            payload.setdefault("agent", ag)
            if "content" in payload:
                payload["content"] = with_picture_bytes(payload["content"], store)
            out.append(encoder.encode(payload))
    return "\n".join(out) + ("\n" if out else "")


def build_export(
    store: SessionStore, session_name: str, fmt: str, agent: str | None
) -> tuple[str, str]:
    """Return ``(content_type, body)`` for the requested format.

    Its heading is the title of the session, else ``session_name``.
    """
    if fmt not in SUPPORTED_FORMATS:
        raise InvalidRequestError(
            f"Unsupported export format: {fmt!r}. "
            f"Use one of {', '.join(SUPPORTED_FORMATS)}."
        )
    content_type = CONTENT_TYPES[fmt]
    session_name = title_in(store) or session_name
    if fmt == "md":
        body = _render_markdown(store, session_name, agent)
    elif fmt == "html":
        body = _render_html(store, session_name, agent)
    else:
        body = _render_jsonl(store, session_name, agent)
    return content_type, body
