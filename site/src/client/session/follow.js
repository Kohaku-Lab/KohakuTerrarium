import { enliven } from '../../figures/figure.js'
import { STATES } from '../data.js'

/** Keeps the three creatures beside the text in the states of the moment that is being read. */
export function follow(host, moments) {
  const rows = [...host.querySelectorAll('li')]
  const figures = enliven(host)
  let shown = null
  const show = (moment) => {
    if (moment === shown) return
    shown = moment
    host.querySelector('b').textContent = moment.querySelector('time').textContent
    moment.dataset.states.split(' ').forEach((state, i) => {
      rows[i].dataset.state = state
      rows[i].querySelector('small span').textContent = STATES[state]
      figures[i].act(state)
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
