import { calm } from '../../graph/player.js'
import { World } from '../../graph/world.js'
import { STATES, t } from '../data.js'

const FILE = `name: term-keeper
base_config: "@kt-biome/creatures/general"
system_prompt_file: prompts/system.md
tools:
  - name: term_check
    type: custom
    module: ./tools/term_check.py
    class: TermCheck`
const GENERAL = { tools: 18, triggers: 2 }
/** Widths of the bands on a strand: 20 tools and triggers, 8 other settings, the prompt. */
const BASE = [...Array(20).fill(1), ...Array(8).fill(1.5), 2.6]
const OWN = [2.6, 1.4]
const LENGTH = 15.5

const mark = (text) => text.replace(/^(base_config:.*)$/m, '<b>$1</b>')
const strand = (own) => [...BASE.map((width, i) => `<i style="flex:${width}" class="b${i % 3}"></i>`), ...own.map((width) => `<i style="flex:${width}" class="own"></i>`)].join('')

/** A creature writes another one: the file, the inherited strand, the birth. */
export function birth(host) {
  const writing = host.firstElementChild
  writing.insertAdjacentHTML('afterbegin', `<div class="strands" aria-hidden="true"><b>general</b><div class="strand">${strand([])}</div><b>term-keeper</b><div class="strand child">${strand(OWN)}</div></div>
<div class="file"><p>creatures/term-keeper/config.yaml</p><pre></pre></div>`)
  const stage = document.createElement('div')
  stage.className = 'stage'
  host.append(stage)
  const file = writing.querySelector('pre')
  const bands = [...writing.querySelectorAll('.child i')]
  const steps = [...writing.querySelectorAll('li')]
  const world = new World(stage, { r: 40, words: STATES, level: 0.2 })

  let time = 0
  let shown = -1
  let cues = []
  const start = () => {
    world.reset()
    world.creature('translator', [0.5, 0.52], { body: GENERAL, state: 'working' })
    cues = [
      [0.4, () => world.say('translator', t('birth.need'), 3.6)],
      [9, () => world.move('translator', [0.3, 0.42])],
      [9.2, () => {
        world.creature('term-keeper', [0.68, 0.7], { from: 'translator', body: { ...GENERAL, tools: 19, own: { tools: 1 } } })
        world.edge('translator', 'term-keeper', 'parent')
      }],
      [10.4, () => {
        world.state('term-keeper', 'working')
        world.say('term-keeper', t('birth.found'), 3)
      }],
    ]
  }
  const show = () => {
    const length = Math.floor(Math.max(0, Math.min(1, (time - 1) / 3.6)) * FILE.length)
    if (length !== shown) {
      shown = length
      file.innerHTML = mark(FILE.slice(0, length)) + (length < FILE.length ? '<u></u>' : '')
    }
    bands.forEach((band, i) => band.classList.toggle('in', time > (i < BASE.length ? 5 + i * 0.07 : 7.6 + (i - BASE.length) * 0.5)))
    steps.forEach((step, i) => step.classList.toggle('on', time >= [1, 5, 9][i] && time < [5, 9, LENGTH + 1][i]))
    while (cues.length && time >= cues[0][0]) cues.shift()[1]()
  }

  start()
  if (calm()) {
    time = 11.5
    const still = () => {
      world.size()
      world.jump(show)
    }
    still()
    new ResizeObserver(still).observe(stage)
    return
  }
  let visible = false
  let frame = 0
  const run = () => {
    if (frame || !visible || document.hidden) return
    let last = performance.now()
    const next = (now) => {
      frame = 0
      const step = Math.min(0.05, (now - last) / 1000)
      last = now
      time += step
      if (time > LENGTH) {
        time = 0
        start()
      }
      show()
      world.step(step)
      if (visible && !document.hidden) frame = requestAnimationFrame(next)
    }
    frame = requestAnimationFrame(next)
  }
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting
    run()
  }).observe(host)
  document.addEventListener('visibilitychange', run)
  new ResizeObserver(() => world.size()).observe(stage)
}
