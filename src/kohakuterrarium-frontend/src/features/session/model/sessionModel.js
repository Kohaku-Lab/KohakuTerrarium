/**
 * Pure derivations for the v2 session shell: the session tabs, the
 * conversations the bar's switcher offers, and the dock items that have
 * content. Inputs are counts and short lists the stores already hold.
 */

import { tabKeyFor } from "./creatureKeys"
import { visibleChannels } from "./sessionChannels"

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
 * Conversations of a session: privileged nodes first, then the other
 * creatures, then designed channels. Each entry is {key, kind: "creature" |
 * "channel", name, status, privileged, guest}; `key` is the chat store's tab key
 * (the privileged node under "root" when `rootName` names it), `name` the
 * real name. Each creature appears once.
 */
export function conversationOptions(instance, rootName = null) {
  const creatures = [...(instance?.creatures || [])].sort(
    (a, b) => Number(isPrivileged(b)) - Number(isPrivileged(a)),
  )
  const out = creatures.map((c) => ({
    key: tabKeyFor(c.name, rootName),
    kind: "creature",
    creature: c,
    name: c.name,
    status: creatureStatus(c),
    privileged: isPrivileged(c),
    guest: !!c.guest,
  }))
  for (const ch of visibleChannels(instance))
    out.push({
      key: `ch:${ch.name}`,
      kind: "channel",
      channel: ch,
      name: ch.name,
      status: null,
      privileged: false,
    })
  return out
}

/** The config a creature was made from, when its own name does not say it already; "" otherwise. */
export function configNameOf(creature) {
  const config = creature?.guest ? "" : creature?.config_name || ""
  return config === creature?.name ? "" : config
}

/** The machine of a creature that runs on another one than the server; "" otherwise. */
export function otherMachine(creature) {
  const node = creature?.home_node || ""
  return node === "_host" ? "" : node
}

/** What stands beside the `name` of a session that is one creature: its config and its other machine. */
export function besideSoleName(instance, name) {
  const creatures = instance?.creatures || []
  if (creatures.length !== 1) return ""
  const config = configNameOf(creatures[0])
  const parts = [config === name ? "" : config, otherMachine(creatures[0])]
  return parts.filter(Boolean).join(" · ")
}

/**
 * Members of a channel: every creature that sends to or listens on it,
 * privileged first then by name — {name, key, status, privileged, sends,
 * listens}; `key` is the creature's chat tab key. One whose machine is away
 * has `absence` too.
 */
export function channelMembers(instance, channel, rootName = null) {
  return (instance?.creatures || [])
    .map((c) => ({
      name: c.name,
      key: tabKeyFor(c.name, rootName),
      status: creatureStatus(c),
      privileged: isPrivileged(c),
      guest: !!c.guest,
      sends: (c.send_channels || []).includes(channel),
      listens: (c.listen_channels || []).includes(channel),
      site: c.home_node || "",
      ...absenceIn(c),
    }))
    .filter((m) => m.sends || m.listens)
    .sort((a, b) => Number(b.privileged) - Number(a.privileged) || a.name.localeCompare(b.name))
}

/** Whether chat tab `key` belongs to a creature that is in the session. */
export function hasCreatureTab(instance, key, rootName = null) {
  return (instance?.creatures || []).some((c) => tabKeyFor(c.name, rootName) === key)
}

/** The creature chat tab `key` belongs to, or null. */
export function creatureOfTab(instance, key, rootName = null) {
  return (instance?.creatures || []).find((c) => tabKeyFor(c.name, rootName) === key) || null
}

/** The agent outside KT that chat tab `key` belongs to, or null; it has no model of its own here. */
export function guestOfTab(instance, key, rootName = null) {
  const guests = (instance?.creatures || []).filter((c) => c.guest)
  return guests.find((c) => tabKeyFor(c.name, rootName) === key) || null
}

/**
 * Whether only the number of the session's creatures is known so far: the list
 * of sessions carries no names, channels or states, a session's details do.
 */
export function rosterPending(instance) {
  return !instance?.creatures?.length && (instance?.creature_count || 0) > 0
}

export function isPrivileged(c) {
  return !!(c?.is_privileged || c?.is_root)
}

/**
 * The session as shown while its `machine` is away: it and its creatures are
 * "away", without those removed since.
 */
export function awayInstance(instance, machine = {}) {
  const { nodeId, since = null, creatures: there = null } = machine
  const stays = (c) => !there || c.home_node !== nodeId || c.creature_id in there
  const creatures = (instance?.creatures || []).filter(stays).map((c) => ({
    awaySince: since,
    ...c,
    held: there?.[c.creature_id] ?? c.held ?? "",
    status: "away",
  }))
  return { ...instance, status: "away", creatures }
}

/** "running", "stopped" or, while its machine is, "away", from a mapped instance creature. */
export function creatureStatus(c) {
  if (c?.status === "away") return "away"
  return c?.running === false || c?.status === "stopped" ? "stopped" : "running"
}

/** `{absence: {awaySince, held, silent, notBack}}` of a mapped creature that is away, else `{}`. */
export function absenceIn(c) {
  if (creatureStatus(c) !== "away") return {}
  const { awaySince, held, silent, notBack } = c
  return { absence: { awaySince, held, silent, notBack } }
}

/** Whether the creature of chat tab `key` streams or has a tool or sub-agent running. */
export function isCreatureBusy(chat, key) {
  return (
    !!chat?.processingByTab?.[key] ||
    Object.values(chat?.runningJobs || {}).some((job) => job?.tab === key)
  )
}

/**
 * What the creature of chat tab `key` does, as `creatureState` takes it: "outage" while its
 * model's service does not answer it, else whether it is busy.
 */
export function creatureWork(chat, key) {
  const outage = chat?.outageByTab?.[key]
  return outage && !outage.who ? "outage" : isCreatureBusy(chat, key)
}

/** The same for a whole session: "outage" only while no other creature of it works. */
export function sessionWork(chat) {
  const waits = new Set(
    Object.entries(chat?.outageByTab || {})
      .filter(([, outage]) => outage && !outage.who)
      .map(([key]) => key),
  )
  if (!waits.size) return isSessionBusy(chat)
  const works = Object.entries(chat.processingByTab || {}).some(
    ([key, on]) => on && !waits.has(key),
  )
  return works || "outage"
}

/** Whether any creature of the session works or has a job running. */
export function isSessionBusy(chat) {
  return (
    Object.values(chat?.processingByTab || {}).some(Boolean) ||
    Object.keys(chat?.runningJobs || {}).length > 0
  )
}

/** "stopped", "away", "outage", "processing" or "idle", for the mark of a creature or session with this status; `busy` is what `creatureWork` or `sessionWork` gives. */
export function creatureState(status, busy) {
  if (status === "stopped" || status === "away") return status
  if (busy === "outage") return busy
  return busy ? "processing" : "idle"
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

/** Every screen the creatures of a session have, as `{ creature, place }`. */
export function screensOf(instance) {
  return (instance?.creatures || []).flatMap((c) =>
    c?.name ? (c.screens || []).map((place) => ({ creature: c.name, place })) : [],
  )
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

/** The "More" menu now: what the dock shows no button for, such as Drives before there is one. */
export function moreItems(facts = {}) {
  const items = facts.screens ? MORE_ITEMS.filter((item) => item.id !== "screen") : MORE_ITEMS
  return facts.drives ? items : [DRIVES_ITEM, ...items]
}
