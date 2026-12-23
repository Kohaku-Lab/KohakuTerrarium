/** Geometry shared by the body plans. All drawings live in a 100 × 100 box. */

const n = (value) => +value.toFixed(1)
export const at = ([x, y]) => `${n(x)} ${n(y)}`
export const mix = (a, b, t) => a + (b - a) * t
export const rad = (degrees) => (degrees * Math.PI) / 180
export const polar = ([x, y], angle, length) => [x + Math.cos(rad(angle)) * length, y + Math.sin(rad(angle)) * length]
export const line = (...points) => `M${points.map(at).join('L')}`
export const range = (count) => Array.from({ length: count }, (_, index) => index)

/** A smooth curve through points; `closed` joins its ends. */
export function curve(points, closed = false) {
  const count = points.length
  const point = (i) => (closed ? points[(i + count) % count] : points[Math.max(0, Math.min(count - 1, i))])
  let d = `M${at(points[0])}`
  for (let i = 0; i < (closed ? count : count - 1); i += 1) {
    const [a, b, c, e] = [point(i - 1), point(i), point(i + 1), point(i + 2)]
    d += `C${at([b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6])} ${at([c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6])} ${at(c)}`
  }
  return closed ? `${d}Z` : d
}

/**
 * A spine bent by `heading(s)`, in degrees, for s from 0 (tail) to 1 (head).
 * `point(s, side)` is the place `side` units to the left of the way it goes;
 * past its ends the spine goes on straight.
 */
export function spine(heading, length, steps = 60) {
  const points = [[0, 0]]
  for (const i of range(steps)) points.push(polar(points[i], heading((i + 0.5) / steps), length / steps))
  let move = [0, 0]
  const point = (s, side = 0) => {
    const i = Math.max(0, Math.min(steps - 1, Math.floor(s * steps)))
    const t = s * steps - i
    const angle = rad(heading(Math.max(0, Math.min(1, s))))
    return [mix(points[i][0], points[i + 1][0], t) + Math.sin(angle) * side + move[0], mix(points[i][1], points[i + 1][1], t) - Math.cos(angle) * side + move[1]]
  }
  return {
    point,
    heading,
    place(x, y, s = 0.5, side = 0) {
      const now = point(s, side)
      move = [move[0] + x - now[0], move[1] + y - now[1]]
    },
  }
}

/** One stroked or filled path. `own` marks an organ that differs from the parent's. */
export const path = (kind, d, { width, own, extra = '' } = {}) => `<path class="kc-${kind}${own ? ' kc-own' : ''}"${width ? ` stroke-width="${n(width)}"` : ''} d="${d}"${extra}/>`
export const dot = (kind, [x, y], r, { own, extra = '' } = {}) => `<circle class="kc-${kind}${own ? ' kc-own' : ''}" cx="${n(x)}" cy="${n(y)}" r="${n(r)}"${extra}/>`
export const turn = (name, [x, y], content, delay = 0) => `<g class="kc-${name}" style="transform-origin:${n(x)}px ${n(y)}px;animation-delay:${delay}s">${content}</g>`
