/** A stage that shows creatures, channels and wires, and the glass around each connected group, with one level of water in all of it. */
import { createStage } from '../../../src/kohakuterrarium-frontend/src/features/looks/play/stage.js'
import { pageData } from '../client/data.js'
import { animal } from '../figures/animal.js'
import { CAST } from '../figures/cast.mjs'
import { Figure } from '../figures/figure.js'
import { GROW, HOP } from './beats.js'
import { bestSpot } from './bubble.js'
import { glass } from './field.js'

const NS = 'http://www.w3.org/2000/svg'
const svg = (tag, cls, parent) => {
  const el = document.createElementNS(NS, tag)
  if (cls) el.setAttribute('class', cls)
  parent?.append(el)
  return el
}
const div = (cls, parent, tag = 'div') => {
  const el = document.createElement(tag)
  el.className = cls
  parent?.append(el)
  return el
}
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)
const WAVE = 96
/** How fast a creature gets to its new place. */
const GLIDE = 2.6
/** A figure is as wide as the circle that its edges end at, and leans on the card at the foot of it. */
const WIDE = 2.12
const FOOT = 0.98
/** How many figures of one stage move at once. */
const MOVING = 3
/** From this radius on a creature is large. */
const LARGE = 50
/** A stage below this width has its places in a zigzag, and one place for what is said. */
export const NARROW = 820
let worlds = 0

export class World {
  constructor(host, { r = 26, cell = 10, words, onTap, labels = true, glassPad = 24, groupName, level = null, headroom = 0, large = r >= LARGE, lazy = false } = {}) {
    Object.assign(this, { host, r, cell, words, onTap, labels, glassPad, groupName, level, headroom, large, lazy })
    host.classList.add('world')
    this.svg = svg('svg', 'w-svg', host)
    this.svg.setAttribute('aria-hidden', 'true')
    this.gMachines = svg('g', 'w-machines', this.svg)
    this.gGlass = svg('g', 'w-glass', this.svg)
    this.inside = `glass-${(worlds += 1)}`
    const clip = svg('clipPath', '', this.svg)
    clip.id = this.inside
    this.clip = svg('path', '', clip)
    this.gScene = svg('g', 'w-scene', this.svg)
    this.gScene.setAttribute('clip-path', `url(#${this.inside})`)
    this.gRim = svg('g', 'w-rim', this.svg)
    this.gEdges = svg('g', 'w-edges', this.svg)
    this.gBeads = svg('g', 'w-beads', this.svg)
    this.gBodies = svg('g', 'w-bodies', this.svg)
    this.html = div('w-html', host)
    this.figures = new Map()
    this.turns = createStage(MOVING)
    this.reset()
    this.size()
  }

  reset() {
    for (const g of [this.gMachines, this.gGlass, this.gScene, this.gRim, this.gEdges, this.gBeads, this.gBodies]) g.replaceChildren()
    this.html.replaceChildren()
    this.nodes = new Map()
    this.water = this.level === null ? null : svg('path', 'water', this.gScene)
    this.edges = new Map()
    this.beads = []
    this.groups = new Map()
    this.machines = []
    this.bubble = null
    this.time = 0
    this.still = false
    if (this.w) this.fill()
  }

  size() {
    this.w = this.host.clientWidth
    this.host.classList.toggle('narrow', this.w < NARROW)
    this.h = this.host.clientHeight
    this.svg.setAttribute('viewBox', `0 0 ${this.w} ${this.h}`)
    this.letters()
    for (const n of this.nodes.values()) {
      if (n.kind !== 'creature') this.measure(n)
      this.aim(n)
    }
    for (const m of this.machines) this.frame(m)
    this.fill()
    this.still = false
  }

  /** Large creatures have larger names, small ones when asked; `lines` is the height of a card. */
  letters() {
    const text = this.large ? 1.18 : 1
    this.lines = 42 * text
    this.host.style.setProperty('--text', text)
  }

  /** Water up to `level`, a share of the height. */
  fill(level = this.level) {
    this.level = level
    if (!this.water) return
    const y = level * this.h
    let d = `M0 ${y}`
    for (let x = 0; x < this.w + WAVE; x += WAVE) d += `q${WAVE / 4} -5 ${WAVE / 2} 0t${WAVE / 2} 0`
    this.water.setAttribute('d', `${d}V${this.h}H0Z`)
  }

  aim(n) {
    const edge = n.kind === 'creature' ? 0 : n.hw + 8
    n.tx = Math.max(edge, Math.min(this.w - edge, n.at[0] * this.w))
    n.ty = n.at[1] * this.h
  }

  // ── structure ──────────────────────────────────────────────

  /** `look` is one of `cast.mjs` unless it is given; `land` puts it on a piece of land. */
  creature(id, at, { from, home, look = CAST[id], name = id, land = false, state = 'idle' } = {}) {
    if (this.nodes.has(id)) return this.move(id, at)
    const g = svg('g', 'body', this.gBodies)
    const el = div('w-name', this.html, this.onTap ? 'button' : 'div')
    el.innerHTML = `<span class="stand"><span><b>${name}</b><small><i class="dot-state"></i><span></span></small></span><span class="helpers"></span></span>`
    if (this.onTap) {
      el.type = 'button'
      el.addEventListener('click', () => this.onTap(id))
    }
    const n = { id, kind: 'creature', at, g, el, look, scale: 0, goal: 1, home: home ?? from ?? id, x: 0, y: 0 }
    if (this.labels) n.figure = this.figure(n)
    else this.face(n)
    this.nodes.set(id, n)
    if (land) n.land = this.shore()
    this.place(n, from)
    this.state(id, state)
    return n
  }

  shore() {
    const g = svg('g', 'land', this.gScene)
    const w = this.r * 1.75
    const low = this.labels ? this.r * 0.5 + this.lines - 2 : this.r * 1.1
    const top = `M${-w} -2Q${-w * 0.5} -7 0 0T${w} 4`
    svg('path', 'earth', g).setAttribute('d', `${top}Q${w * 1.02} ${low * 0.42} ${w * 0.6} ${low * 0.72}Q${w * 0.2} ${low * 1.08} ${-w * 0.25} ${low * 0.94}T${-w * 0.86} ${low * 0.4}Q${-w * 1.06} ${low * 0.2} ${-w} -2Z`)
    svg('path', 'moss', g).setAttribute('d', top)
    return g
  }

  /** The figure of a creature; one that comes back after `reset` goes on where it was. */
  figure(n) {
    const key = `${n.id} ${n.look}`
    if (!this.figures.has(key)) this.figures.set(key, new Figure(n.look, { stage: this.turns, lazy: this.lazy }))
    const figure = this.figures.get(key)
    figure.resize(this.r * WIDE)
    n.el.prepend(figure.el)
    return figure
  }

  /** On a small stage a creature is a round face. */
  face(n) {
    const { color, face } = pageData.looks.girls[n.look]
    const { r } = this
    svg('circle', '', n.g).setAttribute('r', r)
    n.g.lastChild.setAttribute('fill', color)
    const picture = svg('image', 'face', n.g)
    for (const [name, value] of Object.entries({ href: face, x: -r, y: -r, width: 2 * r, height: 2 * r })) picture.setAttribute(name, value)
  }

  /** Sizes every figure anew, after `r` changed. */
  redraw() {
    for (const n of this.nodes.values()) n.figure?.resize(this.r * WIDE)
    this.still = false
  }

  /** Figures that rest keep the picture they show. */
  rest(value) {
    if (this.resting === value) return
    this.resting = value
    for (const figure of this.figures.values()) figure.rest(value)
  }

  /** The animals on the card of a creature: its sub-agents, and its commands in the background. */
  helpers(id, { subagents = 0, commands = 0 } = {}) {
    const n = this.nodes.get(id)
    if (!n) return
    n.helpers = { subagents, commands }
    n.el.querySelector('.helpers').replaceChildren(...Array(subagents).fill('axolotl').concat(Array(commands).fill('fish')).map((kind) => animal(kind, kind === 'fish' ? 20 : 24)))
    this.still = false
  }

  channel(id, at, { name = `#${id}`, home, from, kind = 'channel' } = {}) {
    if (this.nodes.has(id)) return this.move(id, at)
    const el = div(`w-pill is-${kind}`, this.html)
    el.textContent = name
    const g = this.labels ? null : svg('circle', `dot is-${kind}`, this.gBodies)
    g?.setAttribute('r', 3.2)
    const n = { id, kind, at, el, g, scale: 0, goal: 1, home, x: 0, y: 0 }
    this.measure(n)
    this.nodes.set(id, n)
    this.place(n, from)
    return n
  }

  measure(n) {
    ;[n.hw, n.hh] = this.labels ? [n.el.offsetWidth / 2, n.el.offsetHeight / 2] : [4, 4]
  }

  place(n, from) {
    this.aim(n)
    const src = from && this.nodes.get(from)
    n.x = src ? src.x : n.tx
    n.y = src ? src.y : n.ty
    this.still = false
  }

  /** A computer around the place `at`, with its name below it. */
  machine(name, at) {
    const g = svg('g', 'machine', this.gMachines)
    const el = this.labels ? div('w-machine', this.html) : null
    if (el) el.textContent = name
    const m = { at, el, screen: svg('rect', '', g), foot: svg('path', '', g) }
    this.machines.push(m)
    this.frame(m)
  }

  frame({ at, el, screen, foot }) {
    const [x, y] = [at[0] * this.w, at[1] * this.h]
    const { r, glassPad, labels } = this
    const half = labels ? Math.max(r + glassPad + 26, 84) : r + glassPad + 5
    const top = y - r - glassPad - (labels ? 16 : 5)
    const low = y + r + glassPad + (labels ? this.lines + 18 : 5)
    const stand = labels ? 12 : 4
    for (const [name, value] of Object.entries({ x: x - half, y: top, width: 2 * half, height: low - top, rx: labels ? 12 : 4 })) screen.setAttribute(name, value.toFixed(1))
    foot.setAttribute('d', `M${x} ${low}v${stand}M${x - half * 0.36} ${low + stand}h${half * 0.72}`)
    if (el) el.style.transform = `translate(${x.toFixed(0)}px,${(low + stand + 5).toFixed(0)}px) translate(-50%,0)`
  }

  move(id, at) {
    const n = this.nodes.get(id)
    if (!n) return
    n.at = at
    this.aim(n)
    this.still = false
    return n
  }

  state(id, state) {
    const n = this.nodes.get(id)
    if (!n || n.kind !== 'creature') return
    if (n.state === state) return
    n.state = state
    n.el.dataset.state = state
    n.figure?.act(state)
    n.el.querySelector('small span').textContent = this.words[state] ?? state
    this.still = false
  }

  /** kind: send (creature→channel), listen (channel→creature), both, wire, parent, plain */
  edge(a, b, kind, { bend = 0, faint = false } = {}) {
    const key = `${kind}:${a}>${b}`
    if (this.edges.has(key)) {
      const e = this.edges.get(key)
      e.goal = 1
      return e
    }
    const g = svg('g', `e ${kind}${faint ? ' faint' : ''}`, this.gEdges)
    const e = { key, a, b, kind, bend, p: 0, goal: 1, g, line: svg('path', 'l', g), tip: svg('path', 'tip', g), tip2: kind === 'both' ? svg('path', 'tip', g) : null }
    this.edges.set(key, e)
    this.still = false
    return e
  }

  /** Removes a creature or channel with its edges, or the edges between two nodes. */
  cut(a, b) {
    for (const e of this.edges.values()) {
      if (b === undefined ? e.a === a || e.b === a : (e.a === a && e.b === b) || (e.a === b && e.b === a)) e.goal = 0
    }
    if (b === undefined && this.nodes.has(a)) this.nodes.get(a).goal = 0
    this.still = false
  }

  // ── traffic ────────────────────────────────────────────────

  /** A message: into the channel once, out of it once for every listener. */
  send(from, channel) {
    const into = [...this.edges.values()].find((e) => e.a === from && e.b === channel && (e.kind === 'send' || e.kind === 'both'))
    const out = () => {
      for (const e of this.edges.values()) {
        if (e.kind === 'listen' && e.a === channel && e.b !== from) this.bead(e, false)
        if (e.kind === 'both' && e.b === channel && e.a !== from) this.bead(e, true)
      }
    }
    if (into) this.bead(into, false, out)
    else out()
  }

  wire(from, to) {
    const e = this.edges.get(`wire:${from}>${to}`)
    if (e) this.bead(e, false)
  }

  bead(e, back, then) {
    if (this.instant) return then?.()
    this.beads.push({ e, back, then, t: 0, el: svg('circle', `bead ${e.kind === 'wire' ? 'wire' : ''}`, this.gBeads) })
    this.still = false
  }

  /** A creature says something, until `hush`. The bubble goes where it covers no creature, name, channel or edge; on a narrow stage it has its own place at the top. */
  say(id, text, who = '') {
    this.hush()
    if (!this.nodes.has(id)) return
    const narrow = this.w < NARROW
    const el = div('w-say', this.html)
    if (who || narrow) div('who', el).textContent = who || id
    div('txt', el).textContent = text
    this.bubble = { id, el, ...(narrow ? { side: 'top', tail: 0 } : bestSpot(this, id, el.offsetWidth, el.offsetHeight)) }
    el.dataset.side = this.bubble.side
    el.style.setProperty('--tail', `${this.bubble.tail.toFixed(0)}px`)
    this.still = false
  }

  hush() {
    this.bubble?.el.remove()
    this.bubble = null
  }

  // ── groups ─────────────────────────────────────────────────

  /** Connected groups, the way KT derives graphs: whatever is linked shares one. */
  components(counted = (e) => e.goal > 0) {
    const root = new Map([...this.nodes.keys()].map((id) => [id, id]))
    const find = (id) => (root.get(id) === id ? id : find(root.get(id)))
    for (const e of this.edges.values()) if (counted(e) && root.has(e.a) && root.has(e.b)) root.set(find(e.a), find(e.b))
    const out = new Map()
    for (const id of this.nodes.keys()) {
      const key = find(id)
      if (!out.has(key)) out.set(key, [])
      out.get(key).push(id)
    }
    return [...out.values()]
  }

  // ── frame ──────────────────────────────────────────────────

  step(dt) {
    if (this.still && !this.beads.length) return
    this.time += dt
    let moving = false
    const k = this.instant ? 1 : 1 - Math.exp(-dt * GLIDE)
    const grow = this.instant ? 1 : dt / GROW
    for (const n of this.nodes.values()) {
      const dx = n.tx - n.x
      const dy = n.ty - n.y
      n.x += dx * k
      n.y += dy * k
      const ds = n.goal - n.scale
      n.scale += Math.sign(ds) * Math.min(Math.abs(ds), grow)
      if (Math.abs(dx) + Math.abs(dy) > 0.2 || ds) moving = true
      if (!n.goal && n.scale <= 0) {
        n.g?.remove()
        n.land?.remove()
        n.el.remove()
        this.nodes.delete(n.id)
      }
    }
    for (const e of this.edges.values()) {
      const d = e.goal - e.p
      e.p += Math.sign(d) * Math.min(Math.abs(d), grow * 0.9)
      if (d) moving = true
      if (!this.nodes.has(e.a) || !this.nodes.has(e.b) || (!e.goal && e.p <= 0)) {
        e.g.remove()
        this.edges.delete(e.key)
      }
    }
    this.draw(dt)
    this.still = !moving
  }

  /** How far a creature extends in a direction: its figure, or the card below it. */
  reach(ux, uy) {
    if (!this.labels || uy < 0.3) return this.r
    return Math.max(this.r, Math.min((this.r + this.lines - 1) / uy, 44 / Math.max(Math.abs(ux), 1e-3)))
  }

  /** The curve of an edge, cut where it meets its two ends. */
  curve(e) {
    const a = this.nodes.get(e.a)
    const b = this.nodes.get(e.b)
    const mx = (a.x + b.x) / 2 + (b.y - a.y) * e.bend
    const my = (a.y + b.y) / 2 - (b.x - a.x) * e.bend
    const trim = (n, x, y, gap) => {
      const dx = x - n.x
      const dy = y - n.y
      const len = Math.hypot(dx, dy) || 1
      const reach =
        n.kind === 'creature'
          ? this.reach(dx / len, dy / len) * n.scale + gap
          : Math.min((n.hw + gap) / Math.max(Math.abs(dx / len), 1e-3), (n.hh + gap) / Math.max(Math.abs(dy / len), 1e-3))
      const m = Math.min(reach, Math.hypot(b.x - a.x, b.y - a.y) * 0.72)
      return [n.x + (dx / len) * m, n.y + (dy / len) * m]
    }
    const [ax, ay] = trim(a, mx, my, e.kind === 'both' ? 6 : 3)
    const [bx, by] = trim(b, mx, my, 6)
    return { ax, ay, bx, by, mx, my }
  }

  draw(dt) {
    for (const n of this.nodes.values()) {
      const s = ease(Math.max(0, Math.min(1, n.scale)))
      const at = `translate(${n.x.toFixed(1)}px,${n.y.toFixed(1)}px)`
      if (n.kind === 'creature') {
        n.g.setAttribute('transform', `translate(${n.x.toFixed(1)} ${n.y.toFixed(1)}) scale(${s.toFixed(3)})`)
        n.el.style.transform = `${at} translate(-50%,${((FOOT - WIDE) * this.r).toFixed(1)}px) scale(${s.toFixed(3)})`
        n.el.style.transformOrigin = `50% ${(WIDE * this.r).toFixed(0)}px`
        n.el.style.opacity = s
        n.land?.setAttribute('transform', `translate(${n.x.toFixed(1)} ${(n.y + this.r * 1.02).toFixed(1)}) scale(${s.toFixed(3)})`)
      } else {
        n.el.style.transform = `${at} translate(-50%,-50%) scale(${s.toFixed(3)})`
        n.g?.setAttribute('transform', `translate(${n.x.toFixed(1)} ${n.y.toFixed(1)}) scale(${s.toFixed(3)})`)
      }
    }
    for (const e of this.edges.values()) {
      const c = this.curve(e)
      e.c = c
      const p = ease(e.p)
      e.line.setAttribute('d', `M${c.ax.toFixed(1)} ${c.ay.toFixed(1)}Q${c.mx.toFixed(1)} ${c.my.toFixed(1)} ${c.bx.toFixed(1)} ${c.by.toFixed(1)}`)
      if (p < 1) e.line.setAttribute('pathLength', '1')
      else e.line.removeAttribute('pathLength')
      e.line.style.strokeDasharray = p < 1 ? `${p} 1` : ''
      this.tip(e.tip, c.mx, c.my, c.bx, c.by, e.kind === 'parent' || p < 0.98)
      if (e.tip2) this.tip(e.tip2, c.mx, c.my, c.ax, c.ay, p < 0.98)
    }
    for (const b of this.beads) {
      b.t += dt / HOP
      const c = b.e.c
      if (b.t >= 1 || !this.edges.has(b.e.key)) {
        b.el.remove()
        b.done = true
        if (b.t >= 1) b.then?.()
        continue
      }
      const t = b.back ? 1 - ease(b.t) : ease(b.t)
      const q = (p0, p1, p2) => (1 - t) ** 2 * p0 + 2 * t * (1 - t) * p1 + t * t * p2
      b.el.setAttribute('cx', q(c.ax, c.mx, c.bx).toFixed(1))
      b.el.setAttribute('cy', q(c.ay, c.my, c.by).toFixed(1))
      b.el.setAttribute('r', 4.5)
    }
    this.beads = this.beads.filter((b) => !b.done)
    if (this.bubble) this.drawBubble()
    this.drawGlass()
  }

  tip(el, fx, fy, x, y, hide) {
    if (hide) return el.setAttribute('d', '')
    const a = Math.atan2(y - fy, x - fx)
    const p = (d, o) => `${(x + d * Math.cos(a) - o * Math.sin(a)).toFixed(1)} ${(y + d * Math.sin(a) + o * Math.cos(a)).toFixed(1)}`
    el.setAttribute('d', `M${p(3, 0)}L${p(-5.5, 4.2)}L${p(-5.5, -4.2)}Z`)
  }

  drawBubble() {
    const { id, el, dx, dy, side } = this.bubble
    const n = this.nodes.get(id)
    if (!n) return this.hush()
    if (side === 'top') return
    el.style.transform = `translate(${(n.x + dx).toFixed(0)}px,${(n.y + dy).toFixed(0)}px)`
  }

  drawGlass() {
    const seen = new Set()
    let whole = ''
    for (const ids of this.components((e) => e.p > 0)) {
      const prims = []
      for (const id of ids) {
        const n = this.nodes.get(id)
        const s = ease(Math.max(0, Math.min(1, n.scale)))
        if (n.kind === 'creature') {
          const drop = this.labels ? this.lines - 16 : 0
          prims.push({ ax: n.x, ay: n.y, bx: n.x, by: n.y + drop * s, r: (this.r + this.glassPad) * s })
        } else {
          const half = Math.max(0, n.hw - 10)
          prims.push({ ax: n.x - half * s, ay: n.y, bx: n.x + half * s, by: n.y, r: (n.hh + this.glassPad * 0.6) * s })
        }
      }
      for (const e of this.edges.values()) {
        if (!ids.includes(e.a) || !e.c) continue
        const p = ease(e.p)
        const { ax, ay, bx, by, mx, my } = e.c
        const cx = (ax + 2 * mx + bx) / 4
        const cy = (ay + 2 * my + by) / 4
        const r = (this.glassPad * 0.55 + 3) * (e.goal ? 1 : 0.35 + 0.65 * p)
        const lerp = (a, b, t) => a + (b - a) * t
        if (p === 1 && !e.bend) {
          prims.push({ ax, ay, bx, by, r })
          continue
        }
        const h1 = Math.min(1, p * 2)
        prims.push({ ax, ay, bx: lerp(ax, cx, h1), by: lerp(ay, cy, h1), r })
        if (p > 0.5) prims.push({ ax: cx, ay: cy, bx: lerp(cx, bx, p * 2 - 1), by: lerp(cy, by, p * 2 - 1), r })
      }
      const key = ids[0]
      seen.add(key)
      if (!this.groups.has(key)) this.groups.set(key, { tag: this.groupName ? div('w-group', this.html) : null, out: svg('path', 'g-out', this.gGlass), rim: svg('path', 'g-rim', this.gRim), in: svg('path', 'g-in', this.gRim) })
      const g = this.groups.get(key)
      const [outer, inner] = glass(prims, [0, -Math.min(6, this.glassPad / 4)], this.cell, this.glassPad * 2)
      g.out.setAttribute('d', outer)
      g.rim.setAttribute('d', outer)
      whole += outer
      g.in.setAttribute('d', inner)
      if (g.tag) this.nameGroup(g, ids, prims)
    }
    for (const [key, g] of this.groups) {
      if (seen.has(key)) continue
      g.out.remove()
      g.rim.remove()
      g.in.remove()
      g.tag?.remove()
      this.groups.delete(key)
    }
    this.clip.setAttribute('d', whole)
  }

  nameGroup(g, ids, prims) {
    const kept = this.components().find((c) => c.includes(ids[0])) ?? ids
    const text = this.groupName(kept.map((id) => this.nodes.get(id)).filter((n) => n.kind === 'creature' && n.goal))
    if (g.tag.textContent !== text) g.tag.textContent = text
    const bottom = (p) => Math.max(p.ay, p.by) + p.r
    const low = Math.max(...prims.map(bottom))
    /** Jars that stand over each other, or go from one computer to another, have their notes below their lowest part. */
    const under = this.w < NARROW && (this.groups.size > 1 || this.machines.length) ? prims.filter((p) => bottom(p) === low) : prims
    const left = Math.min(...under.map((p) => Math.min(p.ax, p.bx) - p.r))
    const right = Math.max(...under.map((p) => Math.max(p.ax, p.bx) + p.r))
    const half = g.tag.offsetWidth / 2 + 8
    const x = Math.max(half, Math.min(this.w - half, (left + right) / 2))
    g.tag.style.transform = `translate(${x.toFixed(0)}px,${Math.min(this.h - 24, low + 8).toFixed(0)}px) translate(-50%,0)`
  }

  /** Runs `fn` and shows its result without the movement in between. */
  jump(fn) {
    this.instant = true
    fn()
    this.step(1)
    this.step(1)
    this.instant = false
  }
}
