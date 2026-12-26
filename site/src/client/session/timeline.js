import { CAST } from '../../figures/cast.mjs'
import { glass } from '../../graph/field.js'
import { LOOK, reading } from '../../graph/beats.js'
import { calm } from '../../graph/player.js'
import { pageData, t } from '../data.js'
import { playButton } from '../hands.js'
import { LENGTH, joined, letters, lives, marks } from './run.js'

const LANES = 4.35
/** Units a second: between two events a visitor can read the name of a channel and look at who wrote to whom. */
const EVENTS = [...letters.map(({ at }) => at), ...marks.map(([at]) => at)].length
const SPEED = LENGTH / (EVENTS * (LOOK + 1) + marks.reduce((sum, [, name]) => sum + reading(t(`mark.${name}`)), 0))
const life = new Map(lives.map((creature) => [creature.id, creature]))
const smooth = (u) => u * u * (3 - 2 * u)

/** Where times and lanes are: across a wide page, or down a narrow one. */
function layout(width) {
  const down = width < 640
  const height = down ? 880 : 520
  const time = (at) => (down ? 44 : 110) + (at / LENGTH) * (down ? height - 90 : width - 160)
  const lane = (n) => (down ? 46 + (n / LANES) * (width - 92) : 78 + (n / LANES) * (height - 168))
  return {
    down, width, height, time, lane,
    spot: (at, n) => (down ? [lane(n), time(at)] : [time(at), lane(n)]),
    unit: (down ? width - 92 : height - 168) / LANES,
    when: (x, y) => Math.max(0, Math.min(LENGTH, down ? ((y - 44) / (height - 90)) * LENGTH : ((x - 110) / (width - 160)) * LENGTH)),
  }
}

/** The outline of both jars over time. */
function jars({ spot, unit, down }) {
  const parts = []
  const tube = ([ax, ay], [bx, by], r) => parts.push({ ax, ay, bx, by, r })
  const r = unit * 0.38
  const fill = (from, to, a, b, size) => {
    for (const k of [0.25, 0.5, 0.75]) tube(spot(a, from + (to - from) * k), spot(b, from + (to - from) * k), size)
  }
  for (const { lane, from, to, by } of lives) {
    tube(spot(from, lane), spot(to, lane), r)
    if (!by) continue
    const parent = life.get(by).lane
    tube(spot(from - 1.4, parent), spot(from, lane), r * 0.8)
    tube(spot(to, lane), spot(to + 1, parent), r * 0.7)
  }
  fill(0, 1, 5.5, 31.5, r * 0.6)
  fill(1, 2, 6.4, 31.4, r * 0.6)
  fill(3.35, 4.35, 4, 34, r * 0.6)
  fill(2, 3.35, ...joined, r * 0.7)
  return glass(parts, [0, -5], down ? 7 : 8, unit * 0.5)
}

const path = (points) => points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join('')

function branch([ax, ay], [bx, by], down) {
  const [x, y] = [(ax + bx) / 2, (ay + by) / 2]
  return down ? `M${ax} ${ay}C${ax} ${y} ${bx} ${y} ${bx} ${by}` : `M${ax} ${ay}C${x} ${ay} ${x} ${by} ${bx} ${by}`
}

/** Everything that stands still: the lives, the work and the letters. */
function threads({ spot, down }) {
  const lines = lives.flatMap(({ lane, from, to, by, work }) => [
    by && `<path class="birth" d="${branch(spot(from - 1.4, life.get(by).lane), spot(from, lane), down)}"/><path class="birth" d="${branch(spot(to, lane), spot(to + 1, life.get(by).lane), down)}"/>`,
    `<path class="life" d="${path([spot(from, lane), spot(to, lane)])}"/>`,
    ...work.map(([a, b]) => `<path class="work" d="${path([spot(a, lane), spot(b, lane)])}"/>`),
  ])
  const mail = letters.map(({ at, from, to, wire }) => {
    const [a, b] = [spot(at, life.get(from).lane), spot(at + 0.35, life.get(to).lane)]
    return `<g class="letter${wire ? ' wire' : ''}"><path d="${path([a, b])}"/><circle cx="${a[0]}" cy="${a[1]}" r="4"/><circle class="end" cx="${b[0]}" cy="${b[1]}" r="4.5"/></g>`
  })
  return [...lines, ...mail].filter(Boolean).join('')
}

/** The face of a creature in a ring that has the colour of its state. */
function face(id, size) {
  const { color, face: picture } = pageData.looks.girls[CAST[id]]
  const r = size / 2
  return `<circle r="${r}" fill="${color}"/><image class="face" href="${picture}" x="${-r}" y="${-r}" width="${size}" height="${size}"/><circle class="state" r="${r + 1.5}"/>`
}

/** Where a creature is at a time: on its lane, or on the way from or to its parent. `size` is 0 while it does not exist. */
function place({ lane, from, to, by }, at) {
  const early = from - at
  const late = at - to
  const share = early > 0 ? 1 - early / (by ? 1.4 : 0.5) : late > 0 ? 1 - late / (by ? 1 : 0.5) : 1
  const size = Math.max(0, share)
  const parent = by ? life.get(by).lane : lane
  return { lane: parent + (lane - parent) * smooth(size), size }
}

/** Draws the run on `host` and moves along it; a pointer over it takes the time in hand, `button` stops it. */
export function timeline(host, button) {
  let at = calm() ? 22.4 : 0
  let held = false
  let playing = !calm()
  let visible = false
  let frame = 0
  let map = null
  let show = () => {}

  const draw = () => {
    map = layout(host.clientWidth)
    const { down, width, height, spot, time } = map
    const [outer, inner] = jars(map)
    const still = threads(map)
    const size = down ? 38 : 52
    const names = letters.filter(({ name }) => name).map(({ at: when, from, to, name }) => {
      const [x, y] = spot(when + 0.18, (life.get(from).lane + life.get(to).lane) / 2)
      return `<span class="channel" data-at="${when}" style="left:${x}px;top:${y}px">${name}</span>`
    })
    const signs = down ? [] : marks.map(([when, name]) => `<span class="mark" data-at="${when}" style="left:${time(when)}px;top:${height - 34}px">${t(`mark.${name}`)}</span>`)
    host.style.height = `${height}px`
    host.innerHTML = `<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}"><defs><clipPath id="past"><rect width="0" height="0"/></clipPath></defs>
<g class="ahead"><path class="g-out" d="${outer}"/><path class="tide" d="${outer}"/>${still}</g>
<g clip-path="url(#past)"><path class="g-out" d="${outer}"/><path class="tide" d="${outer}"/><path class="g-rim" d="${outer}"/><path class="g-in" d="${inner}"/>${still}</g>
<path class="hand"/>${lives.map(({ id }) => `<g data-id="${id}">${face(id, size)}</g>`).join('')}</svg>
<div class="labels">${names.join('')}${signs.join('')}${lives.map(({ id }) => `<b data-name="${id}">${id}</b>`).join('')}</div>`
    const past = host.querySelector('#past rect')
    const hand = host.querySelector('.hand')
    const notes = [...host.querySelectorAll('[data-at]')]
    const cast = lives.map((creature) => ({ creature, body: host.querySelector(`[data-id="${creature.id}"]`), name: host.querySelector(`[data-name="${creature.id}"]`), state: '' }))

    show = () => {
      const now = time(at)
      past.setAttribute('width', down ? width : now)
      past.setAttribute('height', down ? now : height)
      hand.setAttribute('d', down ? `M12 ${now}H${width - 12}` : `M${now} 26V${height - 52}`)
      for (const actor of cast) {
        const { creature, body, name } = actor
        const state = creature.work.some(([a, b]) => at >= a && at <= b) ? 'working' : 'idle'
        if (state !== actor.state) body.dataset.state = actor.state = state
        const { lane, size: share } = place(creature, at)
        const [x, y] = spot(at, lane)
        body.setAttribute('transform', `translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(${Math.min(1, share * 1.6).toFixed(2)})`)
        name.style.opacity = share > 0.98 ? 1 : 0
        name.style.transform = down ? `translate(${x}px,${y + size * 0.6}px) translate(-50%,0)` : `translate(${x + size * 0.62}px,${y}px) translate(0,-50%)`
      }
      for (const note of notes) note.classList.toggle('past', Number(note.dataset.at) <= at)
    }
    show()
  }

  const run = () => {
    if (frame || !visible || document.hidden || !playing || held) return
    let last = performance.now()
    const next = (now) => {
      frame = 0
      at += Math.min(0.05, (now - last) / 1000) * SPEED
      if (at > LENGTH + 2) at = 0
      show()
      last = now
      if (visible && !document.hidden && playing && !held) frame = requestAnimationFrame(next)
    }
    frame = requestAnimationFrame(next)
  }
  const take = (event) => {
    const box = host.getBoundingClientRect()
    held = true
    at = map.when(event.clientX - box.left, event.clientY - box.top)
    show()
  }
  const free = () => {
    held = false
    run()
  }
  const shows = playButton(button, () => {
    shows((playing = !playing))
    run()
  })
  shows(playing)
  host.addEventListener('pointerdown', take)
  host.addEventListener('pointermove', (event) => {
    if (event.pointerType === 'mouse' || event.buttons) take(event)
  })
  host.addEventListener('pointerleave', free)
  host.addEventListener('pointercancel', free)
  host.addEventListener('pointerup', (event) => {
    if (event.pointerType !== 'mouse') free()
  })
  let width = 0
  new ResizeObserver(() => {
    if (host.clientWidth === width) return
    width = host.clientWidth
    requestAnimationFrame(draw)
  }).observe(host)
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting
    run()
  }).observe(host)
  document.addEventListener('visibilitychange', run)
}
