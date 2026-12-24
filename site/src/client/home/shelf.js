import { World } from '../../graph/world.js'
import { STATES } from '../data.js'
import { LEVEL, plant } from '../examples/team.js'
import { near } from '../hands.js'

/** Draws a small graph above each example. */
export function shelf(list) {
  for (const item of list.children) {
    const picture = document.createElement('span')
    picture.className = 'mini'
    item.prepend(picture)
    near(picture, () => {
      const mini = new World(picture, { cell: 5, words: STATES, labels: false, level: LEVEL.wide })
      new ResizeObserver(() => {
        Object.assign(mini, picture.clientWidth < 200 ? { r: 8, glassPad: 4 } : { r: 14, glassPad: 10 })
        mini.reset()
        mini.size()
        mini.jump(() => plant(mini, item.dataset.team, true))
      }).observe(picture)
    })
  }
}
