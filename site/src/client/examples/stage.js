import { Player, calm } from '../../graph/player.js'
import { NARROW, World } from '../../graph/world.js'
import { STATES, jarName, pageData } from '../data.js'
import { playButton, waits } from '../hands.js'
import { LEVEL, replay } from './team.js'

/** Shows one example on a large stage; a recorded one plays while most of its stage is in view. */
export function stage(show) {
  const key = show.dataset.team
  const host = show.firstElementChild
  const radius = () => (host.clientWidth < 640 ? 24 : 40)
  const level = () => (host.clientWidth < NARROW ? LEVEL.narrow : LEVEL.wide)
  const world = new World(host, { r: radius(), words: STATES, level: level(), groupName: jarName })
  const button = document.createElement('button')
  const player = new Player(world, { scenes: replay(key), onPlay: (playing) => shows(playing) })
  let [near, looking] = [false, false]
  const tell = () => player.hold(looking || !near)
  const shows = playButton(button, () => {
    near = true
    tell()
    if (player.playing) player.pause()
    else player.play()
  })
  button.type = 'button'
  button.classList.add('button')
  if (pageData.teams[key].tape.length) show.append(button)
  new IntersectionObserver(([entry]) => {
    near = entry.isIntersecting
    tell()
  }, { threshold: 0.6 }).observe(host)
  waits(host, (value) => {
    looking = value
    tell()
  })
  new ResizeObserver(() => {
    world.r = radius()
    world.level = level()
    world.size()
    world.redraw()
    player.seek(player.time)
  }).observe(host)
  player.seek(0)
  if (button.isConnected && !calm()) player.play()
  else player.pause()
}
