/** Draws the picture named in the address, `picture.html?name=story&lang=en&theme=dark&form=wide`. `step_` moves its clock, `file_` writes a story as a file. */
import { drawCreature } from '../../../art/creatures/index.mjs'
import { GROW, LOOK, along, change, says, scene, sends, wires } from '../../src/graph/beats.js'
import { World } from '../../src/graph/world.js'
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

const LEAD = { tools: 3, privileged: true }
/** How much faster the story runs than on the website, where one can stop it. */
const PACE = 1.15
const WORKER = { tools: 18, triggers: 2 }

const size = (w, h) => {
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
      length: length / PACE,
      advance: (dt) => step(dt * PACE),
      caption: () => caption.textContent,
      width: document.body.clientWidth,
      height: document.body.clientHeight,
      css: await (await fetch('../../../art/creatures/creatures.css')).text(),
    })
  return { step, file }
}

const ROW = 0.5
const UNDER = 0.72
const WIDE = {
  alone: { root: [0.085, ROW], tasks: [0.29, ROW], swe: [0.5, ROW], feedback: [0.71, UNDER], reviewer: [0.915, ROW] },
  grown: { root: [0.085, ROW], tasks: [0.225, ROW], swe: [0.365, ROW], feedback: [0.505, UNDER], reviewer: [0.645, ROW], tester: [0.915, ROW] },
  beside: { root: [0.085, ROW], tasks: [0.215, ROW], swe: [0.345, ROW], feedback: [0.465, UNDER], reviewer: [0.585, ROW], docs: [0.75, ROW], researcher: [0.915, ROW] },
  bends: { wire: 0.07, child: 0.12, answer: 0.12 },
}
const NARROW = {
  alone: { root: [0.2, 0.24], tasks: [0.6, 0.22], swe: [0.78, 0.47], feedback: [0.56, 0.8], reviewer: [0.22, 0.75] },
  grown: { root: [0.2, 0.22], tasks: [0.6, 0.2], swe: [0.78, 0.38], feedback: [0.52, 0.585], reviewer: [0.2, 0.52], tester: [0.76, 0.79] },
  beside: { root: [0.2, 0.22], tasks: [0.6, 0.2], swe: [0.78, 0.38], feedback: [0.52, 0.585], reviewer: [0.2, 0.52], docs: [0.38, 0.78], researcher: [0.78, 0.79] },
  bends: { wire: 0.08, child: -0.25, answer: 0.1 },
}

function story() {
  size(tall ? 358 : 830, tall ? 560 : 300)
  caption.hidden = false
  stage.className = 'captioned'
  const { alone, grown, beside, bends } = tall ? NARROW : WIDE
  const world = plant({ r: tall ? 40 : 50, glassPad: tall ? 22 : 18, level: tall ? 0.3 : 0.44 })
  const state = (id, value) => (w) => w.state(id, value)
  const gather = (w, spots) => ['root', 'tasks', 'swe', 'reviewer', 'feedback'].forEach((id) => w.move(id, spots[id]))
  world.jump(() => {
    world.creature('root', alone.root, { body: LEAD, land: true, state: 'working' })
    world.creature('swe', alone.swe, { body: WORKER, flip: tall })
    world.creature('reviewer', alone.reviewer, { body: WORKER, flip: !tall })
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
        w.creature('tester', grown.tester, { from: 'reviewer', body: WORKER, flip: true, state: 'working' })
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
        w.creature('researcher', beside.researcher, { body: { ...WORKER, subagents: 2 }, state: 'working', flip: true })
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
  size(tall ? 358 : 830, tall ? 408 : 270)
  const world = plant({ r: tall ? 40 : 52, glassPad: 20, level: tall ? 0.46 : 0.56 })
  world.jump(() => {
    world.creature('root', tall ? [0.2, 0.36] : [0.1, 0.57], { body: LEAD, land: true })
    world.creature('writer', tall ? [0.78, 0.34] : [0.42, 0.57], { body: WORKER, state: 'working', flip: tall })
    world.channel('tasks', tall ? [0.5, 0.33] : [0.26, 0.57])
    world.edge('root', 'tasks', 'send')
    world.edge('tasks', 'writer', 'listen')
    world.creature('german', tall ? [0.34, 0.77] : [0.88, 0.57], { from: 'writer', body: WORKER, state: 'working', flip: !tall })
    world.edge('writer', 'german', 'parent', { bend: tall ? -0.12 : 0.12 })
    world.edge('german', 'writer', 'wire', { bend: tall ? -0.12 : 0.12 })
  })
  world.say('writer', t('say.german'))
  return { step: (dt) => world.step(dt) }
}

/** Two terrariums in the moment in which they become one. */
function join() {
  size(tall ? 358 : 830, tall ? 430 : 270)
  const world = plant({ r: tall ? 40 : 52, glassPad: 20, level: tall ? 0.42 : 0.56 })
  const at = tall
    ? { clerk: [0.22, 0.32], orders: [0.74, 0.29], care: [0.4, 0.59], gardener: [0.76, 0.76] }
    : { clerk: [0.32, 0.57], orders: [0.11, 0.57], care: [0.52, 0.57], gardener: [0.88, 0.57] }
  world.jump(() => {
    world.channel('orders', at.orders)
    world.creature('clerk', at.clerk, { body: LEAD, land: true, state: 'working', flip: tall })
    world.edge('orders', 'clerk', 'listen')
    world.creature('gardener', at.gardener, { body: WORKER, flip: true })
    world.channel('care', at.care)
    world.edge('clerk', 'care', 'both')
  })
  world.edge('gardener', 'care', 'both')
  for (let i = 0; i < 9; i += 1) world.step(0.1)
  world.say('clerk', t('say.sun'))
  return { step: () => world.step(0.001) }
}

const note = (x, y, html, side = '') => stage.insertAdjacentHTML('beforeend', `<div class="word ${side}" style="left:${x}px;top:${y}px">${html}</div>`)
const beast = (body, x, y, wide) => {
  stage.insertAdjacentHTML('beforeend', drawCreature({ ...body, coat: 'plain' }, { size: wide, state: 'working', still: true }))
  Object.assign(stage.lastElementChild.style, { left: `${x - wide / 2}px`, top: `${y - wide / 2}px` })
}

/** A creature, one that changed its prompt, and one that has one more tool. */
function kin() {
  const [w, h, wide] = tall ? [358, 156, 98] : [830, 236, 184]
  size(w, h)
  const y = tall ? 62 : 96
  const parts = { tools: 8, triggers: 2, subagents: 2 }
  const row = [
    ['general', { ...parts }, t('kin.base')],
    ['swe', { ...parts, own: { prompt: true, model: true } }, t('kin.prompt')],
    ['my-swe', { ...parts, tools: 9, own: { tools: 1 } }, t('kin.tool')],
  ]
  let lines = ''
  row.forEach(([name, body, words], i) => {
    const x = w * (tall ? 0.165 : 0.145) + (i * w * (tall ? 0.67 : 0.71)) / 2
    beast(body, x, y, wide)
    note(x, y + wide * 0.4, `<b>${name}</b><span class="${i ? 'own' : ''}">${words}</span>`)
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
  subagents: [16, 30, 'left'],
  tools: [13, 43, 'left'],
  prompt: [16, 58, 'left'],
  plugins: [23, 78, 'left'],
  controller: [90, 17, 'right'],
  input: [94, 38, 'right'],
  output: [71, 47, 'right'],
  triggers: [87, 63, 'right'],
  memory: [48, 70, 'right'],
}

function body() {
  const [w, h, wide] = tall ? [358, 300, 166] : [830, 392, 384]
  size(w, h)
  const [cx, cy] = [w * 0.5, h / 2]
  beast({ tools: 9, triggers: 2, subagents: 2 }, cx, cy, wide)
  const box = stage.lastElementChild.getBoundingClientRect()
  const side = { left: Object.keys(PARTS).filter((p) => PARTS[p][2] === 'left'), right: Object.keys(PARTS).filter((p) => PARTS[p][2] === 'right') }
  let lines = ''
  for (const [name, [px, py, where]] of Object.entries(PARTS)) {
    const list = side[where]
    const y = h * (0.1 + (list.indexOf(name) * 0.8) / (list.length - 1))
    const x = where === 'left' ? w * (tall ? 0.245 : 0.22) : w * (tall ? 0.765 : 0.75)
    note(x, y, `<b>${t(`part.${name}`)}</b>${tall ? '' : `<span>${t(`part.${name}.p`)}</span>`}`, where)
    const [tx, ty] = [box.left + (box.width * px) / 100, box.top + (box.height * py) / 100]
    const from = where === 'left' ? x + 8 : x - 8
    const turn = tall ? 6 : 20
    const bend = where === 'left' ? from + turn : from - turn
    lines += `<path class="line" d="M${from} ${y}H${bend}L${tx} ${ty}"/><circle class="end" cx="${tx}" cy="${ty}" r="3.4"/>`
  }
  stage.insertAdjacentHTML('beforeend', `<svg class="sheet">${lines}</svg>`)
  return { step() {} }
}

/** What the Python piece with two creatures makes. */
function pair() {
  size(tall ? 358 : 830, tall ? 170 : 210)
  const world = plant({ r: tall ? 38 : 50, glassPad: 20, level: 0.5 })
  world.jump(() => {
    world.creature('writer', [tall ? 0.17 : 0.2, 0.42], { body: WORKER, land: true, state: 'working' })
    world.channel('drafts', [0.5, 0.42])
    world.creature('editor', [tall ? 0.83 : 0.8, 0.42], { body: WORKER, flip: true, state: 'working' })
    world.edge('writer', 'drafts', 'send')
    world.edge('drafts', 'editor', 'listen')
  })
  return { step: (dt) => world.step(dt) }
}

/** One team on three computers. */
function lab() {
  const [w, h] = tall ? [358, 560] : [830, 300]
  size(w, h)
  const gap = tall ? 14 : 22
  const boxes = ['host', 'gpu', 'office'].map((id, i) => {
    const wide = tall ? w - 2 : (w - 2 - 2 * gap) / 3
    const high = tall ? (h - 2 - 2 * gap) / 3 : h - 2
    return { id, wide, high, x: 1 + (tall ? 0 : i * (wide + gap)), y: 1 + (tall ? i * (high + gap) : 0) }
  })
  const world = plant({ r: tall ? 38 : 48, glassPad: tall ? 14 : 18, level: tall ? 0.32 : 0.62 })
  const at = tall
    ? { root: [0.82, 0.17], models: [0.58, 0.34], trainer: [0.82, 0.515], results: [0.58, 0.685], tester: [0.82, 0.85] }
    : { root: [0.16, 0.6], models: [0.335, 0.6], trainer: [0.5, 0.6], results: [0.665, 0.6], tester: [0.84, 0.6] }
  world.jump(() => {
    world.creature('root', at.root, { body: LEAD, land: true })
    world.creature('trainer', at.trainer, { body: WORKER, state: 'working', flip: tall })
    world.creature('tester', at.tester, { body: WORKER, flip: true })
    world.channel('models', at.models)
    world.channel('results', at.results)
    world.edge('root', 'models', 'both')
    world.edge('trainer', 'models', 'both')
    world.edge('trainer', 'results', 'send')
    world.edge('results', 'tester', 'listen')
  })
  const frames = boxes.map(({ x, y, wide, high }) => `<rect class="machine" x="${x}" y="${y}" width="${wide}" height="${high}" rx="16"/>`)
  stage.insertAdjacentHTML('afterbegin', `<svg class="sheet">${frames.join('')}</svg>`)
  for (const { id, x, y } of boxes) note(x + 16, y + (tall ? 30 : 32), `<b>${t(`lab.${id}`)}</b><span>${t(`lab.${id}.p`)}</span>`, 'right')
  return { step: (dt) => world.step(dt) }
}

document.documentElement.lang = lang === 'zh' ? 'zh-TW' : lang
document.documentElement.dataset.theme = asked.get('theme')
await document.fonts.ready
const { step, file } = { story, spawn, join, kin, body, pair, lab }[asked.get('name')]()
Object.assign(window, { step_: step, file_: file })
if (!file) step(0.01)
document.body.dataset.ready = ''
