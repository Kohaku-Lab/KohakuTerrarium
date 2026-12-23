import { Player, calm } from '../../graph/player.js'
import { World } from '../../graph/world.js'
import { STATES, jarName, t } from '../data.js'
import { playButton, waits } from '../hands.js'
import { showOnly } from './key.js'
import { LEVEL, story } from './story.js'
import { toy } from './toy.js'

const narrow = (host) => host.clientWidth < 900

/** The living graph: plays the story, and lets the visitor take over. */
export function hero(stage, bar, hands, legend) {
  let tall = narrow(stage)
  const radius = () => (tall ? Math.min(40, Math.max(29, stage.clientWidth / 18)) : Math.min(54, stage.clientHeight / 5.9, stage.clientWidth / 25))
  const level = () => (tall ? LEVEL.tall : LEVEL.wide)
  let turn = null
  const world = new World(stage, { r: radius(), level: level(), words: STATES, groupName: jarName, onTap: (id) => turn.tap(id) })
  const button = hands.querySelector('[data-play]')
  const player = new Player(world, {
    scenes: story(tall, t),
    onScene: (index) => [...bar.children].forEach((item, i) => item.setAttribute('aria-current', i === index ? 'step' : 'false')),
    onTick: (time) => {
      const scene = player.scenes[player.scene]
      if (scene) bar.children[player.scene]?.style.setProperty('--p', Math.min(1, (time - scene.start) / scene.length))
      showOnly(legend, world)
    },
    onPlay: (playing) => shows(playing),
  })
  const shows = playButton(button, () => (player.playing ? player.pause() : player.play()))
  waits(stage, (value) => player.hold(value))

  /** With reduced motion a scene is one picture: the last thing that is said in it. */
  const still = (index) => {
    const { start, length } = player.scenes[index]
    player.pause()
    player.seek(start + length * [0.65, 0.97, 0.3, 0.65, 0.97][index])
  }
  player.scenes.forEach(({ name, call }, index) => {
    const item = document.createElement('button')
    item.type = 'button'
    item.innerHTML = `<b>${name}</b><code>${call}</code>`
    item.addEventListener('click', () => {
      turn.leave()
      if (calm()) still(index)
      else player.playScene(index)
    })
    bar.append(item)
  })
  bar.hidden = hands.hidden = false

  const begin = () => {
    if (calm()) return still(0)
    player.seek(0)
    player.play()
  }
  turn = toy(world, player, hands, begin, legend)
  begin()

  new ResizeObserver(() => {
    const changed = tall !== narrow(stage)
    tall = narrow(stage)
    world.r = radius()
    world.level = level()
    world.size()
    world.redraw()
    if (turn.on()) turn.settle()
    else {
      if (changed) player.setScenes(story(tall, t))
      player.seek(Math.min(player.time, player.length))
    }
    player.wake()
  }).observe(stage)
}
