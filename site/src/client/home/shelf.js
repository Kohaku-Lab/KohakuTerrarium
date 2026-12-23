import { Player, calm } from '../../graph/player.js'
import { World } from '../../graph/world.js'
import { STATES, jarName, pageData, t } from '../data.js'

const GENERAL = { tools: 18, triggers: 2 }
const BODY = {
  adaptive_team: { root: { tools: 3 } },
  web_tester: { web_tester: { tools: 4 } },
  qq: { 'qq-group-chat': { tools: 7, triggers: 1 } },
}
const PLACES = {
  swe_team: { root: [0.5, 0.2], swe: [0.17, 0.6], reviewer: [0.83, 0.6], tasks: [0.29, 0.3], results: [0.71, 0.3], feedback: [0.5, 0.57], team_chat: [0.5, 0.88] },
  deep_research: { root: [0.5, 0.2], planner: [0.13, 0.42], researcher: [0.87, 0.42], synthesizer: [0.8, 0.8], critic: [0.2, 0.8], questions: [0.28, 0.25], tasks: [0.7, 0.56], final: [0.4, 0.52], feedback: [0.1, 0.63] },
  adaptive_team: { root: [0.5, 0.2], 'worker-1': [0.2, 0.68], german: [0.8, 0.68], tasks: [0.5, 0.52], team_chat: [0.17, 0.36] },
  general: { general: [0.5, 0.6], add_timer: [0.22, 0.4], bash: [0.78, 0.4] },
  web_tester: { web_tester: [0.5, 0.6], browser: [0.24, 0.36], 'read · glob · grep': [0.74, 0.36] },
  qq: { 'qq-group-chat': [0.5, 0.6], qq_feed: [0.2, 0.42], qq_send: [0.78, 0.34], qq_sticker: [0.8, 0.72] },
}
const BEND = { 'swe_team swe reviewer': 0.12, 'swe_team swe root': -0.2, 'swe_team reviewer root': 0.2, 'adaptive_team worker-1 root': 0.18, 'adaptive_team german root': -0.18 }
const bend = (...ids) => BEND[ids.join(' ')] ?? 0
const LEVEL = 0.38

/** Puts a team on a stage, as its config describes it. */
function plant(world, key) {
  const { who, rows } = pageData.teams[key]
  const at = PLACES[key]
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

/** What one recorded event does on the stage. */
function act(key, [, kind, who, what]) {
  const at = PLACES[key]
  const creatures = pageData.teams[key].who
  switch (kind) {
    case 'me':
      return (w) => w.say((creatures.find((creature) => creature.lead) ?? creatures[0]).id, who, 2.6, t('you'))
    case 'on':
      return (w) => w.state(who, 'working')
    case 'off':
      return (w) => w.state(who, 'idle')
    case 'say':
      return (w) => w.say(who, firstLine(what), 2.6)
    case 'wire':
      return (w) => w.wire(who, what)
    case 'timer':
      return (w) => along(w, 'a', 'add_timer')
    case 'tool':
      return (w) => along(w, 'b', what)
    case 'send':
      return (w) => {
        w.edge(who, what, 'send')
        w.send(who, what)
      }
    case 'add':
      return (w) => {
        w.creature(who, at[who], { from: 'root', body: GENERAL, flip: true })
        w.edge('root', who, 'parent')
        w.edge('tasks', who, 'listen')
        w.edge(who, 'root', 'wire', { bend: bend(key, who, 'root') })
      }
    case 'gone':
      return (w) => {
        w.move(who, at.root)
        w.cut(who)
      }
  }
  return () => {}
}

/** Turns a recorded session into the steps of a story; silences longer than 3 s are shortened. */
function replay(key) {
  const steps = [[0, (w) => plant(w, key)]]
  let time = 0.8
  let last = 0
  for (const event of pageData.teams[key].tape) {
    time += Math.min(3, event[0] - last) * 1.25
    last = event[0]
    steps.push([time, act(key, event)])
  }
  return [{ name: key, length: time + 3, steps }]
}

/** Turns the list of teams into a row of small graphs and one large stage. */
export function shelf(list) {
  const stage = document.createElement('div')
  stage.className = 'stage'
  list.before(stage)
  list.classList.add('live')
  const radius = () => (stage.clientWidth < 640 ? 24 : 34)
  const world = new World(stage, { r: radius(), words: STATES, level: LEVEL, groupName: jarName })
  const items = [...list.children]
  const player = new Player(world, { scenes: replay(items[0].dataset.team) })
  const pick = (item) => {
    for (const other of items) {
      other.classList.toggle('open', other === item)
      other.querySelector('h3 button').setAttribute('aria-pressed', other === item)
    }
    player.setScenes(replay(item.dataset.team))
    player.seek(0)
    if (!calm()) player.play()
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
    world.size()
    world.redraw()
    player.wake()
  }).observe(stage)
  pick(items[0])
}
