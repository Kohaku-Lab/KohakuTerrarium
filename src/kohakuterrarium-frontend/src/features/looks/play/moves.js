/**
 * Small moves of a whole picture, for what no loop is drawn: poses it takes one after
 * the other at the pace of the drawn loops, as `[transform, ms]`. She leans on an edge
 * that hides what is below it, so she sinks and stretches but never leaves it.
 */

const STEP = 120
const REST = { down: 0, high: 1, turned: 0, aside: 0 }

/** Each key: how long it takes to get there from the one before, and what differs from rest there. */
const KEYS = {
  breath: [[1600, { high: 1.022 }], [1700]],
  sleep: [[1700, { high: 1.035 }], [600, { high: 1.035 }], [2100], [500]],
  nod: [[180, { down: 6 }], [160, { high: 1.02 }], [180, { down: 5 }], [200]],
  bob: [
    [140, { down: 8, high: 0.97 }],
    [160, { high: 1.05 }],
    [140, { down: 7, high: 0.97 }],
    [160, { high: 1.05 }],
    [140, { down: 5, high: 0.98 }],
    [180],
  ],
  sway: [
    [500, { turned: -3 }],
    [900, { turned: 3 }],
    [900, { turned: -3 }],
    [900, { turned: 3 }],
    [600],
  ],
  tilt: [[260, { turned: 5 }], [1500, { turned: 5 }], [300]],
  look: [
    [260, { aside: -4, turned: -2 }],
    [900, { aside: -4, turned: -2 }],
    [380, { aside: 4, turned: 2 }],
    [900, { aside: 4, turned: 2 }],
    [300],
  ],
  stretch: [[600, { high: 1.08 }], [800, { high: 1.09 }], [240, { high: 0.97, down: 2 }], [220]],
  shiver: [
    [80, { aside: 1.5 }],
    [120, { aside: -1.5 }],
    [120, { aside: 1.5 }],
    [120, { aside: -1.5 }],
    [120, { aside: 1.5 }],
    [120, { aside: -1.5 }],
    [120],
  ],
  peek: [
    [320, { down: 62 }],
    [900, { down: 62 }],
    [260, { down: 34 }],
    [1100, { down: 34 }],
    [280, { high: 1.03 }],
    [180],
  ],
  doze: [
    [1500, { down: 5, turned: 3 }],
    [1300, { down: 9, turned: 5 }],
    [800, { down: 9, turned: 5 }],
    [160, { high: 1.05 }],
    [200],
  ],
  slump: [[700, { down: 9, high: 0.94 }], [3200, { down: 9, high: 0.94 }], [900]],
  perk: [[140, { down: 5 }], [180, { high: 1.08 }], [500, { high: 1.05 }], [260]],
  call: [
    [160, { turned: -5 }],
    [180, { turned: 5 }],
    [180, { turned: -5 }],
    [180, { turned: 5 }],
    [220, { high: 1.05 }],
    [700, { high: 1.05 }],
    [240],
  ],
  // At work without a drawn loop.
  busy: [
    [260, { down: 3 }],
    [260, { turned: -1.5 }],
    [260, { down: 3 }],
    [260, { turned: 1.5 }],
    [260, { down: 3 }],
    [260],
    [900],
  ],
}

const eased = (part) => part * part * (3 - 2 * part)

function transformOf({ down, high, turned, aside }) {
  // One that leans to a side sinks as far as the other side would rise.
  const sunk = down + Math.abs(Math.sin((turned * Math.PI) / 180)) * 50
  const wide = 1 + (1 - high) * 0.4
  const round = (value) => Math.round(value * 1000) / 1000
  if (!sunk && high === 1 && !aside) return ""
  return `translate(${round(aside)}%, ${round(sunk)}%) rotate(${round(turned)}deg) scale(${round(wide)}, ${round(high)})`
}

function posesOf(keys) {
  const poses = []
  let from = REST
  for (const [ms, there] of keys) {
    const to = { ...REST, ...there }
    const stays = Object.keys(REST).every((part) => from[part] === to[part])
    const steps = stays ? 1 : Math.max(1, Math.round(ms / STEP))
    for (let at = 1; at <= steps; at++) {
      const done = eased(at / steps)
      const pose = Object.fromEntries(
        Object.keys(REST).map((part) => [part, from[part] + (to[part] - from[part]) * done]),
      )
      poses.push([transformOf(at === steps ? to : pose), ms / steps])
    }
    from = to
  }
  return poses
}

// How much higher she is with her lungs full, in steps that move her head by about a quarter of a px.
const FULL = 0.022
const LEVELS = 10

const levelIn = (step, lasts) =>
  Math.round((LEVELS * (1 - Math.cos(((step * STEP) / lasts) * 2 * Math.PI))) / 2)

/** The pose of one who only breathes, `through` ms into it, with `lasts` ms for a breath. */
export function breathAt(through, lasts) {
  const level = levelIn(Math.floor(through / STEP), lasts)
  return transformOf({ ...REST, high: 1 + (FULL * level) / LEVELS })
}
/** When that pose changes, in ms after `through`. */
export function breathGoesOn(through, lasts) {
  const now = Math.floor(through / STEP)
  let step = now + 1
  while (step * STEP < through + lasts && levelIn(step, lasts) === levelIn(now, lasts)) step++
  return step * STEP - through
}

export const MOVES = Object.fromEntries(
  Object.entries(KEYS).map(([name, keys]) => [name, posesOf(keys)]),
)
