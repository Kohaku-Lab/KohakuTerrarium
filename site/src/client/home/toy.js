import { CAST } from '../../figures/cast.mjs'
import { pageData, t } from '../data.js'
import { showOnly } from './key.js'
import { settle } from './settle.js'

const CHANNELS = ['tasks', 'ideas', 'review', 'drafts', 'found', 'plans', 'asks', 'done']
const CREATURES = ['writer', 'tester', 'planner', 'critic', 'watcher', 'editor']

/** The visitor's own turn: pick two creatures to join or part them, add one, or let one spawn. */
export function toy(world, player, hands, story, legend, resize) {
  let on = false
  let picked = null
  let count = 0
  const part = (name) => hands.querySelector(`[data-${name}]`)
  const say = (...texts) => (part('say').textContent = texts.join(' '))
  const mark = (id, value) => {
    const node = world.nodes.get(id)
    node?.el.classList.toggle('picked', value)
    node?.g.classList.toggle('picked', value)
  }
  const pick = (id) => {
    mark(picked, false)
    picked = id
    mark(id, true)
    part('spawn').disabled = !id
  }
  const live = (id) => world.nodes.get(id).kind === 'creature' && world.nodes.get(id).goal > 0
  const sessions = () => world.components().filter((ids) => ids.some(live)).length
  /** A look that nobody here has, as KT gives them out. */
  const another = () => {
    const taken = [...world.nodes.values()].map((node) => node.look).concat(CREATURES.map((name) => CAST[name]))
    const free = Object.keys(pageData.looks.girls).filter((look) => !taken.includes(look))
    return free[Math.floor(Math.random() * free.length)] ?? CAST.general
  }
  const total = () => t('toy.count', { n: sessions() })
  const arrange = () => {
    settle(world)
    showOnly(legend, world)
    player.wake()
  }
  const show = () => {
    for (const name of ['off', 'add', 'spawn', 'say']) part(name).hidden = !on
    for (const name of ['on', 'play']) part(name).hidden = on
    player.free = on
    player.tell()
  }

  const room = () => {
    world.host.classList.toggle('own', on)
    resize()
  }

  function enter() {
    on = true
    player.pause()
    room()
    world.reset()
    count = 0
    show()
    const at = world.w < 640 ? [[0.25, 0.45], [0.75, 0.5], [0.3, 0.8]] : [[0.25, 0.55], [0.5, 0.65], [0.76, 0.55]]
    ;['general', 'swe', 'researcher'].forEach((name, i) => world.creature(name, at[i]))
    pick(null)
    say(t('toy.start'))
    arrange()
  }

  function leave() {
    if (!on) return
    on = false
    pick(null)
    room()
    show()
  }

  function tap(id) {
    if (!on) return enter()
    if (picked === id) return pick(null)
    if (!picked) {
      pick(id)
      return say(t('toy.picked', { id }))
    }
    const from = picked
    const before = sessions()
    const joint = [...world.nodes.values()].find((node) => node.kind === 'channel' && node.goal && world.edges.has(`both:${id}>${node.id}`) && world.edges.has(`both:${from}>${node.id}`))
    if (joint) {
      world.cut(joint.id)
      say(t(sessions() > before ? 'toy.split' : 'toy.still'), total())
    } else {
      const [a, b] = [world.nodes.get(from), world.nodes.get(id)]
      count += 1
      const name = `${CHANNELS[(count - 1) % CHANNELS.length]}${count > CHANNELS.length ? count : ''}`
      world.channel(name, [(a.at[0] + b.at[0]) / 2, (a.at[1] + b.at[1]) / 2])
      world.edge(from, name, 'both')
      world.edge(id, name, 'both')
      setTimeout(() => {
        if (!on || !world.nodes.has(name)) return
        world.send(from, name)
        player.wake()
      }, 800)
      say(t(sessions() < before ? 'toy.merged' : 'toy.channel'), total())
    }
    pick(null)
    arrange()
  }

  part('on').addEventListener('click', enter)
  part('off').addEventListener('click', () => {
    leave()
    story()
  })
  part('add').addEventListener('click', () => {
    const id = CREATURES.find((name) => !world.nodes.has(name))
    if (!id) return say(t('toy.full'))
    world.creature(id, [0.3 + Math.random() * 0.4, 0.6])
    say(t('toy.new', { id }), total())
    arrange()
  })
  part('spawn').addEventListener('click', () => {
    if (!picked) return
    const parent = picked
    const number = [2, 3, 4].find((n) => !world.nodes.has(`${parent}-${n}`))
    if (!number) return say(t('toy.full'))
    const id = `${parent}-${number}`
    const { at } = world.nodes.get(parent)
    world.creature(id, [at[0] + 0.06, at[1] + 0.12], { from: parent, look: another() })
    world.edge(parent, id, 'parent')
    say(t('toy.born', { parent, id }), total())
    pick(null)
    arrange()
  })
  show()
  return { tap, leave, settle: arrange, on: () => on }
}
