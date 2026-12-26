/** Draws the picture named in the address, `picture.html?name=story&lang=en&theme=dark&form=wide`. `step_` moves its clock, `file_` writes a story as a file. */
import { CAST } from '../../src/figures/cast.mjs'
import { gems } from '../../src/figures/gems.mjs'
import { animal, figure, looksOf } from '../../src/figures/pictures.mjs'
import { GROW, LOOK, along, change, says, scene, sends, wires } from '../../src/graph/beats.js'
import known from '../../src/data/looks.json' with { type: 'json' }
import { bake } from './bake.js'
import WORDS from './words.mjs'

const asked = new URLSearchParams(location.search)
const lang = asked.get('lang')
const tall = asked.get('form') === 'tall'
const t = (key) => WORDS[key][['en', 'zh', 'zh-CN'].indexOf(lang)]
const stage = document.getElementById('stage')
document.body.classList.toggle('tall', tall)
const caption = document.getElementById('caption')
const states = { idle: t('idle'), working: t('working'), waiting: t('waiting') }
const asset = (file) => new URL(`../../src/${file.slice(2)}`, import.meta.url).href

/** A page of the site brings its words and looks along; so does this one. */
const data = Object.assign(document.createElement('script'), { type: 'application/json', id: 'page-data' })
data.textContent = JSON.stringify({ words: Object.fromEntries(Object.entries(states).map(([state, word]) => [`state.${state}`, word])), looks: looksOf(asset, Object.values(CAST)) })
document.body.append(data)
const { World } = await import('../../src/graph/world.js')

/** How much faster the story runs than on the website, where one can stop it. */
const PACE = 1.15

/** Empty space below a graph, so that the text after it stands clear of its names. */
const FOOT = 20
const size = (w, h, foot = 0) => {
  document.body.style.setProperty('--foot', `${foot}px`)
  document.body.style.setProperty('--w', `${w}px`)
  document.body.style.setProperty('--h', `${h}px`)
}
const plant = (options) => new World(stage, { words: states, level: 0.45, large: true, ...options })

/** A story as a list of `[time, action]`, played by `step`. */
function film(world, scenes) {
  const steps = []
  let length = 0
  for (const one of scenes) {
    steps.push([length, () => (caption.textContent = one.name)])
    for (const [at, act] of one.steps) steps.push([length + at, act])
    length += one.length
  }
  let time = 0
  let next = 0
  const step = (dt) => {
    while (next < steps.length && steps[next][0] <= time) steps[next++][1](world)
    world.step(dt)
    time += dt
  }
  const file = async () =>
    bake({
      world,
      wide: Math.round(world.r * 2.12),
      low: world.r * 0.98,
      length: length / PACE,
      advance: (dt) => step(dt * PACE),
      caption: () => caption.textContent,
      width: document.body.clientWidth,
      height: document.body.clientHeight,
      foot: FOOT,
    })
  return { step, file }
}

const ROW = 0.5
const UNDER = 0.79
const WIDE = {
  alone: { root: [0.085, ROW], tasks: [0.29, ROW], swe: [0.5, ROW], feedback: [0.71, UNDER], reviewer: [0.915, ROW] },
  grown: { root: [0.085, ROW], tasks: [0.225, ROW], swe: [0.365, ROW], feedback: [0.505, UNDER], reviewer: [0.645, ROW], tester: [0.915, ROW] },
  beside: { root: [0.085, ROW], tasks: [0.215, ROW], swe: [0.345, ROW], feedback: [0.465, UNDER], reviewer: [0.585, ROW], docs: [0.75, ROW], researcher: [0.915, ROW] },
  bends: { wire: 0.07, child: 0.12, answer: 0.12 },
}
const NARROW = {
  alone: { root: [0.2, 0.24], tasks: [0.6, 0.22], swe: [0.78, 0.47], feedback: [0.56, 0.8], reviewer: [0.22, 0.75] },
  grown: { root: [0.2, 0.22], tasks: [0.6, 0.2], swe: [0.78, 0.38], feedback: [0.6, 0.64], reviewer: [0.2, 0.52], tester: [0.76, 0.79] },
  beside: { root: [0.2, 0.22], tasks: [0.6, 0.2], swe: [0.78, 0.38], feedback: [0.6, 0.64], reviewer: [0.2, 0.52], docs: [0.38, 0.78], researcher: [0.78, 0.79] },
  bends: { wire: 0.08, child: -0.25, answer: 0.1 },
}

function story() {
  size(tall ? 324 : 830, tall ? 560 : 300, FOOT)
  caption.hidden = false
  stage.className = 'captioned'
  const { alone, grown, beside, bends } = tall ? NARROW : WIDE
  const world = plant({ r: tall ? 40 : 50, glassPad: tall ? 22 : 18, level: tall ? 0.3 : 0.44 })
  const state = (id, value) => (w) => w.state(id, value)
  const gather = (w, spots) => ['root', 'tasks', 'swe', 'reviewer', 'feedback'].forEach((id) => w.move(id, spots[id]))
  world.jump(() => {
    world.creature('root', alone.root, { land: true, state: 'working' })
    world.creature('swe', alone.swe)
    world.creature('reviewer', alone.reviewer)
    world.channel('tasks', alone.tasks)
    world.channel('feedback', alone.feedback)
    world.edge('root', 'tasks', 'send')
    world.edge('tasks', 'swe', 'listen')
    world.edge('swe', 'reviewer', 'wire', { bend: bends.wire })
    world.edge('reviewer', 'feedback', 'send')
    world.edge('feedback', 'swe', 'listen')
  })
  return film(world, [
    scene(t('scene.work'), [
      says('root', t('say.ask'), t('you')),
      sends('root', 'tasks'),
      along((w) => { w.state('swe', 'working'); w.state('root', 'idle') }, wires('swe', 'reviewer')),
      along((w) => { w.state('reviewer', 'working'); w.state('swe', 'idle') }, says('reviewer', t('say.more'))),
    ]),
    scene(t('scene.spawn'), [
      change((w) => {
        gather(w, grown)
        w.creature('tester', grown.tester, { from: 'reviewer', state: 'working' })
        w.edge('reviewer', 'tester', 'parent', { bend: bends.child })
        w.edge('tester', 'reviewer', 'wire', { bend: bends.answer })
      }, GROW + 1.4),
      says('tester', t('say.tested')),
      wires('tester', 'reviewer'),
      change((w) => { w.move('tester', alone.reviewer); w.cut('tester'); gather(w, alone) }, GROW + 1),
    ]),
    scene(t('scene.join'), [
      change((w) => {
        gather(w, beside)
        w.creature('researcher', beside.researcher, { state: 'working' })
      }, GROW + 0.8),
      change((w) => {
        w.channel('docs', beside.docs)
        w.edge('reviewer', 'docs', 'both')
        w.edge('researcher', 'docs', 'both')
      }, GROW + 0.6),
      says('reviewer', t('say.which')),
      sends('reviewer', 'docs'),
      says('researcher', t('say.rfc')),
    ]),
    scene(t('scene.part'), [
      change((w) => w.cut('docs'), GROW + 0.6),
      change((w) => { w.cut('researcher'); gather(w, alone); w.state('reviewer', 'idle') }, GROW + 0.6),
      along(state('root', 'waiting'), says('root', t('say.done'))),
    ]),
  ])
}

/** A creature of a team spawns one more. */
function spawn() {
  size(tall ? 324 : 830, tall ? 408 : 270, FOOT)
  const world = plant({ r: tall ? 40 : 52, glassPad: 20, level: tall ? 0.46 : 0.56 })
  world.jump(() => {
    world.creature('root', tall ? [0.2, 0.36] : [0.1, 0.57], { land: true })
    world.creature('writer', tall ? [0.78, 0.34] : [0.42, 0.57], { state: 'working' })
    world.channel('tasks', tall ? [0.5, 0.33] : [0.26, 0.57])
    world.edge('root', 'tasks', 'send')
    world.edge('tasks', 'writer', 'listen')
    world.creature('german', tall ? [0.42, 0.755] : [0.88, 0.57], { from: 'writer', state: 'working' })
    world.edge('writer', 'german', 'parent', { bend: tall ? -0.12 : 0.12 })
    world.edge('german', 'writer', 'wire', { bend: tall ? -0.12 : 0.12 })
  })
  world.say('writer', t('say.german'))
  pose(world, { writer: 2, german: 2 })
  return { step: (dt) => world.step(dt) }
}

/** Shows who works in one frame of her work: a picture that does not move is the same each time it is made. */
function pose(world, frames) {
  for (const [id, frame] of Object.entries(frames)) {
    const { look, figure: drawnOne } = world.nodes.get(id)
    const { columns, ms, width, height } = known.girls[look].loops.work
    const rows = Math.ceil(ms.length / columns)
    const at = [((frame % columns) / (columns - 1)) * 100, (Math.floor(frame / columns) / (rows - 1)) * 100]
    drawnOne.el.innerHTML = `<i class="pose" style="width:${width * 100}%;height:${height * 100}%;background:url(${asset(`./assets/looks/${look}-work.webp`)}) ${at[0]}% ${at[1]}% / ${columns * 100}% ${rows * 100}%"></i>`
  }
}

/** Two terrariums in the moment in which they become one. */
function join() {
  size(tall ? 324 : 830, tall ? 430 : 270, FOOT)
  const world = plant({ r: tall ? 40 : 52, glassPad: 20, level: tall ? 0.42 : 0.56 })
  const at = tall
    ? { clerk: [0.22, 0.32], orders: [0.74, 0.29], care: [0.4, 0.59], gardener: [0.76, 0.76] }
    : { clerk: [0.32, 0.57], orders: [0.11, 0.57], care: [0.52, 0.57], gardener: [0.88, 0.57] }
  world.jump(() => {
    world.channel('orders', at.orders)
    world.creature('clerk', at.clerk, { land: true, state: 'working' })
    world.edge('orders', 'clerk', 'listen')
    world.creature('gardener', at.gardener)
    world.channel('care', at.care)
    world.edge('clerk', 'care', 'both')
  })
  world.edge('gardener', 'care', 'both')
  for (let i = 0; i < 9; i += 1) world.step(0.1)
  world.say('clerk', t('say.sun'))
  pose(world, { clerk: 6 })
  return { step: () => world.step(0.001) }
}

/** How wide an axolotl of a height is. */
const stageAnimal = (high) => (high * known.animals.axolotl.width) / known.animals.axolotl.height
const note = (x, y, html, side = '') => stage.insertAdjacentHTML('beforeend', `<div class="word ${side}" style="left:${x}px;top:${y}px">${html}</div>`)
/** Puts something `wide` wide on the picture, its middle at `x` and its upper edge at `y`. */
const put = (html, x, y, wide) => {
  stage.insertAdjacentHTML('beforeend', html)
  Object.assign(stage.lastElementChild.style, { position: 'absolute', left: `${x - wide / 2}px`, top: `${y}px` })
  return stage.lastElementChild
}

/** A creature, one that changed its prompt, and one that has one more tool: the gems on the string are the parts. */
function kin() {
  const [w, h, wide] = tall ? [324, 172, 88] : [830, 262, 150]
  size(w, h)
  const y = wide * 0.55
  const parts = { tools: 8, triggers: 2, subagents: 2 }
  const row = [
    ['general', {}, t('kin.base')],
    ['swe', { own: { prompt: true } }, t('kin.prompt')],
    ['my-swe', { parts: { ...parts, tools: 9 }, own: { tools: 1 } }, t('kin.tool')],
  ]
  let lines = ''
  row.forEach(([name, body, words], i) => {
    const x = w * (tall ? 0.165 : 0.145) + (i * w * (tall ? 0.67 : 0.71)) / 2
    put(figure(asset, name, { size: wide }), x, 0, wide)
    put(gems({ parts, own: {}, ...body }, wide), x, wide, wide)
    note(x, wide * 1.36, `<b>${name}</b><span class="${i ? 'own' : ''}">${words}</span>`)
    if (i) {
      const end = x - wide * 0.55
      const start = end - (tall ? 10 : 90)
      lines += `<path class="arrow" d="M${start} ${y}H${end}M${end - 7} ${y - 6}L${end} ${y}L${end - 7} ${y + 6}"/>`
    }
  })
  stage.insertAdjacentHTML('afterbegin', `<svg class="sheet">${lines}</svg>`)
  return { step() {} }
}

/** Where each part is in the drawing, in its hundredths, and on which side its name stands. */
const PARTS = {
  subagents: [6, 11, 'left'],
  triggers: [43, 52, 'left'],
  plugins: [30, 72, 'left'],
  tools: [40, 87, 'left'],
  controller: [74, 16, 'right'],
  memory: [79, 34, 'right'],
  input: [81, 56, 'right'],
  output: [52, 61, 'right'],
  prompt: [51, 84, 'right'],
}

/** The heights of the names, in parts of the picture: on a narrow one each stands near its own part. */
const ROWS = tall
  ? { left: [0.1, 0.37, 0.63, 0.9], right: [0.1, 0.29, 0.45, 0.61, 0.84] }
  : { left: [0.1, 0.367, 0.633, 0.9], right: [0.1, 0.3, 0.5, 0.7, 0.9] }

function body() {
  const [w, h, wide] = tall ? [324, 300, 150] : [830, 392, 370]
  size(w, h)
  const box = { left: (w - wide) / 2, top: (h - wide) / 2 + wide * 0.03, width: wide, height: wide }
  put(`<img src="${asset('./assets/looks/sapphire-large.webp')}" alt="" width="${wide}" height="${wide}">`, w / 2, box.top, wide)
  for (const [x, y, share] of [[10, 9.5, 0.15], [22, -1, 0.115]]) {
    const high = wide * share
    put(animal(asset, 'axolotl', high), box.left + (wide * x) / 100, box.top + (wide * y) / 100 - high / 2, stageAnimal(high))
  }
  const side = { left: Object.keys(PARTS).filter((p) => PARTS[p][2] === 'left'), right: Object.keys(PARTS).filter((p) => PARTS[p][2] === 'right') }
  let lines = ''
  for (const [name, [px, py, where]] of Object.entries(PARTS)) {
    const y = h * ROWS[where][side[where].indexOf(name)]
    const x = where === 'left' ? w * (tall ? 0.268 : 0.22) : w * (tall ? 0.745 : 0.75)
    note(x, y, `<b>${t(`part.${name}`)}</b>${tall ? '' : `<span>${t(`part.${name}.p`)}</span>`}`, where)
    const [tx, ty] = [box.left + (box.width * px) / 100, box.top + (box.height * py) / 100]
    const from = where === 'left' ? x + 8 : x - 8
    const turn = tall ? 6 : 20
    const bend = where === 'left' ? from + turn : from - turn
    lines += `<path class="lead" d="M${from} ${y}H${bend}L${tx} ${ty}"/><circle class="end" cx="${tx}" cy="${ty}" r="3.4"/>`
  }
  stage.insertAdjacentHTML('beforeend', `<svg class="sheet">${lines}</svg>`)
  return { step() {} }
}

document.documentElement.lang = lang === 'zh' ? 'zh-TW' : lang
document.documentElement.dataset.theme = asked.get('theme')
await document.fonts.ready
const { step, file } = { story, spawn, join, kin, body }[asked.get('name')]()
Object.assign(window, { step_: step, file_: file })
if (!file) step(0.01)
document.body.dataset.ready = ''
