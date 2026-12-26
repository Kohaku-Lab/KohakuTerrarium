/** The glass around a connected group: the outline of a smooth union of discs and tubes. */

const smin = (a, b, k) => {
  const h = Math.max(k - Math.abs(a - b), 0) / k
  return Math.min(a, b) - h * h * k * 0.25
}

const MIN_AREA = 600

function distance(prims, x, y, k) {
  let d = 1e9
  for (const p of prims) {
    const vx = p.bx - p.ax
    const vy = p.by - p.ay
    const len = vx * vx + vy * vy
    const t = len ? Math.max(0, Math.min(1, ((x - p.ax) * vx + (y - p.ay) * vy) / len)) : 0
    const dx = x - p.ax - t * vx
    const dy = y - p.ay - t * vy
    d = smin(d, Math.sqrt(dx * dx + dy * dy) - p.r, k)
  }
  return d
}

/** Contours of `prims` ({ax, ay, bx, by, r}) at each distance in `levels`; one SVG path per level.
 * Holes are closed: a ring of creatures holds everything inside it. */
export function glass(prims, levels = [0], cell = 10, k = 34) {
  if (!prims.length) return levels.map(() => '')
  let x0 = 1e9
  let y0 = 1e9
  let x1 = -1e9
  let y1 = -1e9
  for (const p of prims) {
    x0 = Math.min(x0, p.ax - p.r, p.bx - p.r)
    y0 = Math.min(y0, p.ay - p.r, p.by - p.r)
    x1 = Math.max(x1, p.ax + p.r, p.bx + p.r)
    y1 = Math.max(y1, p.ay + p.r, p.by + p.r)
  }
  const pad = k * 0.25 + cell * 1.5
  x0 = Math.floor((x0 - pad) / cell) * cell
  y0 = Math.floor((y0 - pad) / cell) * cell
  const w = Math.ceil((x1 + pad - x0) / cell) + 1
  const h = Math.ceil((y1 + pad - y0) / cell) + 1
  const v = new Float32Array(w * h)
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) v[j * w + i] = distance(prims, x0 + i * cell, y0 + j * cell, k)
  return levels.map((level) => contour(v, w, h, level, x0, y0, cell))
}

function contour(v, w, h, level, x0, y0, cell) {
  const next = new Map()
  const at = new Map()
  const point = (id, i, j, horizontal) => {
    if (at.has(id)) return id
    const a = v[j * w + i] - level
    const b = v[horizontal ? j * w + i + 1 : (j + 1) * w + i] - level
    const t = a / (a - b)
    at.set(id, horizontal ? [x0 + (i + t) * cell, y0 + j * cell] : [x0 + i * cell, y0 + (j + t) * cell])
    return id
  }
  for (let j = 0; j < h - 1; j++) {
    for (let i = 0; i < w - 1; i++) {
      const o = j * w + i
      const c = (v[o] < level) | ((v[o + 1] < level) << 1) | ((v[o + w + 1] < level) << 2) | ((v[o + w] < level) << 3)
      if (c === 0 || c === 15) continue
      const T = () => point(o * 2, i, j, true)
      const B = () => point((o + w) * 2, i, j + 1, true)
      const L = () => point(o * 2 + 1, i, j, false)
      const R = () => point((o + 1) * 2 + 1, i + 1, j, false)
      const link = (a, b) => next.set(a, b)
      switch (c) {
        case 1: link(L(), T()); break
        case 2: link(T(), R()); break
        case 3: link(L(), R()); break
        case 4: link(R(), B()); break
        case 5: link(L(), T()); link(R(), B()); break
        case 6: link(T(), B()); break
        case 7: link(L(), B()); break
        case 8: link(B(), L()); break
        case 9: link(B(), T()); break
        case 10: link(T(), R()); link(B(), L()); break
        case 11: link(B(), R()); break
        case 12: link(R(), L()); break
        case 13: link(R(), T()); break
        case 14: link(T(), L()); break
      }
    }
  }
  let d = ''
  while (next.size) {
    const first = next.keys().next().value
    const loop = []
    let id = first
    while (id !== undefined && next.has(id)) {
      loop.push(at.get(id))
      const to = next.get(id)
      next.delete(id)
      id = to
    }
    if (area(loop) < -MIN_AREA) d += smooth(loop)
  }
  return d
}

/** Twice the signed area; the outside of a shape is negative, a hole positive. */
function area(p) {
  let s = 0
  for (let i = 0; i < p.length; i++) {
    const q = p[(i + 1) % p.length]
    s += p[i][0] * q[1] - q[0] * p[i][1]
  }
  return s
}

function smooth(p) {
  const n = p.length
  if (n < 4) return ''
  const mid = (a, b) => `${((a[0] + b[0]) / 2).toFixed(1)} ${((a[1] + b[1]) / 2).toFixed(1)}`
  let d = `M${mid(p[n - 1], p[0])}`
  for (let i = 0; i < n; i++) d += `Q${p[i][0].toFixed(1)} ${p[i][1].toFixed(1)} ${mid(p[i], p[(i + 1) % n])}`
  return d + 'Z'
}
