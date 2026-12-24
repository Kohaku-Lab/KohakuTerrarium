import { CAST } from '../../figures/cast.mjs'
import tree from '../../data/family.mjs'
import { Figure } from '../../figures/figure.js'
import { gems } from '../../figures/gems.mjs'
import { calm } from '../../graph/player.js'

const NAMES = Object.keys(tree)

/** The ancestors of a creature, itself first. */
const line = (name) => [name, ...(tree[name].base ? line(tree[name].base) : [])]

/** Draws the family tree beside the list of creatures and shows one of them at a time. */
export function family(host) {
  const plan = document.createElement('div')
  plan.className = 'tree'
  plan.innerHTML = '<svg aria-hidden="true"></svg>'
  host.prepend(plan)
  host.classList.add('live')
  const lines = plan.firstChild
  const sheets = new Map([...host.querySelectorAll('[data-creature]')].map((sheet) => [sheet.dataset.creature, sheet]))
  const buttons = new Map()
  const figures = new Map()
  let current = ''
  let touched = false

  const mark = () => {
    const kin = line(current)
    for (const [name, button] of buttons) button.classList.toggle('kin', kin.includes(name))
    for (const path of lines.children) path.classList.toggle('kin', kin.includes(path.dataset.to))
  }
  /** Who is chosen goes to work; the others look on. */
  const pick = (name) => {
    current = name
    for (const [other, button] of buttons) {
      button.setAttribute('aria-pressed', other === name)
      sheets.get(other).classList.toggle('open', other === name)
      figures.get(other).act(other === name ? 'working' : 'idle')
    }
    mark()
  }
  for (const name of NAMES) {
    const button = document.createElement('button')
    const figure = new Figure(CAST[name], { lazy: true })
    button.type = 'button'
    button.innerHTML = `<b class="stand">${name}</b>${gems(tree[name], 148)}`
    button.prepend(figure.el)
    button.addEventListener('click', () => {
      touched = true
      pick(name)
    })
    plan.append(button)
    buttons.set(name, button)
    figures.set(name, figure)
  }

  const place = () => {
    const [w, h] = [plan.clientWidth, plan.clientHeight]
    const small = w < 520
    for (const figure of figures.values()) figure.resize(small ? 72 : 104)
    const spot = (name) => [w * (0.15 + tree[name].at[0] * 0.35), h * (0.13 + tree[name].at[1] * 0.245)]
    lines.setAttribute('viewBox', `0 0 ${w} ${h}`)
    lines.innerHTML = NAMES.filter((name) => tree[name].base).map((name) => {
      const [[a, b], [x, y]] = [spot(tree[name].base), spot(name)]
      return `<path data-to="${name}" d="M${a} ${b}C${(a + x) / 2} ${b} ${(a + x) / 2} ${y} ${x} ${y}"/>`
    }).join('')
    for (const [name, button] of buttons) button.style.transform = `translate(${spot(name).join('px,')}px) translate(-50%,-50%)`
    mark()
  }
  pick('swe')
  place()
  new ResizeObserver(place).observe(plan)

  /** Whoever reads one, points at one or reaches one with the keyboard keeps it. */
  for (const type of ['focusin', 'pointerenter', 'pointerdown']) host.addEventListener(type, () => (touched = true), { once: true })

  if (calm()) return
  let visible = false
  new IntersectionObserver(([entry]) => (visible = entry.isIntersecting), { threshold: 0.4 }).observe(host)
  const timer = setInterval(() => {
    if (touched) return clearInterval(timer)
    if (visible && !document.hidden) pick(NAMES[(NAMES.indexOf(current) + 1) % NAMES.length])
  }, 6000)
}
