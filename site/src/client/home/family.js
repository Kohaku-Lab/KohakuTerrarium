import { drawCreature } from '../../../../art/creatures/index.mjs'
import tree from '../../data/family.mjs'
import { calm } from '../../graph/player.js'

const NAMES = Object.keys(tree)
const picture = (name, options) => drawCreature({ ...tree[name].parts, own: tree[name].own, coat: 'plain' }, { state: 'working', ...options })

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
  let current = ''
  let touched = false

  const mark = () => {
    const kin = line(current)
    for (const [name, button] of buttons) button.classList.toggle('kin', kin.includes(name))
    for (const path of lines.children) path.classList.toggle('kin', kin.includes(path.dataset.to))
  }
  const pick = (name) => {
    current = name
    for (const [other, button] of buttons) {
      button.setAttribute('aria-pressed', other === name)
      sheets.get(other).classList.toggle('open', other === name)
      sheets.get(other).querySelector('.portrait')?.remove()
    }
    sheets.get(name).insertAdjacentHTML('afterbegin', `<div class="portrait">${picture(name, { size: 220 })}</div>`)
    mark()
  }
  for (const name of NAMES) {
    const button = document.createElement('button')
    button.type = 'button'
    button.innerHTML = `${picture(name, { size: 124, still: true })}<b>${name}</b>`
    button.addEventListener('click', () => {
      touched = true
      pick(name)
    })
    plan.append(button)
    buttons.set(name, button)
  }

  const place = () => {
    const [w, h] = [plan.clientWidth, plan.clientHeight]
    const spot = (name) => [w * (0.15 + tree[name].at[0] * 0.35), h * (0.12 + tree[name].at[1] * 0.235)]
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

  if (calm()) return
  let visible = false
  new IntersectionObserver(([entry]) => (visible = entry.isIntersecting), { threshold: 0.4 }).observe(host)
  const timer = setInterval(() => {
    if (touched) return clearInterval(timer)
    if (visible && !document.hidden) pick(NAMES[(NAMES.indexOf(current) + 1) % NAMES.length])
  }, 4200)
}
