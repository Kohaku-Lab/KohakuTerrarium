import { at, curve, dot, line, mix, path, polar, range, spine, turn } from './shapes.mjs'

/**
 * The axolotl. Its coat is the prompt, its branched horns are the model, the
 * spines of its crest are tools, its whiskers are triggers, and the small fish
 * beside it are sub-agents. Idle it sleeps curled up, working it swims, waiting
 * it stands up and raises a hand.
 */
const POSES = {
  idle: { heading: (s) => 158 + 242 * s, length: 98, place: [45, 52, 0.5, -23], head: [6, 4, 8] },
  working: { heading: (s) => -20 + 40 * Math.sin(s * 5.2 - 0.5), length: 66, place: [36, 58, 0.5, 0], head: [11, -6, 12] },
  waiting: { heading: (s) => 22 - 124 * s ** 0.8, length: 74, place: [40, 69, 0.5, 0], head: [3, -8, 4] },
}
const WIDTH = [[0, 0.8], [0.12, 3], [0.26, 4.8], [0.4, 7], [0.56, 8.8], [0.74, 9], [0.9, 7.6], [1, 6.4]]
const width = (s) => {
  const i = Math.max(1, WIDTH.findIndex(([end]) => end >= s))
  const [[a, from], [b, to]] = [WIDTH[i - 1], WIDTH[i]]
  return mix(from, to, (s - a) / (b - a))
}

export function axolotl(creature, { state, detail, part }) {
  if (part === 'head') return portrait(creature, { state, detail })
  const { tools, subagents, privileged, own } = creature
  const pose = POSES[state]
  const bold = [1.6, 1.25, 1][detail]
  const body = spine(pose.heading, pose.length)
  body.place(...pose.place)
  const steps = range(15).map((i) => i / 14)
  const trunk = curve([...steps.map((s) => body.point(s, width(s))), ...[...steps].reverse().map((s) => body.point(s, -width(s)))], true)
  const low = steps.filter((s) => s > 0.24)
  const belly = curve([...low.map((s) => body.point(s, -width(s) * 0.3)), ...[...low].reverse().map((s) => body.point(s, -width(s) + 0.2))], true)

  const count = Math.min(tools, detail ? 9 : 4)
  const from = own.tools >= count ? 0 : (count - Math.min(own.tools, count)) >> 1
  const mine = (i) => i >= from && i < from + own.tools
  const place = (i) => mix(0.1, 0.84, count > 1 ? i / (count - 1) : 0.5)
  const high = (s) => 5.5 + 8 * Math.max(0, 1 - s * 1.15)
  const spines = range(count).map((i) => {
    const s = place(i)
    const half = 0.5 / Math.max(3, count)
    const isOwn = mine(i)
    const [start, end] = [Math.max(0, s - half), Math.min(0.97, s + half)]
    const tip = body.point(Math.max(0, s - half * 1.25), width(s) + high(s) * (isOwn && own.tools < count ? 2.1 : 1))
    return path('fin', `M${at(body.point(start, width(start) - 1.5))}Q${at(body.point(start, width(start) + high(s) * 0.4))} ${at(tip)}Q${at(body.point(end, width(end) + high(s) * 0.75))} ${at(body.point(end, width(end) - 1.5))}Z`, { own: isOwn })
  })
  const keel = path('fin', curve([body.point(-0.2, -1), body.point(-0.04, -11), body.point(0.14, -13), body.point(0.3, -9), body.point(0.42, -5), body.point(0.3, 0), body.point(0.05, 1)], true))
  const banner = path('fin', curve([body.point(-0.2, -1), body.point(-0.07, 8), body.point(0.1, 10.5), body.point(0.26, 9), body.point(0.42, 6), body.point(0.3, 0), body.point(0.05, 0)], true))

  const limb = (s, away, length, name, behind) => {
    const hip = body.point(s, -width(s) * 0.5)
    const elbow = polar(hip, away, length * 0.55)
    const hand = polar(elbow, away + (name === 'reach' ? -22 : 24), length * 0.55)
    const toes = detail > 1 ? [-38, 0, 38].map((open) => path('leg', line(hand, polar(hand, away + open, 4.4)), { width: 2.2 })).join('') : ''
    return turn(name, hip, path('leg', curve([hip, elbow, hand]), { width: 5 * bold }) + toes, behind ? -0.45 : 0)
  }
  const legs = {
    idle: () => [limb(0.6, 65, 10, 'rest'), limb(0.9, 100, 11, 'rest')],
    working: () => [limb(0.46, 118, 15, 'paddle'), limb(0.8, 96, 15, 'paddle', true)],
    waiting: () => [limb(0.34, 82, 13, 'rest'), limb(0.68, -28, 23, 'reach')],
  }[state]()

  const neck = body.point(1, 0)
  const [dx, dy, tilt] = pose.head
  const scale = detail ? 1 : 1.2
  const head = `<g transform="translate(${at([neck[0] + dx, neck[1] + dy])}) rotate(${tilt})">${skull(creature, { state, detail, r: 16 * scale, hold: HOLD[state] })}</g>`
  const spot = privileged ? dot('spot', body.point(0.66, width(0.66) * 0.35), [6, 4.8, 4][detail]) : ''
  const beside = { idle: [86, 88], working: [34, 26], waiting: [78, 80] }[state]
  const small = range(Math.min(3, subagents)).map((i) => {
    const spotAt = [beside[0] - (i % 2) * 16 - (i > 1 ? 8 : 0), beside[1] + (i % 2) * 7 - (i > 1 ? 13 : 0)]
    return fish(spotAt, i >= Math.min(3, subagents) - own.subagents)
  })
  return turn('body', [50, 60], turn('tail', body.point(0.3, 0), banner + keel) + spines.join('') + legs.join('') + path('skin', trunk, { own: own.prompt }) + path('belly', belly) + spot + head) + small.join('')
}

/**
 * How the head is held. `horn` and `gills` are angles from the right, for the
 * right side; `sweep` turns both sides the same way; `gaze` lifts eyes and
 * mouth; `tine` -1 puts the lower branch of the horn on its inner side; `coil` lays
 * the tail around the chin.
 */
const HOLD = {
  idle: { horn: -30, gills: [18, 48], sweep: 0, gaze: 0.1, tine: -1 },
  working: { horn: -58, gills: [-14, 14], sweep: -16, gaze: 0 },
  waiting: { horn: -74, gills: [-24, 4], sweep: 0, gaze: -0.16 },
}
const ALONE = {
  idle: { horn: -44, gills: [], sweep: 0, gaze: 0.06, coil: true, at: [52, 56], turn: 0, size: [1.02, 0.94] },
  working: { horn: -58, gills: [-12, 16], sweep: -38, gaze: 0.02, at: [58, 60], turn: 21, size: [1, 1] },
  waiting: { horn: -76, gills: [-46, -14], sweep: 0, gaze: -0.2, at: [50, 68], turn: 0, size: [1, 1.04] },
}

/** The head around 0 0: a pair of branched horns, which are the top gills, and two pairs of small gills. */
function skull({ triggers, own }, { state, detail, r, hold }) {
  const angle = (side, rise) => (side > 0 ? rise : 180 - rise) + hold.sweep
  const horns = [-1, 1].map((side) => {
    const root = [side * r * 0.5, -r * 0.62]
    const up = angle(side, hold.horn)
    const go = (along, out) => polar(polar(root, up, along * r), up + side * 90, out * r * (hold.tine ?? 1))
    const wide = r * [0.29, 0.25, 0.22][detail]
    const tines = detail
      ? [[[0.3, 0.02], [0.5, 0.26], [0.72, 0.46]], [[0.72, 0.02], [0.98, -0.1], [1.2, -0.12]]]
      : [[[0.42, 0.02], [0.64, 0.3], [0.86, 0.5]]]
    return turn('feel', root, path('horn', curve([go(-0.15, 0), go(0.35, 0.02), go(0.75, 0.04), go(1.02, 0.2), go(1.3, 0.3)]), { width: wide, own: own.model }) + tines.map((tine) => path('horn', curve(tine.map((point) => go(...point))), { width: wide * 0.8, own: own.model })).join(''))
  })
  const gills = [-1, 1].flatMap((side) => hold.gills.map((rise, i) => {
    const root = [side * r * [0.86, 0.84][i], r * [-0.14, 0.26][i]]
    const out = angle(side, rise)
    const length = r * (detail ? [0.66, 0.54] : [0.76, 0.66])[i]
    const fringe = detail > 1 ? [0.35, 0.62, 0.88].map((t) => {
      const from = polar(root, out, length * t)
      return path('gill', line(from, polar(from, out + side * 62, r * (0.3 - t * 0.12))), { width: r * 0.1 })
    }).join('') : ''
    return turn('feel', root, fringe + path('gill', line(root, polar(root, out, length)), { width: r * [0.29, 0.23, 0.16][detail] }), -0.25 - i * 0.25)
  }))
  const whiskers = range(detail ? Math.min(3, triggers) : 0).flatMap((i) => [-1, 1].map((side) => {
    const isOwn = i >= Math.min(3, triggers) - own.triggers
    const from = [side * r * 0.34, r * 0.62]
    const tip = [side * r * (1.22 - i * 0.2), r * (1.3 + i * 0.2)]
    return turn('feel', from, path('feeler', curve([from, [side * r * 0.74, r * 0.86], tip]), { width: r * (detail > 1 ? 0.15 : 0.22), own: isOwn }), -0.2)
  }))
  const face = `M0 ${-r * 0.86}C${r * 0.62} ${-r * 0.9} ${r * 1.06} ${-r * 0.5} ${r} ${r * 0.02}C${r * 0.95} ${r * 0.44} ${r * 0.62} ${r * 0.9} 0 ${r * 0.9}C${-r * 0.62} ${r * 0.9} ${-r * 0.95} ${r * 0.44} ${-r} ${r * 0.02}C${-r * 1.06} ${-r * 0.5} ${-r * 0.62} ${-r * 0.9} 0 ${-r * 0.86}Z`
  const lip = r * (0.5 + hold.gaze)
  const muzzle = `M${-r * 0.7} ${lip}Q0 ${lip - r * 0.26} ${r * 0.7} ${lip}Q${r * 0.42} ${r * 0.9} 0 ${r * 0.9}Q${-r * 0.42} ${r * 0.9} ${-r * 0.7} ${lip}Z`
  const level = r * hold.gaze
  const eyes = [-1, 1].map((side) => (state === 'idle'
    ? path('lid', `M${side * r * 0.74} ${level}Q${side * r * 0.54} ${level + r * 0.22} ${side * r * 0.34} ${level}`, { width: r * (detail > 1 ? 0.12 : 0.17) })
    : dot('eye', [side * r * 0.54, level], r * (detail > 1 ? 0.155 : 0.2))))
  const low = lip + r * 0.06
  const mouth = detail > 1 ? path('lid', state === 'waiting' ? `M${-r * 0.3} ${low}Q0 ${low + r * 0.3} ${r * 0.3} ${low}` : `M${-r * 0.26} ${low}Q0 ${low + r * 0.14} ${r * 0.26} ${low}`, { width: r * 0.09 }) : ''
  const ring = [[1.02, -0.1], [1.42, 0.35], [1.08, 1.12], [0, 1.5], [-1.05, 1.22], [-1.5, 0.5], [-1.42, -0.12], [-1.08, 0.36], [-0.62, 0.74], [0, 0.85], [0.62, 0.72], [0.94, 0.42]]
  const coil = hold.coil ? path('coil', curve(ring.map(([x, y]) => [x * r, y * r]), true)) : ''
  return gills.join('') + horns.join('') + path('skin', face, { own: own.prompt }) + path('muzzle', muzzle) + whiskers.join('') + eyes.join('') + mouth + coil
}

/** The head alone, which stands for the animal at the size of an icon. Each state has its own outline. */
function portrait(creature, { state, detail }) {
  const hold = ALONE[state]
  const r = detail ? 26 : 28
  const spot = creature.privileged ? dot('spot', [0, -r * 0.5], detail ? 4.5 : 7) : ''
  return turn('body', [50, 60], `<g transform="translate(${at(hold.at)}) rotate(${hold.turn}) scale(${hold.size.join(' ')})">${skull(creature, { state, detail, r, hold })}${spot}</g>`)
}

/** A small fish. */
function fish([x, y], own) {
  return `<g transform="translate(${at([x, y])})">${turn('fish', [0, 0], turn('tail', [-5, 0], path('fin', 'M-4 0L-12 -5.5L-9.5 0L-12 5.5Z', { own })) + path('skin', 'M-7 0Q0 -7.5 9 0Q0 7.5 -7 0Z', { own }) + dot('eye', [4.8, -0.9], 1.3))}</g>`
}
