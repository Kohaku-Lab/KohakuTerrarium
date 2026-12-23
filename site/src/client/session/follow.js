import { drawCreature } from '../../../../art/creatures/index.mjs'
import { STATES } from '../data.js'

/** Keeps the three creatures beside the text in the states of the moment that is being read. */
export function follow(host, moments) {
  const rows = [...host.querySelectorAll('li')]
  let shown = null
  const show = (moment) => {
    if (moment === shown) return
    shown = moment
    host.querySelector('b').textContent = moment.querySelector('time').textContent
    moment.dataset.states.split(' ').forEach((state, i) => {
      const row = rows[i]
      if (row.dataset.state === state) return
      row.dataset.state = state
      row.querySelector('i').innerHTML = drawCreature({ tools: 18, triggers: 2, privileged: i === 0 }, { size: 64, state })
      row.querySelector('small').textContent = STATES[state]
    })
  }
  const look = () => show(moments.findLast((moment) => moment.getBoundingClientRect().top < innerHeight * 0.45) ?? moments[0])
  let queued = 0
  addEventListener('scroll', () => {
    queued ||= requestAnimationFrame(() => {
      queued = 0
      look()
    })
  }, { passive: true })
  host.hidden = false
  look()
}
