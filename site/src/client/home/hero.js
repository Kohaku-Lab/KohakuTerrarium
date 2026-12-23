import { Player, calm } from '../../graph/player.js'
import { World } from '../../graph/world.js'
import { STATES, jarName } from '../data.js'
import { LEVEL, places, story } from './story.js'
import { toy } from './toy.js'

const narrow = (host) => host.clientWidth < 640

/** The living graph: plays the story, and lets the visitor take over. */
export function hero(stage, bar, hands) {
  let tall = narrow(stage)
  const radius = () => (tall ? 29 : Math.min(46, stage.clientHeight / 11.5))
  const level = () => (tall ? LEVEL.tall : LEVEL.wide)
  let turn = null
  const world = new World(stage, { r: radius(), level: level(), headroom: 28, words: STATES, groupName: jarName, onTap: (id) => turn.tap(id) })
  const player = new Player(world, {
    scenes: story(places(tall)),
    onScene: (index) => [...bar.children].forEach((button, i) => button.setAttribute('aria-current', i === index ? 'step' : 'false')),
    onTick: (time) => {
      const scene = player.scenes[player.scene]
      if (scene) bar.children[player.scene]?.style.setProperty('--p', Math.min(1, (time - scene.start) / scene.length))
    },
  })
  player.scenes.forEach(({ name, call }, index) => {
    const button = document.createElement('button')
    button.type = 'button'
    button.innerHTML = `<b>${name}</b><code>${call}</code>`
    button.addEventListener('click', () => {
      turn.leave()
      const { start, length } = player.scenes[index]
      player.seek(start + (calm() ? length - 0.7 : 0))
      if (!calm()) player.play()
    })
    bar.append(button)
  })
  bar.hidden = hands.hidden = false

  const begin = () => {
    if (calm()) return player.seek(player.scenes[2].start + 3.3)
    player.seek(0.01)
    player.play()
  }
  turn = toy(world, player, hands, begin)
  begin()

  new ResizeObserver(() => {
    const changed = tall !== narrow(stage)
    tall = narrow(stage)
    world.r = radius()
    world.level = level()
    world.size()
    world.redraw()
    if (turn.on()) turn.settle()
    else if (changed) {
      player.setScenes(story(places(tall)))
      player.seek(Math.min(player.time, player.length))
    }
    player.wake()
  }).observe(stage)
}
