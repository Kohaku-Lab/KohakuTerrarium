/**
 * What the session shell shows around a conversation: the session tabs, the
 * dock items that have content and its "More" menu. Pure functions; inputs
 * are counts and short lists the stores already hold.
 */

/** The fixed session tabs, in display order; `desktop` tabs are left out on phones. */
export const SESSION_TABS = [
  { id: "chat", icon: "i-carbon-chat" },
  { id: "graph", icon: "i-carbon-network-4" },
  { id: "status", icon: "i-carbon-dashboard" },
  { id: "workspace", icon: "i-carbon-code", desktop: true },
  { id: "debug", icon: "i-carbon-debug" },
  { id: "settings", icon: "i-carbon-settings" },
]

/** The session tabs shown on a phone (`phone`) or on a wider screen. */
export function sessionTabs(phone) {
  return phone ? SESSION_TABS.filter((s) => !s.desktop) : SESSION_TABS
}

/**
 * Dock items with content right now, in display order. `facts`:
 * {drives, jobs, artifacts} — counts, shown past zero — plus optional
 * `usage` {tokens, label, title}. Agents and channels live in the Chat
 * tab's rail, so they are not dock items. Counted items carry `count`;
 * usage carries only its `label` and `title`, so it never adds to the
 * dock's total.
 */
export function dockItems(facts) {
  const usage = facts.usage || { tokens: 0, label: "" }
  return [
    {
      id: "usage",
      icon: "i-carbon-meter",
      label: usage.label,
      title: usage.title,
      show: usage.tokens > 0,
    },
    { id: "screen", icon: "i-carbon-screen", target: "side", show: facts.screens > 0 },
    { id: "drives", icon: "i-carbon-task", count: facts.drives, show: facts.drives > 0 },
    { id: "jobs", icon: "i-carbon-in-progress", count: facts.jobs, show: facts.jobs > 0 },
    { id: "canvas", icon: "i-carbon-image", count: facts.artifacts, show: facts.artifacts > 0 },
  ]
    .filter((i) => i.show)
    .map(({ show: _show, ...rest }) => rest)
}

/**
 * The dock's "More" menu: always reachable whatever the session holds.
 * `target` says whether the entry opens a floating widget or the side view.
 */
export const MORE_ITEMS = [
  { id: "usage", icon: "i-carbon-meter", target: "widget" },
  { id: "agents", icon: "i-carbon-bot", target: "widget" },
  { id: "channels", icon: "i-carbon-flow-stream", target: "widget" },
  { id: "scratchpad", icon: "i-carbon-notebook", target: "widget" },
  { id: "plugins", icon: "i-carbon-plug", target: "widget" },
  { id: "search", icon: "i-carbon-search", target: "widget" },
  { id: "terminal", icon: "i-carbon-terminal", target: "side" },
  { id: "screen", icon: "i-carbon-screen", target: "side" },
  { id: "graph", icon: "i-carbon-network-3", target: "side" },
]

const DRIVES_ITEM = { id: "drives", icon: "i-carbon-task", target: "widget" }

/** Every tool of a session, also what its dock shows a button for. */
export const SESSION_TOOLS = [
  ...MORE_ITEMS,
  DRIVES_ITEM,
  { id: "jobs", icon: "i-carbon-play-outline", target: "widget" },
  { id: "canvas", icon: "i-carbon-paint-brush", target: "side" },
]

/** The views of the Debug tab, in display order. */
export const DEBUG_VIEWS = [
  { id: "events", icon: "i-carbon-event" },
  { id: "logs", icon: "i-carbon-catalog" },
  { id: "prompt", icon: "i-carbon-document" },
  { id: "trace", icon: "i-carbon-flow-connection" },
]

/** The "More" menu now: what the dock shows no button for, such as Drives before there is one. */
export function moreItems(facts = {}) {
  const items = facts.screens ? MORE_ITEMS.filter((item) => item.id !== "screen") : MORE_ITEMS
  return facts.drives ? items : [DRIVES_ITEM, ...items]
}
