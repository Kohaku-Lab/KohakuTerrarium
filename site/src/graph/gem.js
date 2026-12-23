/** The cut of a creature: one outer facet per tool, one inner facet per other gene, a table for the prompt. */

const TAU = Math.PI * 2
const LIGHT = -2.2
const pt = (r, a) => [r * Math.cos(a), r * Math.sin(a)]
const xy = ([x, y]) => `${x.toFixed(2)} ${y.toFixed(2)}`
const jitter = (n) => ((Math.sin(n * 127.1 + 11.7) * 43758.5453) % 1 + 1) % 1

const shade = (angle, tilt, n) =>
  Math.max(0, Math.min(6, Math.round(3 + 2.7 * tilt * Math.cos(angle - LIGHT) + (jitter(n) - 0.5) * 1.5)))

/** @returns facets as `{ gene, d, s, cx, cy }`; `gene` is `t<i>`, `g<i>`, or `p<i>` for the prompt layers. */
export function cutGem({ tools, genes, prompts = 1 }, size) {
  const n = Math.max(3, tools)
  const r = size * (n < 4 ? 1.3 : n < 6 ? 1.12 : 1)
  const m = Math.max(3, genes)
  const inner = r * (n < 5 ? 0.45 : n < 9 ? 0.56 : 0.62)
  const start = -Math.PI / 2
  const outerAt = (i) => start + (i * TAU) / n
  const innerAt = (j) => start + ((j + 0.5) * TAU) / m
  const facets = []
  const add = (gene, pts, tilt) => {
    const cx = pts.reduce((s, p) => s + p[0], 0) / pts.length
    const cy = pts.reduce((s, p) => s + p[1], 0) / pts.length
    facets.push({ gene, d: `M${pts.map(xy).join('L')}Z`, s: shade(Math.atan2(cy, cx), tilt, facets.length + n), cx, cy })
  }
  let i = 0
  let j = -1
  while (i < n || j < m - 1) {
    const goOuter = i < n && (j >= m - 1 || outerAt(i + 1) - innerAt(j + 1) <= 1e-9)
    if (goOuter) {
      add(i < tools ? `t${i}` : '', [pt(r, outerAt(i)), pt(r, outerAt(i + 1)), pt(inner, innerAt(j))], 1)
      i++
    } else {
      add(j + 1 < genes ? `g${j + 1}` : '', [pt(inner, innerAt(j)), pt(inner, innerAt(j + 1)), pt(r, outerAt(i))], 0.7)
      j++
    }
  }
  for (let k = 0; k < prompts; k++) {
    const rk = inner * (1 - k * (prompts > 3 ? 0.2 : 0.27))
    const ring = Array.from({ length: m }, (_, q) => pt(rk, innerAt(q)))
    facets.push({ gene: `p${k}`, d: `M${ring.map(xy).join('L')}Z`, s: k % 2 ? 3 : 4, cx: 0, cy: 0 })
  }
  return facets
}

/** SVG paths of a cut. `mark` names the classes of a facet; a marked facet lies on a plain one, so it can fade in. */
export function gemMarkup(spec, r, mark = () => '') {
  const path = (f, extra) => `<path class="f s${f.s}${extra && ` ${extra}`}" data-gene="${f.gene}" d="${f.d}"/>`
  return cutGem(spec, r)
    .map((f) => {
      const extra = mark(f.gene)
      return extra ? path(f, '') + path(f, extra) : path(f, '')
    })
    .join('')
}
