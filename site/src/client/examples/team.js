import { GROW, HOP, LOOK, change, says, scene, sends, wires } from '../../graph/beats.js'
import { NARROW as SMALL } from '../../graph/world.js'
import { pageData, t } from '../data.js'

/** The leader is at the left and its team to the right of it, in one row; channels are between them, above or below. */
const ROW = 0.46
const PLACES = {
  living_graph: { root: [0.16, ROW], writer: [0.5, ROW], checker: [0.84, ROW], remarks: [0.67, 0.84] },
  another_machine: { root: [0.27, ROW], tester: [0.73, ROW] },
  hand_in: { writer: [0.3, ROW], checker: [0.7, ROW], again: [0.5, 0.82] },
  swe_team: { root: [0.14, ROW], tasks: [0.32, ROW], swe: [0.5, ROW], feedback: [0.68, 0.63], reviewer: [0.86, ROW], results: [0.68, 0.13], team_chat: [0.68, 0.83] },
  deep_research: { root: [0.08, ROW], questions: [0.19, ROW], planner: [0.3, ROW], researcher: [0.51, ROW], tasks: [0.615, 0.63], synthesizer: [0.72, ROW], critic: [0.92, ROW], final: [0.82, 0.13], feedback: [0.615, 0.84] },
  general: { general: [0.36, ROW], add_timer: [0.63, 0.32], bash: [0.63, 0.62] },
  web_tester: { web_tester: [0.36, ROW], browser: [0.63, 0.32], 'read · glob · grep': [0.63, 0.62] },
  qq: { 'qq-group-chat': [0.36, ROW], qq_feed: [0.61, 0.24], qq_send: [0.65, 0.47], qq_sticker: [0.61, 0.7] },
}
/** A narrow stage has a zigzag that begins at the top left, and leaves the top free for what is said. */
const NARROW = {
  living_graph: { root: [0.2, 0.26], writer: [0.78, 0.42], checker: [0.26, 0.72], remarks: [0.68, 0.7] },
  another_machine: { root: [0.28, 0.3], tester: [0.7, 0.7] },
  hand_in: { writer: [0.24, 0.32], checker: [0.74, 0.6], again: [0.26, 0.64] },
  swe_team: { root: [0.2, 0.26], tasks: [0.56, 0.23], swe: [0.78, 0.4], feedback: [0.57, 0.62], reviewer: [0.24, 0.67], results: [0.15, 0.46], team_chat: [0.66, 0.78] },
  deep_research: { root: [0.2, 0.25], questions: [0.55, 0.22], planner: [0.8, 0.36], feedback: [0.55, 0.5], researcher: [0.3, 0.5], tasks: [0.53, 0.65], synthesizer: [0.79, 0.62], critic: [0.27, 0.8], final: [0.13, 0.66] },
  general: { general: [0.26, 0.46], add_timer: [0.72, 0.36], bash: [0.7, 0.6] },
  web_tester: { web_tester: [0.26, 0.46], browser: [0.7, 0.36], 'read · glob · grep': [0.7, 0.6] },
  qq: { 'qq-group-chat': [0.26, 0.46], qq_feed: [0.68, 0.3], qq_send: [0.74, 0.47], qq_sticker: [0.68, 0.64] },
}
/** Edges that go around what stands between their ends. */
const BENDS = {
  living_graph: { 'root checker': 0.15 },
  swe_team: { 'swe root': -0.16, 'reviewer root': -0.16, 'feedback root': 0.17 },
  deep_research: { 'feedback root': 0.1, 'final root': -0.08, 'tasks root': 0.17 },
}
const NARROW_BENDS = {
  swe_team: { 'swe root': 0.1, 'swe reviewer': -0.12, 'reviewer root': -0.4 },
}
/** How high the water stands, as a share of the stage. */
export const LEVEL = { wide: 0.42, narrow: 0.31 }
export const isNarrow = (world) => world.labels && world.w < SMALL
const placesOf = (key, world) => (isNarrow(world) ? NARROW : PLACES)[key]
const bend = (world, key, ...ids) => (isNarrow(world) ? NARROW_BENDS : BENDS)[key]?.[ids.join(' ')] ?? 0

/** Draws a channel, wire, timer or tool with its edges, as far as the creatures of it are there. */
function connect(world, key, row) {
  const at = placesOf(key, world)
  const has = (id) => world.nodes.has(id)
  if (row.k === 'channel') {
    world.channel(row.id, at[row.id])
    for (const id of row.send.filter(has)) world.edge(id, row.id, row.listen.includes(id) ? 'both' : 'send')
    for (const id of row.listen.filter(has)) if (!row.send.includes(id)) world.edge(row.id, id, 'listen', { faint: id === 'root', bend: bend(world, key, row.id, id) })
  } else if (row.k === 'wire') {
    for (const id of row.from.filter(has)) world.edge(id, row.to, 'wire', { bend: bend(world, key, id, row.to) })
  } else {
    world.channel(row.id, at[row.id], { kind: row.k, name: row.fact ? `${row.id} ${row.fact}` : row.id })
    if (row.k === 'timer') world.edge(row.id, row.at[0], 'plain')
    else world.edge(row.at[0], row.id, 'plain')
  }
}

function spawn(world, key, id) {
  world.creature(id, placesOf(key, world)[id], { from: 'root' })
  world.edge('root', id, 'parent', { bend: bend(world, key, 'root', id) })
}

/** Puts a team on a stage, as its config describes it; `whole` adds what comes later. */
export function plant(world, key, whole = false) {
  const { who, rows, machines = {} } = pageData.teams[key]
  const at = placesOf(key, world)
  for (const [name, id] of Object.entries(machines)) world.machine(name === 'here' ? t('here') : name, at[id])
  for (const { id, lead, later } of who) {
    if (!later) world.creature(id, at[id], { land: !!lead })
    else if (whole) spawn(world, key, id)
  }
  for (const row of rows) if (whole || !row.later) connect(world, key, row)
}

const firstLine = (text) => text.replace(/[*`]/g, '').split('\n')[0]
const along = (world, end, id) => {
  for (const edge of world.edges.values()) if (edge.kind === 'plain' && edge[end] === id) world.bead(edge)
}

/** The way of a message to one creature: along the line between it and the one that spawned it. */
const direct = (from, to) => change((w) => {
  const [down, up] = [w.edges.get(`parent:${from}>${to}`), w.edges.get(`parent:${to}>${from}`)]
  if (down ?? up) w.bead(down ?? up, !down)
}, HOP + 0.5)

/** How one event of a replay is shown; a change of state belongs to the event after it. */
function beat(key, [kind, who, what]) {
  const { who: creatures, rows } = pageData.teams[key]
  switch (kind) {
    case 'me':
      return says(what ?? (creatures.find((creature) => creature.lead) ?? creatures[0]).id, firstLine(who), t('you'))
    case 'on':
      return change((w) => w.state(who, 'working'), 0)
    case 'off':
      return change((w) => w.state(who, 'idle'), 0)
    case 'say':
      return says(who, firstLine(what))
    case 'ask':
      return says(who, firstLine(what), t('asks'))
    case 'wire':
      return wires(who, what)
    case 'direct':
      return direct(who, what)
    case 'link':
      return change((w) => connect(w, key, rows.find((row) => row.k === 'wire' && row.from.includes(who) && row.to === what)))
    case 'open':
      return change((w) => connect(w, key, rows.find((row) => row.id === what)))
    case 'close':
      return change((w) => w.cut(what), GROW)
    case 'timer':
      return change((w) => along(w, 'a', 'add_timer'), LOOK)
    case 'tool':
      return change((w) => along(w, 'b', what), LOOK)
    case 'send': {
      const [act, seconds] = sends(who, what)
      return change((w) => {
        w.edge(who, what, 'send')
        act(w)
      }, seconds)
    }
    case 'add':
      return change((w) => {
        spawn(w, key, who)
        for (const row of rows) if (!row.later) connect(w, key, row)
      })
    case 'gone':
      return change((w) => {
        w.move(who, w.nodes.get('root').at)
        w.cut(who)
      })
  }
}

/** A message with words is read first, and then goes on its way. */
const beats = (key, [kind, who, what, words]) => [...(words ? [says(who, firstLine(words))] : []), beat(key, [kind, who, what])]

/** Turns a recorded session into a story: one event after the other, each long enough to read. */
export const replay = (key) => [scene(key, [change((w) => plant(w, key), LOOK), ...pageData.teams[key].tape.flatMap((event) => beats(key, event)), change(() => {}, LOOK * 1.5)])]
