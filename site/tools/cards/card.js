/** Draws the card named in the address: `card.html?name=home&lang=zh-TW`. */
import { animal, EVERY, looksOf } from '../../src/figures/pictures.mjs'
import { wordsFor } from '../../src/words/index.mjs'

const asked = new URLSearchParams(location.search)
const code = asked.get('lang')
const t = wordsFor(code)
const stage = document.getElementById('stage')
const asset = (path) => new URL(`../../src/${path}`, import.meta.url).href

const data = document.createElement('script')
Object.assign(data, { id: 'page-data', type: 'application/json', textContent: JSON.stringify({ words: Object.fromEntries(['state.idle', 'state.working', 'state.waiting'].map((key) => [key, t(key)])), looks: looksOf(asset, EVERY) }) })
document.body.append(data)
const { World } = await import('../../src/graph/world.js')

const CARDS = {
  home() {
    const world = new World(stage, { r: 88, cell: 8, glassPad: 34, level: 0.5, words: {} })
    world.large = true
    world.jump(() => {
      world.creature('root', [0.79, 0.2], { land: true, state: 'working' })
      world.creature('swe', [0.395, 0.7], { state: 'working' })
      world.creature('reviewer', [0.875, 0.7])
      world.channel('tasks', [0.6, 0.42])
      world.edge('root', 'tasks', 'send')
      world.edge('tasks', 'swe', 'listen')
      world.edge('swe', 'reviewer', 'wire', { bend: -0.1 })
    })
    return ['home.h1.a', 'home.h1.b']
  },
  build() {
    const ground = 'M0 556Q300 536 600 552T1200 546'
    stage.innerHTML = `<svg viewBox="0 0 1200 630"><path class="earth" d="${ground}V630H0Z"/><path class="moss" d="${ground}"/></svg><img src="${asset('./assets/looks/sapphire-large.webp')}" alt="" width="480" height="480">${animal(asset, 'axolotl', 96).replace('<img ', '<img style="right:500px;top:330px" ')}${animal(asset, 'axolotl', 72).replace('<img ', '<img style="right:620px;top:430px" ')}`
    return ['build.h.a', 'build.h.b']
  },
}

document.documentElement.lang = code
document.querySelector('h1').innerHTML = CARDS[asked.get('name')]().map((key) => `<span>${t(key)}</span>`).join('')
await document.fonts.ready
await Promise.all([...document.images].map((image) => image.decode()))
document.body.dataset.ready = ''
