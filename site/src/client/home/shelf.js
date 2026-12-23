import { GROW, LOOK, change, says, scene, sends, wires } from '../../graph/beats.js'
import { Player, calm } from '../../graph/player.js'
import { NARROW as SMALL, World } from '../../graph/world.js'
import { STATES, jarName, pageData, t } from '../data.js'
import { playButton, waits } from '../hands.js'

const GENERAL = { tools: 18, triggers: 2 }
const BODY = {
  adaptive_team: { root: { tools: 3 } },
  web_tester: { web_tester: { tools: 4 } },
  qq: { 'qq-group-chat': { tools: 7, triggers: 1 } },
}
/** The leader is at the left and its team to the right of it, in one row; channels are between them, above or below. */
const ROW = 0.46
const PLACES = {
  swe_team: { root: [0.14, ROW], tasks: [0.32, ROW], swe: [0.5, ROW], feedback: [0.68, 0.63], reviewer: [0.86, ROW], results: [0.68, 0.13], team_chat: [0.68, 0.83] },
  deep_research: { root: [0.08, ROW], questions: [0.19, ROW], planner: [0.3, ROW], researcher: [0.51, ROW], tasks: [0.615, 0.63], synthesizer: [0.72, ROW], critic: [0.92, ROW], final: [0.82, 0.13], feedback: [0.615, 0.84] },
  adaptive_team: { root: [0.16, ROW], team_chat: [0.33, ROW], 'worker-1': [0.5, ROW], tasks: [0.5, 0.86], german: [0.84, ROW] },
  general: { general: [0.36, ROW], add_timer: [0.63, 0.32], bash: [0.63, 0.62] },
  web_tester: { web_tester: [0.36, ROW], browser: [0.63, 0.32], 'read · glob · grep': [0.63, 0.62] },
  qq: { 'qq-group-chat': [0.36, ROW], qq_feed: [0.61, 0.24], qq_send: [0.65, 0.47], qq_sticker: [0.61, 0.7] },
}
/** A narrow stage has a zigzag that begins at the top left, and leaves the top free for what is said. */
const NARROW = {
  swe_team: { root: [0.2, 0.26], tasks: [0.56, 0.23], swe: [0.78, 0.4], feedback: [0.57, 0.62], reviewer: [0.24, 0.67], results: [0.15, 0.46], team_chat: [0.66, 0.78] },
  deep_research: { root: [0.2, 0.25], questions: [0.55, 0.22], planner: [0.8, 0.36], feedback: [0.55, 0.5], researcher: [0.3, 0.5], tasks: [0.53, 0.65], synthesizer: [0.79, 0.62], critic: [0.27, 0.8], final: [0.13, 0.66] },
  adaptive_team: { root: [0.2, 0.26], team_chat: [0.56, 0.23], 'worker-1': [0.78, 0.42], tasks: [0.5, 0.55], german: [0.24, 0.73] },
  general: { general: [0.26, 0.46], add_timer: [0.72, 0.36], bash: [0.7, 0.6] },
  web_tester: { web_tester: [0.26, 0.46], browser: [0.7, 0.36], 'read · glob · grep': [0.7, 0.6] },
  qq: { 'qq-group-chat': [0.26, 0.46], qq_feed: [0.68, 0.3], qq_send: [0.74, 0.47], qq_sticker: [0.68, 0.64] },
}
/** Edges that go around what stands between their ends. */
const BENDS = {
  swe_team: { 'swe root': -0.16, 'reviewer root': -0.16, 'feedback root': 0.17 },
  deep_research: { 'feedback root': 0.1, 'final root': -0.08, 'tasks root': 0.17 },
  adaptive_team: { 'worker-1 root': -0.16, 'german root': -0.21, 'root german': 0.15 },
}
const NARROW_BENDS = {
  swe_team: { 'swe root': 0.1, 'swe reviewer': -0.12, 'reviewer root': -0.4 },
  adaptive_team: { 'worker-1 root': 0.12, 'german root': 0.12 },
}
const LEVEL = { wide: 0.42, narrow: 0.31 }
const isNarrow = (world) => world.labels && world.w < SMALL
const placesOf = (key, world) => (isNarrow(world) ? NARROW : PLACES)[key]
const bend = (world, key, ...ids) => (isNarrow(world) ? NARROW_BENDS : BENDS)[key]?.[ids.join(' ')] ?? 0

/** Puts a team on a stage, as its config describes it. */
function plant(world, key) {
  const { who, rows } = pageData.teams[key]
  const at = placesOf(key, world)
  const has = (id) => world.nodes.has(id)
  for (const { id, lead, later } of who) {
    if (!later) world.creature(id, at[id], { body: { ...(BODY[key]?.[id] ?? GENERAL), privileged: !!lead }, land: !!lead, flip: at[id][0] > 0.6 })
  }
  for (const row of rows) {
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
}

const firstLine = (text) => text.replace(/[*`]/g, '').split('\n')[0]
const along = (world, end, id) => {
  for (const edge of world.edges.values()) if (edge.kind === 'plain' && edge[end] === id) world.bead(edge)
}

/** How one event of a replay is shown; a change of state belongs to the event after it. */
function beat(key, [kind, who, what]) {
  const { who: creatures } = pageData.teams[key]
  switch (kind) {
    case 'me':
      return says((creatures.find((creature) => creature.lead) ?? creatures[0]).id, firstLine(who), t('you'))
    case 'on':
      return change((w) => w.state(who, 'working'), 0)
    case 'off':
      return change((w) => w.state(who, 'idle'), 0)
    case 'say':
      return says(who, firstLine(what))
    case 'wire':
      return wires(who, what)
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
        w.creature(who, placesOf(key, w)[who], { from: 'root', body: GENERAL, flip: true })
        w.edge('root', who, 'parent', { bend: bend(w, key, 'root', who) })
        w.edge('tasks', who, 'listen')
        w.edge(who, 'root', 'wire', { bend: bend(w, key, who, 'root') })
      }, GROW + LOOK)
    case 'gone':
      return change((w) => {
        w.move(who, w.nodes.get('root').at)
        w.cut(who)
      }, GROW + LOOK)
  }
}

/** Turns a recorded session into a story: one event after the other, each long enough to read. */
export const replay = (key) => [scene(key, [change((w) => plant(w, key), LOOK), ...pageData.teams[key].tape.map((event) => beat(key, event)), change(() => {}, LOOK * 1.5)])]

/** Turns the list of teams into a row of small graphs and one large stage. */
export function shelf(list) {
  const show = document.createElement('div')
  show.className = 'show'
  const stage = document.createElement('div')
  stage.className = 'stage'
  show.append(stage)
  list.before(show)
  list.classList.add('live')
  const radius = () => (stage.clientWidth < 640 ? 24 : 40)
  const world = new World(stage, { r: radius(), words: STATES, level: LEVEL.wide, groupName: jarName })
  const items = [...list.children]
  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'button'
  show.append(button)
  const player = new Player(world, { scenes: replay(items[0].dataset.team), onPlay: (playing) => shows(playing) })
  const shows = playButton(button, () => (player.playing ? player.pause() : player.play()))
  waits(stage, (value) => player.hold(value))
  const pick = (item) => {
    for (const other of items) {
      other.classList.toggle('open', other === item)
      other.querySelector('h3 button').setAttribute('aria-pressed', other === item)
    }
    player.setScenes(replay(item.dataset.team))
    button.hidden = !pageData.teams[item.dataset.team].tape.length
    player.seek(0)
    if (calm() || button.hidden) player.pause()
    else player.play()
  }
  for (const item of items) {
    const title = item.querySelector('h3')
    const button = document.createElement('button')
    button.type = 'button'
    button.innerHTML = '<span class="mini"></span>'
    button.append(...title.childNodes)
    title.append(button)
    button.addEventListener('click', () => pick(item))
    const mini = new World(button.firstChild, { r: 12, cell: 5, words: STATES, labels: false, glassPad: 9, level: LEVEL.wide })
    const draw = () => {
      mini.reset()
      mini.size()
      mini.jump(() => plant(mini, item.dataset.team))
    }
    draw()
    new ResizeObserver(draw).observe(button.firstChild)
  }
  new ResizeObserver(() => {
    world.r = radius()
    world.level = stage.clientWidth < SMALL ? LEVEL.narrow : LEVEL.wide
    world.size()
    world.redraw()
    player.seek(player.time)
  }).observe(stage)
  pick(items[0])
}
