/**
 * A tool approval as the phone shows it: who asks for what, the whole call as
 * text, and which of the offered answers mean allow once, always and deny.
 */

export const LONG_LINES = 8
const LONG_CHARS = 600

/** One value alone is its own text; several are named, long ones on lines of their own. */
export function callText(args) {
  if (args.length === 1) return args[0].value
  return args
    .map(({ name, value }) =>
      value.includes("\n") ? `${name}:\n${value.replace(/^/gm, "  ")}` : `${name}: ${value}`,
    )
    .join("\n")
}

/**
 * The approval `message` asks for, or null when it is another kind of question:
 * `{ tool, subagent, cwd, truncated, text, lines, long, allow, always, deny }`.
 * `long` ones are only allowed after they were read to the end.
 */
export function approvalOf(message) {
  const payload = message?.payload || {}
  if (message?.uiEventType !== "confirm" || !payload.tool || !Array.isArray(payload.args)) {
    return null
  }
  const option = (id) => (payload.options || []).find((o) => o?.id === id) || null
  const allow = option("allow_once")
  const deny = option("deny")
  if (!allow || !deny) return null
  const text = callText(payload.args)
  const lines = text.split("\n")
  return {
    tool: payload.tool,
    subagent: payload.subagent || "",
    cwd: payload.cwd || "",
    truncated: Boolean(payload.truncated),
    text,
    lines,
    long: Boolean(payload.truncated) || lines.length > LONG_LINES || text.length > LONG_CHARS,
    allow: allow.id,
    always: option("allow_session")?.id || null,
    deny: deny.id,
  }
}

const width = (text) => [...text].reduce((n, ch) => n + (ch > "\u2e7f" ? 2 : 1), 0)

/** `path`, or "…" and as many of its last folders as fit in `max` columns. */
export function pathEnd(path, max = 40) {
  if (width(path) <= max) return path
  const parts = path.split(/(?=[\\/])/)
  let end = parts.pop()
  while (parts.length && width(parts.at(-1) + end) < max) end = parts.pop() + end
  return `…${end}`
}

/** The first words of a question, for a row. */
export function promptSummary(message) {
  const approval = approvalOf(message)
  if (approval) return approval.lines.find((line) => line.trim()) || ""
  const payload = message?.payload || {}
  return String(payload.prompt || payload.title || "").split("\n")[0]
}

/**
 * What `item` asks in short, `{ tool, subagent, text }` with no tool when it
 * is no approval; null when only who waits is known.
 */
export function askOf(item) {
  if (!item.message) return item.asked || null
  const { tool = "", subagent = "" } = approvalOf(item.message) || {}
  return { tool, subagent, text: promptSummary(item.message) }
}

/**
 * One line for a place that already shows `name`: what is asked, after who
 * asks unless that is `name` too, or just that someone waits.
 */
export function waitLine(item, name, t) {
  const { tool = "", text = "" } = askOf(item) || {}
  const what = [tool && text ? `${tool}:` : tool, text].filter(Boolean).join(" ")
  if (what) return item.who === name ? what : `${item.who} · ${what}`
  if (item.who !== name) return t("touch.lab.waits", { who: item.who })
  const waits = t("touch.ask.waits")
  return waits[0].toUpperCase() + waits.slice(1)
}
