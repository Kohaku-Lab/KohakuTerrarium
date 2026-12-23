/** Draws the card named in the address: `card.html?name=home&lang=zh-TW`. */
import { drawCreature } from '../../../art/creatures/index.mjs'
import { World } from '../../src/graph/world.js'
import { wordsFor } from '../../src/words/index.mjs'

const asked = new URLSearchParams(location.search)
const code = asked.get('lang')
const t = wordsFor(code)
const stage = document.getElementById('stage')

/** The jar of the front page, without the names below the creatures. */
class Jar extends World {
  reach() {
    return this.r
  }
}

const CARDS = {
  home() {
    const world = new Jar(stage, { r: 82, cell: 8, glassPad: 38, level: 0.5, words: {} })
    world.jump(() => {
      world.creature('root', [0.79, 0.235], { body: { tools: 3 }, land: true, state: 'working', flip: true })
      world.creature('swe', [0.395, 0.74], { body: { tools: 18, subagents: 2 }, state: 'working' })
      world.creature('reviewer', [0.875, 0.74], { body: { tools: 18 }, flip: true })
      world.channel('tasks', [0.625, 0.45])
      world.edge('root', 'tasks', 'send')
      world.edge('tasks', 'swe', 'listen')
      world.edge('swe', 'reviewer', 'wire', { bend: -0.1 })
    })
    return ['home.h1.a', 'home.h1.b']
  },
  build() {
    const ground = 'M0 556Q300 536 600 552T1200 546'
    stage.innerHTML = `<svg viewBox="0 0 1200 630"><path class="earth" d="${ground}V630H0Z"/><path class="moss" d="${ground}"/></svg>${drawCreature({ tools: 9, triggers: 2, subagents: 2 }, { size: 480, state: 'working', still: true })}`
    return ['build.h.a', 'build.h.b']
  },
}

document.documentElement.lang = code
document.querySelector('h1').innerHTML = CARDS[asked.get('name')]().map((key) => `<span>${t(key)}</span>`).join('')
await document.fonts.ready
document.body.dataset.ready = ''
