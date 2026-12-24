import { t } from '../data.js'
import { all, pick } from './pick.js'

/** Where each part is on the figure, in percent of it from the top left. */
const SPOTS = { subagents: [6, 11], triggers: [43, 52], plugins: [30, 72], tools: [40, 87], session: [37, 96], controller: [74, 16], memory: [79, 34], input: [81, 56], output: [52, 61], prompt: [51, 84] }
/** The height of each name, in percent of the plate. */
const ROWS = { subagents: 9, triggers: 30, plugins: 50, tools: 71, session: 92, controller: 9, memory: 30, input: 50, output: 71, prompt: 92 }
/** The parts at work in each step of a turn. */
const TURN = ['input', 'controller', 'plugins', 'tools subagents', 'controller', 'output', 'session']
const STEP = 2100

/** The names around the creature, the lines to its parts, and one turn played over them. Returns what redraws the lines. */
export function anatomy(section) {
  const plate = section.querySelector('.plate')
  const leads = section.querySelector('.leads')
  const turn = section.querySelector('.turn')
  const parts = section.querySelector('.parts')
  const play = section.querySelector('.play')
  let playing = 0

  function light(names) {
    plate.dataset.lit = names
    const lit = names.split(' ')
    for (const node of all('[data-part]', plate)) {
      const on = lit.includes(node.dataset.part)
      if (node.localName === 'button') node.setAttribute('aria-pressed', on)
      else node.classList.toggle('on', on)
    }
  }

  function draw() {
    const [w, h] = [plate.clientWidth, plate.clientHeight]
    const picture = plate.querySelector('.body').getBoundingClientRect()
    const box = plate.getBoundingClientRect()
    const across = (x) => picture.left - box.left + (x / 100) * picture.width
    const down = (y) => picture.top - box.top + (y / 100) * picture.height
    leads.setAttribute('viewBox', `0 0 ${w} ${h}`)
    leads.innerHTML = all('.names button', plate).map((button) => {
      const name = button.dataset.part
      const [x, y] = SPOTS[name]
      const row = (h * ROWS[name]) / 100
      const left = button.classList.contains('left')
      const from = left ? w * 0.175 : w * 0.835
      const bend = from + (left ? 1 : -1) * w * 0.03
      button.style.top = `calc(${ROWS[name]}% - 24px)`
      return `<path data-part="${name}" d="M${from} ${row}H${bend}L${across(x)} ${down(y)}"/><circle data-part="${name}" cx="${across(x)}" cy="${down(y)}" r="4"/>`
    }).join('')
    light(plate.dataset.lit)
  }

  function show(name) {
    clearTimeout(playing)
    playing = 0
    play.textContent = t('turn.play')
    turn.hidden = true
    parts.hidden = false
    pick(parts, 'part', name)
    light(name)
  }

  function step(i) {
    if (i === TURN.length) return show('session')
    light(TURN[i])
    turn.dataset.step = `${i + 1} / ${TURN.length}`
    turn.textContent = t(`turn.${i + 1}`)
    playing = setTimeout(step, STEP, i + 1)
  }

  for (const button of all('.names button', plate)) button.addEventListener('click', () => show(button.dataset.part))
  play.addEventListener('click', () => {
    if (playing) return show('controller')
    play.textContent = t('turn.stop')
    parts.hidden = true
    turn.hidden = false
    step(0)
  })
  return draw
}
