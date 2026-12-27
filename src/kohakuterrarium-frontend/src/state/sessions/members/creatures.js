/** The creatures of a running session: who they are, what each does and where, and the conversations they give. */

import { nodeAtWork, placeLabel } from "@/platform/api/placeNode"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { inOwnOrder } from "@/state/sessions/members/ownOrder"
import { visibleChannels } from "@/state/sessions/members/sessionChannels"

/** What the order of a session's creatures names one by. */
export const orderIdOf = (creature) => creature.creature_id || creature.name

/** The creatures of a session as its lists show them: as the user arranged them, else privileged first. */
export function listedCreatures(instance) {
  const rows = [...(instance?.creatures || [])].sort(
    (a, b) => Number(isPrivileged(b)) - Number(isPrivileged(a)),
  )
  return inOwnOrder(instance, "creatures", rows, orderIdOf)
}

/** Its designed channels, in the same way. */
export const listedChannels = (instance) =>
  inOwnOrder(instance, "channels", visibleChannels(instance), (channel) => channel.name)

/**
 * Conversations of a session: its creatures, then its designed channels, both as
 * its lists show them. Each entry is {key, kind: "creature" |
 * "channel", name, status, privileged, guest}; `key` is the chat store's tab key
 * (the privileged node under "root" when `rootName` names it), `name` the
 * real name. Each creature appears once.
 */
export function conversationOptions(instance, rootName = null) {
  const out = listedCreatures(instance).map((c) => ({
    key: tabKeyFor(c.name, rootName),
    kind: "creature",
    creature: c,
    name: c.name,
    status: creatureStatus(c),
    privileged: isPrivileged(c),
    guest: !!c.guest,
  }))
  for (const ch of listedChannels(instance))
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

/** Where it works, and where it lives when that is another machine, in words; "" for all on the server. */
export const whereabouts = (creature) =>
  [placeLabel(elsewhere(creature)), otherMachine(creature)].filter(Boolean).join(" · ")

/** The machine of a creature that runs on another one than the server; "" otherwise. */
export function otherMachine(creature) {
  const node = creature?.home_node || ""
  return node === "_host" ? "" : node
}

/** The node of the place its tools work at, or of the other machine it runs on; "" when both are the server. */
export const elsewhere = (creature) =>
  creature?.works_at ? nodeAtWork(creature) : otherMachine(creature)

/** What stands beside the `name` of a session that is one creature: its config and its other machine. */
export function besideSoleName(instance, name) {
  const creatures = instance?.creatures || []
  if (creatures.length !== 1) return ""
  const config = configNameOf(creatures[0])
  const parts = [config === name ? "" : config, whereabouts(creatures[0])]
  return parts.filter(Boolean).join(" · ")
}

/**
 * Members of a channel: every creature that sends to or listens on it, as the
 * user arranged them, else privileged first then by name — {name, key, status, privileged, sends,
 * listens}; `key` is the creature's chat tab key. One whose machine is away
 * has `absence` too.
 */
export function channelMembers(instance, channel, rootName = null) {
  const members = (instance?.creatures || [])
    .map((c) => ({
      id: c.creature_id || c.id || c.name,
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
  return inOwnOrder(instance, "creatures", members, (member) => member.id)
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

/** Whether a session has creatures and every one of them was stopped. */
export function allStopped(instance) {
  const creatures = instance?.creatures || []
  return creatures.length > 0 && creatures.every((c) => c.running === false)
}

/** Every screen the creatures of a session have, as `{ creature, place }`. */
export function screensOf(instance) {
  return (instance?.creatures || []).flatMap((c) =>
    c?.name ? (c.screens || []).map((place) => ({ creature: c.name, place })) : [],
  )
}

/** The machine the creature `who`, a name or an id, runs on. */
export function homeOf(instance, who) {
  const { creatures = [], home_node: node } = instance || {}
  const creature = creatures.find((one) => [one.name, one.creature_id].includes(who))
  return creature?.home_node || node || "_host"
}
