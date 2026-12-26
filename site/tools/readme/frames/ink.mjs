import fs from 'node:fs'

/** Lines, boxes and letters of the framework pictures, in the colours of Kohaku Gems. */
const PAIRS = {
  text: ['#24211d', '#f3efe9'],
  quiet: ['#655e57', '#a8a29a'],
  line: ['#cdc5ba', '#4a4540'],
  trace: ['#a89f94', '#857d75'],
  amber: ['#d4920a', '#d4920a'],
  aquamarine: ['#4c9989', '#4c9989'],
  sapphire: ['#0f52ba', '#6f9be6'],
  iolite: ['#5a4fcf', '#9d94f0'],
}
const HAN = { 'zh-CN': "'PingFang SC','Noto Sans SC','Microsoft YaHei'", zh: "'PingFang TC','Noto Sans TC','Microsoft JhengHei'" }
const MONO = "ui-monospace,SFMono-Regular,Consolas,'Liberation Mono',monospace"
/** A picture of the site as an address that holds it. */
const held = (name) => `data:image/webp;base64,${fs.readFileSync(new URL(`../../../src/assets/looks/${name}.webp`, import.meta.url)).toString('base64')}`

const escape = (text) => String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;')

export function ink(theme, lang) {
  const c = Object.fromEntries(Object.entries(PAIRS).map(([name, pair]) => [name, pair[theme === 'dark' ? 1 : 0]]))
  const wash = theme === 'dark' ? 0.14 : 0.1
  const ground = theme === 'dark' ? '#0d1117' : '#ffffff'

  const write = (x, y, text, { size = 14, bold = false, colour = 'text', mono = false, at = 'start' } = {}) =>
    `<text x="${x}" y="${y}" font-size="${size}"${bold ? ' font-weight="600"' : ''}${mono ? ` font-family="${MONO}" xml:space="preserve"` : ''}${at === 'start' ? '' : ` text-anchor="${at}"`} fill="${c[colour]}">${escape(text)}</text>`
  const box = (x, y, w, h, { colour = 'line', round = 10, dashed = false, tint = false, wide = 1.5 } = {}) =>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${round}" fill="${tint ? c[colour] : 'none'}" fill-opacity="${wash}" stroke="${c[colour]}" stroke-width="${wide}"${dashed ? ' stroke-dasharray="5 4"' : ''}/>`
  const line = (d, { colour = 'line', dashed = false, wide = 1.5, arrow = '' } = {}) =>
    `<path d="${d}" fill="none" stroke="${c[colour]}" stroke-width="${wide}" stroke-linecap="round" stroke-linejoin="round"${dashed ? ' stroke-dasharray="2 5"' : ''}${arrow.includes('end') ? ` marker-end="url(#${colour})"` : ''}${arrow.includes('start') ? ` marker-start="url(#${colour})"` : ''}/>`
  const dot = (x, y, r, colour) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c[colour]}"/>`
  /** A creature in a ring: its face, or in a large ring the whole figure. */
  const creature = (x, y, r, look, { bare = false } = {}) =>
    bare
      ? `<image x="${x - r}" y="${y - r}" width="${2 * r}" height="${2 * r}" href="${held(look)}"/>`
      : `<circle cx="${x}" cy="${y}" r="${r}" fill="${c.amber}" fill-opacity="${wash}" stroke="${c.amber}" stroke-width="1.5"/><image x="${x - r + 1}" y="${y - r + 1}" width="${2 * r - 2}" height="${2 * r - 2}" clip-path="circle()" href="${held(`${look}-face`)}"/>`
  const pill = (x, y, w, text) =>
    `<rect x="${x - w / 2}" y="${y - 13}" width="${w}" height="26" rx="13" fill="${ground}"/>${box(x - w / 2, y - 13, w, 26, { colour: 'aquamarine', round: 13, tint: true })}${write(x, y + 4.5, text, { size: 13.5, mono: true, at: 'middle' })}`
  const page = (w, h, title, parts) => {
    const heads = ['line', 'aquamarine', 'amber', 'quiet'].map((name) => `<marker id="${name}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="${c[name]}"/></marker>`).join('')
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 ${w + 2} ${h + 2}" width="${w}" role="img" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',${HAN[lang] ?? ''}${HAN[lang] ? ',' : ''}'Noto Sans',Helvetica,Arial,sans-serif"><title>${escape(title)}</title><defs>${heads}</defs>${parts.flat(9).join('')}</svg>\n`
  }
  return { write, box, line, dot, creature, pill, page, c }
}
