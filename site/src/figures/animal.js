/** The small animals beside a figure: an axolotl for each sub-agent, a fish for each command in the background. */
import { onClock } from '../../../src/kohakuterrarium-frontend/src/features/looks/figure/clock.js'
import { watchInView } from '../../../src/kohakuterrarium-frontend/src/features/looks/figure/inView.js'
import { calm } from '../graph/player.js'
import { pageData } from '../client/data.js'

/** One of them that swims on the spot, `height` pixels high. */
export function animal(kind, height) {
  const { src, ms, width, height: high } = pageData.looks.animals[kind]
  const el = document.createElement('span')
  el.className = 'animal'
  Object.assign(el.style, { width: `${Math.round((width / high) * height)}px`, height: `${height}px`, backgroundImage: `url("${src}")`, backgroundSize: `${ms.length * 100}% 100%` })
  const whole = ms.reduce((a, b) => a + b, 0)
  /** Two of them do not beat in step. */
  const ahead = Math.random() * whole
  let stop
  if (!calm()) {
    watchInView(el, (seen) => {
      if (stop) stop = stop()
      if (seen) stop = onClock((now) => (el.style.backgroundPositionX = `${(Math.floor((((now + ahead) % whole) / whole) * ms.length) / (ms.length - 1)) * 100}%`))
    })
  }
  return el
}
