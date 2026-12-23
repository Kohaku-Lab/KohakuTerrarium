import { GROW, LOOK, change, says, scene, sends, wires } from '../../graph/beats.js'
import { Player, calm } from '../../graph/player.js'
import { World } from '../../graph/world.js'
import { STATES, jarName, pageData, t } from '../data.js'
import { playButton, waits } from '../hands.js'

const GENERAL = { tools: 18, triggers: 2 }
const BODY = {
  adaptive_team: { root: { tools: 3 } },
  web_tester: { web_tester: { tools: 4 } },
  qq: { 'qq-group-chat': { tools: 7, triggers: 1 } },
}
const PLACES = {
  swe_team: { root: [0.5, 0.2], swe: [0.3, 0.62], reviewer: [0.7, 0.62], tasks: [0.33, 0.29], results: [0.67, 0.29], feedback: [0.5, 0.7], team_chat: [0.5, 0.9] },
  deep_research: { root: [0.5, 0.2], planner: [0.3, 0.42], researcher: [0.7, 0.42], synthesizer: [0.7, 0.82], critic: [0.3, 0.82], questions: [0.33, 0.2], tasks: [0.62, 0.62], final: [0.42, 0.58], feedback: [0.21, 0.65] },
  adaptive_team: { root: [0.5, 0.2], 'worker-1': [0.3, 0.72], german: [0.7, 0.72], tasks: [0.5, 0.56], team_chat: [0.3, 0.36] },
  general: { general: [0.5, 0.6], add_timer: [0.22, 0.4], bash: [0.78, 0.4] },
  web_tester: { web_tester: [0.5, 0.6], browser: [0.24, 0.36], 'read · glob · grep': [0.74, 0.36] },
  qq: { 'qq-group-chat': [0.5, 0.6], qq_feed: [0.2, 0.42], qq_send: [0.78, 0.34], qq_sticker: [0.8, 0.72] },
}
const BEND = { 'swe_team swe reviewer': 0.04, 'swe_team swe root': -0.14, 'swe_team reviewer root': 0.14, 'adaptive_team worker-1 root': 0.18, 'adaptive_team german root': -0.18 }
const bend = (...ids) => BEND[ids.join(' ')] ?? 0
const LEVEL = 0.38
/** On a narrow stage the graph leaves the top free for what is said. */
const lowered = ([x, y]) => [0.5 + (x - 0.5) * 1.5, 0.17 + y * 0.8]
const placesOf = (key, narrow) => (narrow ? Object.fromEntries(Object.entries(PLACES[key]).map(([id, at]) => [id, lowered(at)])) : PLACES[key])

/** Puts a team on a stage, as its config describes it. */
function plant(world, key) {
  const { who, rows } = pageData.teams[key]
  const at = placesOf(key, world.labels && world.w < 900)
  const has = (id) => world.nodes.has(id)
  for (const { id, lead, later } of who) {
    if (!later) world.creature(id, at[id], { body: { ...(BODY[key]?.[id] ?? GENERAL), privileged: !!lead }, land: !!lead, flip: at[id][0] > 0.6 })
  }
  for (const row of rows) {
    if (row.k === 'channel') {
      world.channel(row.id, at[row.id])
      for (const id of row.send.filter(has)) world.edge(id, row.id, row.listen.includes(id) ? 'both' : 'send')
      for (const id of row.listen.filter(has)) if (!row.send.includes(id)) world.edge(row.id, id, 'listen', { faint: id === 'root' })
    } else if (row.k === 'wire') {
      for (const id of row.from.filter(has)) world.edge(id, row.to, 'wire', { bend: bend(key, id, row.to) })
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

/** How one recorded event is shown, or nothing when the graph has no place for it. */
function beat(key, [, kind, who, what]) {
  const { who: creatures, rows } = pageData.teams[key]
  switch (kind) {
    case 'me':
      return says((creatures.find((creature) => creature.lead) ?? creatures[0]).id, who, t('you'))
    case 'on':
      return change((w) => w.state(who, 'working'), 0.7)
    case 'off':
      return change((w) => w.state(who, 'idle'), 0.7)
    case 'say':
      return says(who, firstLine(what))
    case 'wire':
      return wires(who, what)
    case 'timer':
      return change((w) => along(w, 'a', 'add_timer'), LOOK)
    case 'tool':
      return rows.some((row) => row.id === what && row.k === 'tool') ? change((w) => along(w, 'b', what), LOOK) : null
    case 'send': {
      const [act, seconds] = sends(who, what)
      return change((w) => {
        w.edge(who, what, 'send')
        act(w)
      }, seconds)
    }
    case 'add':
      return change((w) => {
        w.creature(who, placesOf(key, w.w < 900)[who], { from: 'root', body: GENERAL, flip: true })
        w.edge('root', who, 'parent')
        w.edge('tasks', who, 'listen')
        w.edge(who, 'root', 'wire', { bend: bend(key, who, 'root') })
      }, GROW + LOOK)
    case 'gone':
      return change((w) => {
        w.move(who, w.nodes.get('root').at)
        w.cut(who)
      }, GROW + LOOK)
  }
  return null
}

/** Turns a recorded session into a story: one event after the other, each long enough to read. */
export const replay = (key) => [scene(key, [change((w) => plant(w, key), LOOK), ...pageData.teams[key].tape.map((event) => beat(key, event)).filter(Boolean), change(() => {}, LOOK * 2)])]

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
  const world = new World(stage, { r: radius(), words: STATES, level: LEVEL, groupName: jarName })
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
    const mini = new World(button.firstChild, { r: 12, cell: 5, words: STATES, labels: false, glassPad: 9, level: LEVEL })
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
    world.level = stage.clientWidth < 900 ? 0.17 + LEVEL * 0.8 : LEVEL
    world.size()
    world.redraw()
    player.seek(player.time)
  }).observe(stage)
  pick(items[0])
}
