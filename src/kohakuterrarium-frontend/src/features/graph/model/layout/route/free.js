/**
 * Where the stretches of right-angled lines lie between their bends: in the
 * middle of the free space around them, which several lines share evenly.
 * Works on lines that run to the right. Pure.
 */

import { INSIDE, near } from "@/features/graph/model/layout/route/stretch"
import { LANE, tidy, turnBox } from "@/features/graph/model/layout/route/way"

const ROUNDS = 6
/** How far a line that turns around something keeps off it where there is room without end. */
const AROUND = 36
/** What stays free beside a node where lines go in and out, beside its other sides and beside a title. */
const EDGE = Object.freeze({ port: 16, side: 8, title: 4 })
const LEAST_GAP = 8
const OFF_FRAME = 6
const CORNER = 10

/** Rows and columns of a line in turn, [y, x, y, …, y], or null for one that does not run so. */
export function turnsOf(points) {
  const [a, b] = [points[0], points[points.length - 1]]
  if (points.length === 2) return near(a.y, b.y) ? [a.y, (a.x + b.x) / 2, b.y] : null
  if (points.length % 2) return null
  const out = []
  for (let i = 0; i < points.length - 1; i++) {
    const key = i % 2 ? "x" : "y"
    if (!near(points[i][key], points[i + 1][key])) return null
    out.push(points[i][key])
  }
  return out
}

/** The line from `from` to `to` over such rows and columns. */
export function lineOf(turns, from, to) {
  const corners = turns
    .slice(1)
    .map((v, i) => (i % 2 ? { x: turns[i], y: v } : { x: v, y: turns[i] }))
  return tidy([from, ...corners, to])
}

/** Every stretch between two bends that lies in a column (`parity` 1) or a row (0). */
function stretchesOf(lines, parity) {
  const out = []
  for (const line of lines) {
    const { turns, from, to } = line
    const last = turns.length - 1
    for (let i = parity ? 1 : 2; i < last; i += 2) {
      const at = turns[i]
      const ends = [turns[i - 2] ?? from.x, turns[i + 2] ?? to.x]
      const [lo, hi] = [Math.min(turns[i - 1], turns[i + 1]), Math.max(turns[i - 1], turns[i + 1])]
      // Back to where it came from (-1: both ends lie before it, 1: after it), or on (0).
      const back = ends.every((e) => e < at) ? -1 : ends.every((e) => e > at) ? 1 : 0
      out.push({ line, i, at, lo, hi, back, ends, keys: line.keys, limit: line.limit })
    }
  }
  return out.sort((a, b) => a.at - b.at || a.ends[0] + a.ends[1] - b.ends[0] - b.ends[1])
}

/** Stretches that lie on each other and belong to lines with a port in common, as one. */
function barsOf(stretches) {
  const bars = []
  for (const s of stretches) {
    const same = []
    for (let k = bars.length - 1; k >= 0 && near(bars[k].at, s.at); k--)
      if (bars[k].lo <= s.hi && bars[k].hi >= s.lo && s.keys.some((key) => bars[k].keys.has(key)))
        same.push(bars[k])
    const bar = same[0] || { at: s.at, lo: s.lo, hi: s.hi, keys: new Set(), members: [] }
    if (!same.length) bars.push(bar)
    for (const other of [...same.slice(1), { ...s, members: [s] }]) {
      bar.lo = Math.min(bar.lo, other.lo)
      bar.hi = Math.max(bar.hi, other.hi)
      for (const key of other.keys) bar.keys.add(key)
      bar.members.push(...other.members)
      if (bars.includes(other)) bars.splice(bars.indexOf(other), 1)
    }
  }
  return bars
}

/** Set the free space of a bar, `low` to `high`: up to the next node on each side and to the ends of its lines. */
function measure(bar, walls, edge) {
  let [low, high] = [-Infinity, Infinity]
  let [before, after] = [edge, edge]
  const from = (at, title) => {
    if (at > low) [low, before] = [at, title ? EDGE.title : edge]
  }
  const upTo = (at, title) => {
    if (at < high) [high, after] = [at, title ? EDGE.title : edge]
  }
  for (const { start, end, lo, hi, title } of walls) {
    if (lo >= bar.hi + CORNER || hi <= bar.lo - CORNER) continue
    if (end <= bar.at + 0.5) from(end, title)
    else if (start >= bar.at - 0.5) upTo(start, title)
    // A title may be crossed, not run along.
    else if (lo < bar.hi - INSIDE && hi > bar.lo + INSIDE && (!title || end - start < hi - lo)) {
      if (bar.at - start < end - bar.at) upTo(start, title)
      else from(end, title)
    }
  }
  for (const { back, ends } of bar.members) {
    if (back <= 0) from(back ? Math.max(...ends) : Math.min(...ends))
    if (back >= 0) upTo(back ? Math.min(...ends) : Math.max(...ends))
  }
  const third = (high - low) / 3
  Object.assign(bar, { low, high, rims: [Math.min(before, third), Math.min(after, third)] })
}

/** The ends of a bar: where along it each lies, and to which side the line goes on from there. */
function tipsOf({ members }) {
  const tips = new Map()
  for (const { line, i, at, ends } of members)
    ends.forEach((end, k) => {
      const tip = { at: line.turns[k ? i + 1 : i - 1], way: Math.sign(end - at) }
      tips.set(`${tip.at}|${tip.way}`, tip)
    })
  return [...tips.values()]
}

const overlap = (a, b) => a.lo < b.hi - 1 && b.lo < a.hi - 1

/** How often the ends of `a` and `b` cross when `a` lies on the lower side of `b`. */
function crossings(a, b) {
  const into = (bar, way, other) =>
    bar.tips.filter((t) => t.way === way && t.at > other.lo + 1 && t.at < other.hi - 1).length
  return into(a, 1, b) + into(b, -1, a)
}

/** Whether two bars run along each other in one free space. */
const beside = (a, b) =>
  overlap(a, b) && a.at > b.low && a.at < b.high && b.at > a.low && b.at < a.high

/** Put bars that may still go anywhere, or lie on each other, in the order in which they cross least. */
function sortOut(bars) {
  for (let i = 1; i < bars.length; i++)
    for (let at = i, k = i - 1; k >= 0; k--) {
      const [a, b] = [bars[k], bars[at]]
      if (!beside(a, b)) continue
      const free = near(a.at, b.at) || a.limit === Infinity || b.limit === Infinity
      if (!free || crossings(b, a) >= crossings(a, b)) break
      bars.splice(at, 1)
      bars.splice(k, 0, b)
      at = k
    }
}

/** Where each bar had best lie within its `reach`, side by side with those in the same free space. */
function place(bars, { walls, frames, edge }) {
  for (const bar of bars) {
    measure(bar, walls, edge)
    const held = bar.members.reduce((a, b) => (b.limit < a.limit ? b : a))
    const first = held.line.first[held.i]
    bar.limit = held.limit
    bar.reach = (at) => Math.max(first - held.limit, Math.min(first + held.limit, at))
    bar.tips = tipsOf(bar)
    bar.before = bar.after = 0
    bar.next = []
  }
  sortOut(bars)
  bars.forEach((a, i) => {
    for (let k = i + 1; k < bars.length; k++) if (beside(a, bars[k])) a.next.push(bars[k])
  })
  const back = [...bars].reverse()
  for (const a of bars) for (const b of a.next) b.before = Math.max(b.before, a.before + 1)
  for (const a of back) for (const b of a.next) a.after = Math.max(a.after, b.after + 1)
  for (const bar of bars) {
    const { low, high, rims, before, after, members } = bar
    const each = (high - low - rims[0] - rims[1]) / (before + after + 1)
    const turns = members.every((s) => s.back === members[0].back) ? members[0].back : 0
    bar.gap = Math.min(LEAST_GAP, each)
    let want = bar.at
    if (high > low && turns < 0)
      want = low + Math.min(rims[0] + (before + 0.5) * each, AROUND + before * LANE)
    else if (high > low && turns > 0)
      want = high - Math.min(rims[1] + (after + 0.5) * each, AROUND + after * LANE)
    else if (high > low && each < Infinity) want = low + rims[0] + (before + 0.5) * each
    for (const f of frames)
      if (f.lo < bar.hi && f.hi > bar.lo && Math.abs(want - f.at) < OFF_FRAME)
        want = f.at + (bar.at < f.at ? -OFF_FRAME : OFF_FRAME)
    bar.want = bar.reach(Math.round(want))
  }
  // Those that hold still keep their place: the others go around them.
  for (const a of bars)
    for (const b of a.next) b.want = b.reach(Math.max(b.want, a.want + Math.min(a.gap, b.gap)))
  for (const a of back) {
    if (a.high > a.low) a.want = a.reach(Math.min(a.want, a.high - a.rims[1]))
    for (const b of a.next) a.want = a.reach(Math.min(a.want, b.want - Math.min(a.gap, b.gap)))
    if (a.high > a.low) a.want = a.reach(Math.max(a.want, a.low + a.rims[0]))
  }
}

/** Whether two lines between the same ends pass the same sides of everything, wherever their bends lie. */
export function sameWay(a, b, boxes) {
  const [one, other] = [turnsOf(a), turnsOf(b)]
  if (one?.length !== other?.length) return false
  if (!one) return true
  return one.every((at, i) => {
    if (!i || i === one.length - 1) return true
    const spans = [one, other].map((t) => [t[i - 1], t[i + 1]].sort((p, q) => p - q))
    const lo = Math.min(spans[0][0], spans[1][0]) + INSIDE
    const hi = Math.max(spans[0][1], spans[1][1]) - INSIDE
    const [start, end] = [at, other[i]].sort((p, q) => p - q)
    return !boxes.some((box) => {
      const { x, y, width, height } = i % 2 ? box : turnBox(box)
      return x < end && x + width > start && y < hi && y + height > lo
    })
  })
}

/**
 * `lines` ({points, keys, limit}) with every stretch between two bends set
 * free, none farther than its `limit` from where it is. `keys` name what
 * a line shares with others: those with one in common stay on each other.
 *
 * @param boxes  nodes, and with `title` what lines had better not cover
 * @param frames lanes no stretch lies on
 * @returns the points of each line
 */
export function setFree(lines, boxes, frames) {
  const led = lines.map((line) => {
    const { points } = line
    const turns = turnsOf(points)
    return { ...line, turns, first: turns && [...turns], from: points[0], to: points.at(-1) }
  })
  const bent = led.filter((l) => l.turns)
  const sides = [1, 0].map((parity) => ({
    parity,
    walls: boxes.map(({ x, y, width, height, title }) =>
      parity
        ? { start: x, end: x + width, lo: y, hi: y + height, title }
        : { start: y, end: y + height, lo: x, hi: x + width, title },
    ),
    frames: frames.filter((f) => f.flat === !parity),
    edge: parity ? EDGE.port : EDGE.side,
  }))
  const rounds = bent.some((l) => l.limit === Infinity) ? ROUNDS : 2
  for (let round = 0; round < rounds; round++)
    for (const side of sides) {
      const stretches = stretchesOf(bent, side.parity)
      const thin = stretches.filter((s) => s.hi - s.lo < 1)
      const bars = barsOf(stretches.filter((s) => s.hi - s.lo >= 1))
      place(bars, side)
      for (const { members, want } of bars) for (const { line, i } of members) line.turns[i] = want
      // What has no length yet shows nowhere: it waits where it will grow.
      for (const s of thin) {
        const alone = barsOf([{ ...s, limit: Infinity }])
        place(alone, side)
        s.line.turns[s.i] = s.line.first[s.i] = alone[0].want
      }
    }
  return led.map(({ points, turns, from, to }) => (turns ? lineOf(turns, from, to) : points))
}
