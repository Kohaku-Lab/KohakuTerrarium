/**
 * Graph-view model: normalizes a runtime-graph snapshot
 * (`GET /api/runtime/graph`) into sessions, hosts, creatures, channels and
 * typed edges. Pure — no store or DOM access.
 *
 * Edge kinds:
 *   channel  creature ↔ channel membership (`mode`: send | listen | both)
 *   wire     turn-end output wiring, creature → creature
 *   lineage  spawned-by link, parent creature → child creature; with `bud`, from a
 *            creature to the one that came out of it (`spawned`: at its own wish)
 *   direct   direct message reach, creature → creature: a privileged
 *            creature reaches every unprivileged member (`implicit`); any
 *            creature that sends on another's direct channel reaches its
 *            owner explicitly
 *
 * Channel edges of a privileged creature carry `control`: it listens on every
 * channel, and its send memberships are the ones assigned to it.
 *
 * A creature's direct channel (the one a recipe creates under its name, an
 * alias for messaging it) is not a channel node: it is dropped from channels,
 * channel edges and creature listen/send lists, drawn as `direct` edges, and
 * kept in `aliases` because the engine still counts it as a link when
 * predicting splits. See `isDirectChannel` for how one is recognised.
 */

import { nodeAtWork } from "@/platform/api/placeNode"
import { absenceOf } from "@/state/machines/absent"
import { countTeams } from "@/features/graph/model/data/spawn"
import { isDirectChannel } from "@/state/sessions/members/sessionChannels"
import { HOST_SITE, sortHosts } from "@/state/machines/hosts"

export function channelNodeId(sessionId, name) {
  return `ch:${sessionId}:${name}`
}

const BACKEND_STATUS = {
  not_started: "stopped",
  stopped: "stopped",
  idle: "idle",
  busy: "busy",
  error: "error",
}

/** Map backend creature fields onto busy | idle | paused | stopped | error (also when its last turn failed), or away while its machine cannot be asked. */
export function creatureStatus(raw) {
  const status = statusOf(raw)
  return status === "idle" && raw.turn?.state === "failed" ? "error" : status
}

function statusOf(raw) {
  if (absenceOf(raw)) return "away"
  if (raw.killed) return "stopped"
  if (raw.paused) return "paused"
  if (raw.status && BACKEND_STATUS[raw.status]) return BACKEND_STATUS[raw.status]
  if (raw.running === false) return "stopped"
  if (raw.is_processing || raw.helpers?.subagents || raw.helpers?.commands) return "busy"
  return "idle"
}

function normalizeCreature(raw, { sessionId, sessionHost, hasRoot, asks }) {
  return {
    id: raw.creature_id || raw.agent_id,
    name: raw.name || raw.creature_id || raw.agent_id,
    sessionId,
    hostId: raw.home_node || sessionHost,
    // Where its tools work, when that is another place.
    workNode: raw.works_at ? nodeAtWork({ ...raw, home_node: raw.home_node || sessionHost }) : "",
    status: creatureStatus(raw),
    // It waits for an answer of the user.
    asks,
    interrupted: raw.turn?.state === "interrupted",
    // The service of its model does not answer.
    outage: !!raw.turn?.outage && !raw.turn.outage.who,
    ...absenceOf(raw),
    running: raw.running !== false,
    killed: !!raw.killed,
    privileged: !!(raw.is_privileged || raw.is_root),
    // An agent outside KT: `{last_seen, waiting}`, else null.
    guest: raw.guest || null,
    // `{history_edit, become_two}`: what KT can do with its conversation.
    capabilities: raw.capabilities || null,
    look: raw.look || "",
    // `{subagents, commands}`: how many work for it now.
    helpers: raw.helpers || null,
    // The chat store aliases this creature as the "root" tab only when the session has a root.
    root: !!raw.is_root && hasRoot,
    parentId: raw.parent_creature_id || null,
    // The creature it is a bud of: `{creature_id, name}`.
    budOf: raw.bud_of || null,
    // How many may live below it (`features/graph/model/data/spawn.js`); null for a server that does not say.
    spawn: raw.spawn && "limit" in raw.spawn ? raw.spawn : null,
    recipeRootId: raw.recipe_root_id || null,
    model: raw.llm_name || raw.model || "",
    llmName: raw.llm_name || "",
    provider: raw.provider || "",
    configName: raw.config_name || "",
    creatureClass: raw.creature_class || null,
    lockedBackend: raw.locked_backend || null,
    // What its conversation is measured against.
    contextLimit: raw.context_limit || raw.max_context || 0,
    // What it is kept to with every model; null leaves it to the model.
    contextLength: raw.context_length ?? null,
    tokens: Number(raw.token_usage?.total) || 0,
    contextTokens: Number(raw.context_tokens) || 0,
    // Those it can use now; a machine with an older KT tells only the names of all.
    tools: raw.usable_tools ?? (raw.tools || []).length,
    subagents: (raw.subagents || []).filter((one) => !raw.disabled_tools?.includes(one)),
    listen: [...(raw.listen_channels || [])],
    send: [...(raw.send_channels || [])],
  }
}

function addChannelEdges(creature, channelsByName, ensureChannel, edges) {
  const names = new Set([...creature.send, ...creature.listen])
  for (const name of names) {
    const channel = channelsByName.get(name) || ensureChannel(name)
    const sends = creature.send.includes(name)
    const listens = creature.listen.includes(name)
    if (sends) channel.senders.push(creature.id)
    if (listens) channel.listeners.push(creature.id)
    edges.push({
      id: `chan:${creature.id}:${channel.id}`,
      kind: "channel",
      mode: sends && listens ? "both" : sends ? "send" : "listen",
      source: creature.id,
      target: channel.id,
      sessionId: creature.sessionId,
      channelName: name,
      control: creature.privileged,
    })
  }
}

function addWireEdges(graph, sessionId, creatureIdByName, creatureIds, privilegedIds, edges) {
  for (const raw of graph.output_edges || []) {
    const from = raw.from
    // The machine of the source knows a creature elsewhere only by what it was wired to.
    const named = creatureIds.has(raw.to) ? raw.to : creatureIdByName.get(raw.to)
    const to = raw.to_creature_id || named || ""
    const edgeId = raw.edge_id || raw.id
    if (!from || !to || !edgeId || !creatureIds.has(from) || !creatureIds.has(to)) continue
    edges.push({
      id: `wire:${sessionId}:${from}:${edgeId}`,
      kind: "wire",
      source: from,
      target: to,
      sessionId,
      edgeId,
      withContent: raw.with_content !== false,
      prompt: raw.prompt || "",
      // Worker → privileged is a report up the control plane; privileged → worker is a deliberate dispatch.
      report: privilegedIds.has(to) && !privilegedIds.has(from),
      dispatch: privilegedIds.has(from) && !privilegedIds.has(to),
    })
  }
}

function addDirectEdges(members, aliasSenders, sessionId, edges) {
  const byName = new Map(members.map((c) => [c.name, c]))
  const pairs = new Map()
  const add = (source, target, implicit) => {
    if (source.id === target.id) return
    const key = `${source.id}>${target.id}`
    const prev = pairs.get(key)
    if (prev) prev.implicit = prev.implicit && implicit
    else pairs.set(key, { source: source.id, target: target.id, implicit })
  }
  for (const [name, senderIds] of aliasSenders) {
    const owner = byName.get(name)
    if (!owner) continue
    for (const id of senderIds) {
      const sender = members.find((c) => c.id === id)
      if (sender) add(sender, owner, false)
    }
  }
  for (const p of members.filter((c) => c.privileged))
    for (const target of members.filter((c) => !c.privileged)) add(p, target, true)
  for (const pair of pairs.values())
    edges.push({
      id: `direct:${pair.source}:${pair.target}`,
      kind: "direct",
      source: pair.source,
      target: pair.target,
      sessionId,
      implicit: pair.implicit,
    })
}

/** What a creature of a snapshot says itself of whether it waits for the user. */
const saysItAsks = ({ turn }) =>
  turn?.state === "waiting" || !!turn?.questions?.some((one) => one.wait)

/**
 * Build the full model from a snapshot. Unknown or partial fields degrade to defaults.
 * `asks(raw, ids)` tells whether the creature `raw` waits for the user, in a session known by `ids`.
 */
export function buildGraphModel(snapshot, asks = saysItAsks) {
  const sessions = []
  const creatures = []
  const channels = []
  const edges = []
  const aliases = []
  const memberToSession = {}

  for (const graph of snapshot?.graphs || []) {
    const sessionId = graph.graph_id
    if (!sessionId) continue
    memberToSession[sessionId] = sessionId
    for (const member of graph.members || []) memberToSession[member.graph_id] = sessionId
    const sessionHost = graph.node_id || HOST_SITE
    const session = {
      id: sessionId,
      name: graph.name || sessionId,
      kind: graph.kind || "",
      isCluster: !!graph.is_cluster,
      configPath: graph.config_path || "",
      savedName: graph.session_name || "",
      creatureIds: [],
      channelIds: [],
      hostIds: [],
    }

    const rawCreatures = (graph.creatures || []).filter((raw) => raw.creature_id || raw.agent_id)
    const creatureNames = new Set(
      rawCreatures.map((raw) => raw.name || raw.creature_id || raw.agent_id),
    )
    const aliasMembers = new Map()
    const aliasSenders = new Map()
    const members = []
    const channelsByName = new Map()
    const ensureChannel = (name, raw = {}) => {
      const channel = {
        id: channelNodeId(sessionId, name),
        name,
        sessionId,
        description: raw.description || "",
        messageCount: raw.message_count || 0,
        creatorId: raw.creator || null,
        closed: !!raw.closed,
        attention: raw.attention || null,
        senders: [],
        listeners: [],
      }
      channelsByName.set(name, channel)
      channels.push(channel)
      session.channelIds.push(channel.id)
      return channel
    }
    const rawChannels = new Map()
    for (const raw of graph.channels || []) {
      if (raw?.name && !rawChannels.has(raw.name)) rawChannels.set(raw.name, raw)
    }
    const isDirect = (name) => isDirectChannel(rawChannels.get(name) || { name }, creatureNames)
    for (const raw of rawChannels.values()) {
      if (!isDirect(raw.name)) ensureChannel(raw.name, raw)
    }

    const creatureIdByName = new Map()
    const creatureIds = new Set()
    const privilegedIds = new Set()
    const sessionHosts = new Set()
    for (const raw of rawCreatures) {
      const creature = normalizeCreature(raw, {
        sessionId,
        sessionHost,
        hasRoot: !!graph.has_root,
        asks: asks(raw, [sessionId, ...(graph.members || []).map((one) => one.graph_id)]),
      })
      for (const name of new Set([...creature.listen, ...creature.send])) {
        if (!isDirect(name)) continue
        if (!aliasMembers.has(name)) aliasMembers.set(name, [])
        aliasMembers.get(name).push(creature.id)
        if (!creature.send.includes(name)) continue
        if (!aliasSenders.has(name)) aliasSenders.set(name, [])
        aliasSenders.get(name).push(creature.id)
      }
      creature.listen = creature.listen.filter((name) => !isDirect(name))
      creature.send = creature.send.filter((name) => !isDirect(name))
      creatures.push(creature)
      members.push(creature)
      creatureIds.add(creature.id)
      if (creature.privileged) privilegedIds.add(creature.id)
      creatureIdByName.set(creature.name, creature.id)
      session.creatureIds.push(creature.id)
      sessionHosts.add(creature.hostId)
      addChannelEdges(creature, channelsByName, ensureChannel, edges)
    }
    addWireEdges(graph, sessionId, creatureIdByName, creatureIds, privilegedIds, edges)
    addDirectEdges(members, aliasSenders, sessionId, edges)
    for (const [name, memberIds] of aliasMembers) aliases.push({ sessionId, name, memberIds })
    session.hostIds = sortHosts([...sessionHosts])
    sessions.push(session)
  }

  countTeams(creatures)
  const creatureById = new Map(creatures.map((c) => [c.id, c]))
  for (const bud of creatures) {
    const of = bud.budOf?.creature_id
    if (!creatureById.has(of)) continue
    edges.push({
      id: `bud:${of}:${bud.id}`,
      kind: "lineage",
      bud: true,
      spawned: bud.parentId === of,
      source: of,
      target: bud.id,
      sessionId: bud.sessionId,
    })
  }
  for (const child of creatures) {
    if (!child.parentId || !creatureById.has(child.parentId)) continue
    if (child.budOf?.creature_id === child.parentId) continue
    edges.push({
      id: `lin:${child.parentId}:${child.id}`,
      kind: "lineage",
      source: child.parentId,
      target: child.id,
      sessionId: child.sessionId,
    })
  }

  return {
    version: snapshot?.version || 0,
    sessions,
    creatures,
    channels,
    edges,
    aliases,
    hosts: sortHosts([...new Set(creatures.map((c) => c.hostId))]),
    memberToSession,
  }
}

/** Index lookups the views need repeatedly. */
export function indexModel(model) {
  const byId = new Map()
  for (const c of model.creatures) byId.set(c.id, { kind: "creature", item: c })
  for (const ch of model.channels) byId.set(ch.id, { kind: "channel", item: ch })
  for (const e of model.edges) byId.set(e.id, { kind: "edge", item: e })
  for (const s of model.sessions) byId.set(`session:${s.id}`, { kind: "session", item: s })
  return byId
}

/** The creatures `creatureId` spawned or took over. */
export function childrenOf(model, creatureId) {
  return model.creatures.filter((c) => c.parentId === creatureId)
}

/** Every creature below `creatureId`, each after its own parent. */
export function descendantsOf(model, creatureId) {
  const found = []
  const seen = new Set([creatureId])
  let nearest = [creatureId]
  while (nearest.length) {
    const next = nearest.flatMap((id) => childrenOf(model, id)).filter((c) => !seen.has(c.id))
    for (const c of next) seen.add(c.id)
    found.push(...next)
    nearest = next.map((c) => c.id)
  }
  return found
}

/**
 * Predict a session's connected components after removing creatures or
 * one channel. Mirrors the engine rule: creatures are connected when they
 * share a channel or an output wire, or one created the other; what a removed
 * one created goes to its creator. Returns arrays of creature names,
 * largest first. An agent outside KT connects nobody and is left out.
 */
export function predictComponents(
  model,
  sessionId,
  { removeCreatures = [], removeChannel = null } = {},
) {
  const members = model.creatures.filter(
    (c) => c.sessionId === sessionId && !c.guest && !removeCreatures.includes(c.id),
  )
  const ids = new Set(members.map((c) => c.id))
  const parent = new Map(members.map((c) => [c.id, c.id]))
  const find = (x) => {
    while (parent.get(x) !== x) {
      parent.set(x, parent.get(parent.get(x)))
      x = parent.get(x)
    }
    return x
  }
  const union = (a, b) => parent.set(find(a), find(b))
  const creatorOf = new Map(model.creatures.map((c) => [c.id, c.parentId]))
  for (const c of members) {
    let creator = c.parentId
    while (removeCreatures.includes(creator)) creator = creatorOf.get(creator)
    if (ids.has(creator)) union(c.id, creator)
  }
  const byChannel = new Map()
  for (const e of model.edges) {
    if (e.sessionId !== sessionId) continue
    if (e.kind === "wire" && ids.has(e.source) && ids.has(e.target)) union(e.source, e.target)
    if (e.kind === "channel" && e.target !== removeChannel && ids.has(e.source)) {
      const first = byChannel.get(e.target)
      if (first) union(first, e.source)
      else byChannel.set(e.target, e.source)
    }
  }
  for (const alias of model.aliases || []) {
    if (alias.sessionId !== sessionId) continue
    const present = alias.memberIds.filter((id) => ids.has(id))
    for (const id of present.slice(1)) union(present[0], id)
  }
  const groups = new Map()
  for (const c of members) {
    const root = find(c.id)
    if (!groups.has(root)) groups.set(root, [])
    groups.get(root).push(c.name)
  }
  return [...groups.values()].sort((a, b) => b.length - a.length)
}

/** Components left after removing `creatureId`, with `subtree` also all below it. */
export function predictRemoval(model, creatureId, { subtree = false } = {}) {
  const target = model.creatures.find((c) => c.id === creatureId)
  if (!target || (target.guest && !subtree)) return []
  const below = subtree ? descendantsOf(model, creatureId).map((c) => c.id) : []
  return predictComponents(model, target.sessionId, { removeCreatures: [creatureId, ...below] })
}

/** Components left after removing channel node `channelId` from its session. */
export function predictChannelRemoval(model, channelId) {
  const channel = model.channels.find((ch) => ch.id === channelId)
  if (!channel) return []
  return predictComponents(model, channel.sessionId, { removeChannel: channelId })
}
