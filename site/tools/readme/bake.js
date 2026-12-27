/** Writes what happens in a World as one SVG file that plays by itself, without a script: GitHub shows a README's pictures, and runs nothing. */
import { embed } from './figures.js'

/** What a creature plays in each state: a loop over and over, or once. */
const PLAYS = { working: 'work', waiting: 'wait' }
const RATE = 10
const POINTS = 50
const HAN = { 'zh-CN': "'PingFang SC','Noto Sans SC','Microsoft YaHei'" }
const font = () => `Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',${HAN[document.documentElement.lang] ?? "'PingFang TC','Noto Sans TC','Microsoft JhengHei'"},sans-serif`
const MONO = "ui-monospace,'JetBrains Mono',SFMono-Regular,Menlo,Consolas,monospace"
const n1 = (v) => String(Math.round(v * 10) / 10).replace(/^(-?)0\./, '$1.')
const escape = (text) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;')

/** The colour that a CSS value has on this page. */
const probe = document.createElement('i')
const colour = (value) => {
  document.body.append(probe)
  probe.style.color = value
  const canvas = new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true })
  canvas.fillStyle = getComputedStyle(probe).color
  canvas.fillRect(0, 0, 1, 1)
  const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data
  return a === 255 ? `#${[r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('')}` : `rgb(${r} ${g} ${b}/${(a / 255).toFixed(2)})`
}

/** Values of one attribute over time, each a list of numbers of the same length. */
class Track {
  constructor() {
    this.keys = []
  }

  add(at, value) {
    this.keys.push([at, value])
  }

  /** Keeps the keys that a straight line between their neighbours would miss. */
  thin(slack) {
    const keep = new Set([0, this.keys.length - 1])
    const split = (a, b) => {
      let worst = slack
      let where = -1
      const [ta, va] = this.keys[a]
      const [tb, vb] = this.keys[b]
      for (let i = a + 1; i < b; i += 1) {
        const [t, v] = this.keys[i]
        const f = (t - ta) / (tb - ta)
        for (let j = 0; j < v.length; j += 1) {
          const off = Math.abs(v[j] - va[j] - (vb[j] - va[j]) * f)
          if (off > worst) [worst, where] = [off, i]
        }
      }
      if (where < 0) return
      keep.add(where)
      split(a, where)
      split(where, b)
    }
    if (this.keys.length > 2) split(0, this.keys.length - 1)
    return this.keys.filter((_, i) => keep.has(i))
  }
}

/** The corners of a smooth outline, as `POINTS` points of equal distance that begin at the left. */
function even(loop) {
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path')
  path.setAttribute('d', loop)
  const length = path.getTotalLength()
  const points = Array.from({ length: POINTS }, (_, i) => path.getPointAtLength((length * i) / POINTS))
  const first = points.reduce((best, p, i) => (p.x < points[best].x ? i : best), 0)
  return [...points.slice(first), ...points.slice(0, first)].flatMap(({ x, y }) => [x, y])
}

/** A closed curve that is pulled by every point and passes between them. */
const outline = (v) => {
  const count = v.length / 2
  const half = (value) => Math.round(value * 2) / 2
  const corner = (i) => [v[(i % count) * 2], v[(i % count) * 2 + 1]]
  const middle = (i) => corner(i).map((value, j) => half((value + corner(i + 1)[j]) / 2))
  let at = middle(count - 1)
  let d = `M${at.map(n1).join(' ')}q`
  for (let i = 0; i < count; i += 1) {
    const to = middle(i)
    d += `${corner(i).map((value, j) => n1(half(value) - at[j])).join(' ')} ${to.map((value, j) => n1(value - at[j])).join(' ')} `
    at = to
  }
  return `${d}z`.replace(/ -/g, '-').replace(' z', 'z')
}

/** Plays `advance` for `length` seconds and returns the file. */
export async function bake({ world, length, advance, caption, width, height, foot, wide, low }) {
  const frames = Math.round(length * RATE)
  const seconds = frames / RATE
  const nodes = new Map()
  const edges = new Map()
  const beads = new Map()
  const bubbles = new Map()
  const captions = []
  const glasses = []
  let shapes = null

  /** Where the parts of a card are, from the middle of its upper edge. */
  const card = (el) => {
    const stand = el.querySelector('.stand')
    const [name, dot, word] = ['b', '.dot-state', 'small span'].map((part) => stand.querySelector(part)).map((part) => ({
      x: part.offsetLeft - stand.offsetWidth / 2,
      y: part.offsetTop + part.offsetHeight / 2,
      wide: part.offsetWidth,
      text: part.textContent,
    }))
    return { width: stand.offsetWidth, height: stand.offsetHeight, name, dot, word }
  }

  const life = (map, key, at, fresh) => {
    if (!map.has(key)) map.set(key, { from: at, ...fresh() })
    const one = map.get(key)
    one.to = at + 1
    return one
  }

  for (let i = 0; i <= frames; i += 1) {
    advance(i ? 1 / RATE : 0.0001)
    const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)
    for (const n of world.nodes.values()) {
      const one = life(nodes, n.el, i, () => ({ n, place: new Track(), grown: new Track(), states: [] }))
      one.place.add(i, [n.x, n.kind === 'creature' ? n.y + low : n.y])
      one.grown.add(i, [ease(Math.max(0, Math.min(1, n.scale)))])
      if (n.kind !== 'creature') continue
      if (one.states.at(-1)?.state !== n.state) one.states.push({ state: n.state, from: i, card: card(n.el) })
      one.states.at(-1).to = i + 1
    }
    for (const e of world.edges.values()) {
      if (!e.c) continue
      const one = life(edges, e.g, i, () => ({ e, line: new Track(), drawn: new Track() }))
      one.line.add(i, [e.c.ax, e.c.ay, e.c.mx, e.c.my, e.c.bx, e.c.by])
      one.drawn.add(i, [ease(e.p)])
    }
    for (const b of world.beads) {
      const x = Number(b.el.getAttribute('cx'))
      if (!x) continue
      life(beads, b.el, i, () => ({ wire: b.e.kind === 'wire', place: new Track() })).place.add(i, [x, Number(b.el.getAttribute('cy'))])
    }
    if (world.bubble) {
      const { el, side, tail } = world.bubble
      life(bubbles, el, i, () => {
        const box = el.getBoundingClientRect()
        return { box, side, tail, who: el.querySelector('.who')?.textContent ?? '', text: el.querySelector('.txt').textContent }
      })
    }
    if (captions.at(-1)?.text !== caption()) captions.push({ text: caption(), from: i })
    captions.at(-1).to = i + 1
    const loops = [...world.groups.values()].flatMap((g) => {
      const [outer, inner] = [g.out, g.in].map((el) => (el.getAttribute('d') ?? '').split(/(?=M)/).filter(Boolean))
      return outer.map((d, j) => [d, inner[j] ?? d])
    })
    const now = loops.map(([outer, inner]) => [even(outer), even(inner)]).sort((a, b) => a[0][0] - b[0][0] || a[0][1] - b[0][1])
    if (!shapes || shapes.length !== now.length) {
      shapes = now.map(() => ({ from: i, outer: new Track(), inner: new Track() }))
      glasses.push(...shapes)
    }
    now.forEach(([outer, inner], j) => {
      shapes[j].to = i + 1
      shapes[j].outer.add(i, outer)
      shapes[j].inner.add(i, inner)
    })
  }

  const time = (i) => String(Math.round((i / frames) * 1e4) / 1e4).replace(/^0\./, '.')
  const shown = ({ from, to }) => {
    if (from === 0 && to >= frames) return ''
    const keys = from === 0 ? [[0, 'inline'], [to, 'none']] : to >= frames ? [[0, 'none'], [from, 'inline']] : [[0, 'none'], [from, 'inline'], [to, 'none']]
    return `<animate attributeName="display" calcMode="discrete" dur="${seconds}s" repeatCount="indefinite" keyTimes="${keys.map(([i]) => time(i)).join(';')}" values="${keys.map(([, v]) => v).join(';')}"/>`
  }
  /** One attribute over the whole time; before the first and after the last key it stays. */
  const moves = (track, name, write, slack, type) => {
    const keys = track.thin(slack)
    const first = write(keys[0][1])
    if (keys.every(([, v]) => write(v) === first)) return [first, '']
    if (keys[0][0] > 0) keys.unshift([0, keys[0][1]])
    if (keys.at(-1)[0] < frames) keys.push([frames, keys.at(-1)[1]])
    const tag = type ? 'animateTransform' : 'animate'
    return [first, `<${tag} attributeName="${name}"${type ? ` type="${type}"` : ''} dur="${seconds}s" repeatCount="indefinite" keyTimes="${keys.map(([i]) => time(i)).join(';')}" values="${keys.map(([, v]) => write(v)).join(';')}"/>`]
  }

  const text = 1.18
  const c = Object.fromEntries(Object.entries({
    card: 'var(--kg-card)', rim: 'var(--kg-line-strong)', inner: 'color-mix(in oklab, var(--kg-text) 13%, transparent)', water: 'color-mix(in oklab, var(--kg-mark-aquamarine) 15%, transparent)',
    earth: 'color-mix(in oklab, var(--kg-mark-amber) 24%, var(--kg-card))', moss: 'color-mix(in oklab, var(--kg-mark-aquamarine) 60%, var(--kg-mark-amber))',
    text: 'var(--kg-text)', canvas: 'var(--kg-canvas)', idle: 'var(--kg-ink-aquamarine)', waiting: 'var(--kg-ink-amber)', working: 'var(--kg-ink-aquamarine)',
    pill: 'color-mix(in oklab, var(--kg-mark-aquamarine) 28%, var(--kg-card))', send: 'var(--kg-mark-aquamarine)', wire: 'var(--kg-mark-sapphire)', parent: 'var(--kg-mark-sage)',
    dot: 'var(--kg-mark-amber)', ring: 'var(--kg-mark-aquamarine)', bead: 'var(--kg-ink-aquamarine)', beadwire: 'var(--kg-ink-sapphire)',
  }).map(([k, v]) => [k, colour(v)]))
  c.listen = c.both = c.send

  let defs = ''
  let back = ''
  let rims = ''
  let clips = ''
  glasses.forEach((g, i) => {
    const [outer, a] = moves(g.outer, 'd', outline, 1.2)
    const [inner, b] = moves(g.inner, 'd', outline, 1.2)
    defs += `<path id="o${i}" d="${outer}">${a}</path>`
    back += `<use href="#o${i}" fill="${c.card}">${shown(g)}</use>`
    clips += `<g clip-path="url(#k${i})">${shown(g)}<use href="#sea"/></g>`
    defs += `<clipPath id="k${i}"><use href="#o${i}"/></clipPath>`
    rims += `<g fill="none" stroke-linejoin="round">${shown(g)}<use href="#o${i}" stroke="${c.rim}" stroke-width="1.5"/><path d="${inner}" stroke="${c.inner}">${b}</path></g>`
  })

  const spot = (v) => `${n1(v[0])} ${n1(v[1])}`
  const place = (one, inside) => {
    const [at, a] = moves(one.place, 'transform', spot, 0.35, 'translate')
    const [grown, b] = moves(one.grown, 'transform', (v) => n1(Math.max(0.001, v[0]) * 10) / 10 || 0.001, 0.02, 'scale')
    return `<g transform="translate(${at})">${shown(one)}${a}<g transform="scale(${grown})">${b}${inside}</g></g>`
  }
  /** Shows something in several stretches of time. */
  const during = (runs) => {
    const keys = [[0, 'none']]
    for (const { from, to } of runs) keys.push([from, 'inline'], [Math.min(to, frames), 'none'])
    const kept = keys.filter(([at], i) => keys[i + 1]?.[0] !== at)
    return `<animate attributeName="display" calcMode="discrete" dur="${seconds}s" repeatCount="indefinite" keyTimes="${kept.map(([at]) => time(at)).join(';')}" values="${kept.map(([, v]) => v).join(';')}"/>`
  }
  const looks = new Map()
  for (const { n, states } of nodes.values()) if (n.kind === 'creature') looks.set(n.look, states.flatMap(({ state }) => PLAYS[state] ?? []))
  const figures = new Map()
  for (const [look, loops] of looks) figures.set(look, await embed(look, [...new Set(loops)], wide))
  for (const figure of figures.values()) defs += figure.defs()

  /** What a figure does in all its states: it works, calls once, and else stands still. */
  const acts = ({ states }, figure) => {
    const works = states.filter(({ state }) => state === 'working')
    const calls = states.filter(({ state }) => state === 'waiting').map(({ from, to }) => ({ from, to: Math.min(to, from + Math.round(figure.lasts('wait') * RATE)), end: to }))
    const rests = states.filter(({ state }) => state === 'idle').concat(calls.map(({ to, end }) => ({ from: to, to: end }))).filter(({ from, to }) => to > from)
    rests.sort((a, b) => a.from - b.from)
    let all = ''
    if (rests.length) all += `<g>${during(rests)}${figure.still()}</g>`
    if (works.length) all += `<g>${during(works)}${figure.loop('work')}</g>`
    for (const one of calls) all += `<g>${during([one])}${figure.once('wait', one.from / RATE, seconds)}</g>`
    return all
  }
  const DOTS = {
    idle: `<circle r="3" fill="none" stroke="${c.ring}" stroke-width="2"/>`,
    working: `<circle r="4" fill="${c.ring}"/>`,
    waiting: `<path transform="scale(.44) translate(-16 -16)" d="M16 2a14 14 0 1 0 14 14A14 14 0 0 0 16 2m0 26a12 12 0 1 1 12-12a12 12 0 0 1-12 12M16 22a1.5 1.5 0 1 0 0 3a1.5 1.5 0 1 0 0-3M17 8h-1.5a4.49 4.49 0 0 0-4.5 4.5v.5h2v-.5a2.5 2.5 0 0 1 2.5-2.5H17a2.5 2.5 0 0 1 0 5h-2v4.5h2V17a4.5 4.5 0 0 0 0-9" fill="${c.dot}"/>`,
  }
  const cardOf = ({ state, card: { width: wide_, height: high, name, dot, word } }) =>
    `<rect x="${n1(-wide_ / 2)}" y=".75" width="${n1(wide_)}" height="${n1(high - 1.5)}" rx="10" fill="${c.card}" stroke="${c.rim}"/><text x="${n1(name.x)}" y="${n1(name.y + 13 * text * 0.35)}" font-size="${n1(13 * text)}" font-weight="600" text-anchor="start" fill="${c.text}">${escape(name.text)}</text><g transform="translate(${n1(dot.x + dot.wide / 2)} ${n1(dot.y)})">${DOTS[state]}</g><text x="${n1(word.x)}" y="${n1(word.y + 11.5 * text * 0.35)}" font-size="${n1(11.5 * text)}" text-anchor="start" fill="${c[state]}">${escape(word.text)}</text>`
  let land = ''
  let bodies = ''
  for (const [el, one] of nodes) {
    const { n } = one
    if (n.kind === 'creature') {
      if (n.land) land += place(one, `<g transform="translate(0 ${n1(world.r * 1.02 - low)})">${n.land.innerHTML.replace(/class="earth"/, `fill="${c.earth}"`).replace(/class="moss"/, `fill="none" stroke="${c.moss}" stroke-width="6" stroke-linecap="round"`)}</g>`)
      bodies += place(one, acts(one, figures.get(n.look)) + one.states.map((run) => `<g>${shown(run)}${cardOf(run)}</g>`).join(''))
    } else {
      bodies += place(one, `<rect x="${n1(-n.hw)}" y="${n1(-n.hh)}" width="${n1(n.hw * 2)}" height="${n1(n.hh * 2)}" rx="${n1(n.hh)}" fill="${c.pill}"/><text y="${n1(4.2 * text)}" font-size="${n1(12 * text)}" font-weight="500" font-family="${MONO}" fill="${c.working}">${escape(el.textContent)}</text>`)
    }
  }

  let lines = ''
  const tip = (x, y, from) => {
    const a = Math.atan2(y - from[1], x - from[0])
    const p = (d, o) => `${n1(x + d * Math.cos(a) - o * Math.sin(a))} ${n1(y + d * Math.sin(a) + o * Math.cos(a))}`
    return `M${p(3, 0)}L${p(-5.5, 4.2)}L${p(-5.5, -4.2)}Z`
  }
  for (const one of edges.values()) {
    const { e } = one
    const tint = c[e.kind]
    const [d, a] = moves(one.line, 'd', (v) => `M${n1(v[0])} ${n1(v[1])}Q${n1(v[2])} ${n1(v[3])} ${n1(v[4])} ${n1(v[5])}`, 0.4)
    if (e.kind === 'parent') {
      const [o, b] = moves(one.drawn, 'opacity', (v) => v[0].toFixed(2), 0.03)
      lines += `<g>${shown(one)}<path d="${d}" fill="none" stroke="${tint}" stroke-width="1.75" stroke-dasharray="2 5" stroke-linecap="round" opacity="${o}">${a}${b}</path></g>`
      continue
    }
    const [dash, b] = moves(one.drawn, 'stroke-dasharray', (v) => `${v[0].toFixed(2)} 1`, 0.02)
    const whole = moves(one.drawn, 'opacity', (v) => (v[0] > 0.97 ? 1 : 0), 0.001)
    const ends = [moves(one.line, 'd', (v) => tip(v[4], v[5], [v[2], v[3]]), 0.4)]
    if (e.kind === 'both') ends.push(moves(one.line, 'd', (v) => tip(v[0], v[1], [v[2], v[3]]), 0.4))
    lines += `<g>${shown(one)}<path d="${d}" pathLength="1" fill="none" stroke="${tint}" stroke-width="1.75" stroke-dasharray="${dash}">${a}${b}</path><g fill="${tint}" opacity="${whole[0]}">${whole[1].replace('<animate ', '<animate calcMode="discrete" ')}${ends.map(([t, m]) => `<path d="${t}">${m}</path>`).join('')}</g></g>`
  }

  let dots = ''
  for (const one of beads.values()) {
    const [at, a] = moves(one.place, 'transform', spot, 0.4, 'translate')
    dots += `<g transform="translate(${at})">${shown(one)}${a}<circle r="4.5" fill="${one.wire ? c.beadwire : c.bead}" stroke="${c.card}" stroke-width="1.5"/></g>`
  }

  const host = world.host.getBoundingClientRect()
  let said = ''
  for (const one of bubbles.values()) {
    const [x, y, w, h] = [one.box.x - host.x, one.box.y - host.y, one.box.width, one.box.height]
    const mid = x + w / 2
    const rows = one.side === 'top' ? [[one.who, 13.5, 0.75, y + 21], [one.text, 14.5, 1, y + 41]] : null
    const points = { above: [x + one.tail, y + h], below: [x + one.tail, y], left: [x + w, y + one.tail], right: [x, y + one.tail] }[one.side]
    said += `<g>${shown(one)}<rect x="${n1(x)}" y="${n1(y)}" width="${n1(w)}" height="${n1(h)}" rx="12" fill="${c.text}"/>${points ? `<path d="M${n1(points[0])} ${n1(points[1] - 7)}l7 7-7 7-7-7z" fill="${c.text}"/>` : ''}${rows
      ? rows.map(([t, s, o, at]) => `<text x="${n1(mid)}" y="${n1(at)}" font-size="${s}" fill="${c.canvas}" opacity="${o}">${escape(t)}</text>`).join('')
      : `<text x="${n1(mid)}" y="${n1(y + h / 2 + 5)}" font-size="14.5" fill="${c.canvas}">${one.who ? `<tspan font-size="13.5" opacity=".75">${escape(one.who)}</tspan><tspan dx="7">${escape(one.text)}</tspan>` : escape(one.text)}</text>`}</g>`
  }
  const titles = captions.map((one) => `<text x="${width / 2}" y="${height - foot - 9}" font-size="16" font-weight="600" fill="${c.text}">${shown(one)}${escape(one.text)}</text>`).join('')
  const sea = `<g id="sea"><path d="${world.water.getAttribute('d')}" fill="${c.water}"/>${land}</g>`
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" font-family="${font()}" text-anchor="middle"><defs>${defs}${sea}</defs>${back}${clips}${rims}${lines}${dots}${bodies}${said}${titles}</svg>`
}
