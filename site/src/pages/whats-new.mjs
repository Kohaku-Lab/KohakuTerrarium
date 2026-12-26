import measured from '../data/measured.json' with { type: 'json' }
import screens from '../data/terminal.json' with { type: 'json' }
import { NEWS, RELEASE } from '../menu.mjs'
import { plain, wordsFor } from '../words/index.mjs'
import { markup } from '../words/markup.mjs'
import zhTW from '../words/whats-new/zh-TW.mjs'
import { foot } from './bits.mjs'
import { scenesOf } from './screens/scene.mjs'
import { terminal } from './terminal.mjs'

const WORDS = { 'zh-TW': zhTW }

/**
 * The recorded moments of each area, the second one below its second text: the folder and name of the
 * pictures, and the middle of what matters on a computer and on a tablet. `phone` has words of its own.
 */
const SCENES = {
  gems: [{ folder: 'views', name: 'gems', at: 0.36, tablet: 0.45 }],
  teams: [{ folder: 'session', name: 'graph', at: 0.3, tablet: 0.55, size: [1360, 700] }, { folder: 'views', name: 'room', at: 0.4, tablet: 0.6 }],
  studio: [{ folder: 'views', name: 'studio', at: 0.43, tablet: 0.32, phone: true }],
  agents: [{ folder: 'views', name: 'connect', at: 0.52, tablet: 0.75 }],
  anywhere: [{ folder: 'views', name: 'outside', at: 0.5, tablet: 0.5, beside: 'phone' }, { folder: 'views', name: 'machines', at: 0.3, tablet: 0.57, phone: true }],
  screen: [{ folder: 'views', name: 'screen', at: 0.75, tablet: 0.45 }],
  work: [{ folder: 'session', name: 'canvas', at: 0.75, tablet: 0.45, phone: true }, { folder: 'views', name: 'ask', at: 0.75, tablet: 0.45 }],
  memory: [{ folder: 'views', name: 'memory', at: 1, tablet: 0.55 }],
  'goes-on': [{ folder: 'views', name: 'waits', at: 0.45, tablet: 0.6 }],
}

/** The page about what is new in 3.0, in one language: everything as one list, the big things one by one, then the small ones. */
export function whatsNew({ code, asset }) {
  const t = wordsFor(code)
  const words = WORDS[code]
  /** Words with their places: `{place|words}` is where a line of the overview leads to. */
  const say = (text) => markup(text, code).replace(/\{([\w-]+)\|([^}]+)\}/g, '<span class="place" id="$1">$2</span>')
  const paragraphs = (list) => list.map((text) => `<p>${say(text)}</p>`).join('')
  const guide = ([page, name]) => `<a href="/${code}/docs/${page.includes('/') ? page : `guides/${page}`}">${name}</a>`

  const scene = ({ folder, name, at, tablet, phone, size, beside }, alts) => {
    const alt = () => alts[name]
    const draw = scenesOf({ folder, asset, code, t: (key) => (key === 'alt' ? alt() : key === 'alt.phone' ? alts[`${name}-phone`] : t(key)) })
    return draw(name, { computer: { alt: 'alt', at, ...(size && { size }) }, ...(tablet && { tablet: { alt: 'alt', at: tablet }, phone: { alt: phone ? 'alt.phone' : 'alt' } }) }, { beside })
  }
  const pictures = ({ id, alt }) => {
    if (id !== 'terminal') return SCENES[id].map((one) => scene(one, alt))
    return [`<div class="screen">${terminal(screens[`back.${code}`], alt.tty, 'wide')}${terminal(screens[`back-n.${code}`], alt.tty, 'slim')}</div>`]
  }

  const line = ([place, name, few]) => `<li><a href="#${place}">${markup(name, code)}</a>${few ? ` <span>${markup(few, code)}</span>` : ''}</li>`
  const group = ({ id, h }, lines) => `<section><h2><a href="#${id}">${h}</a></h2>${lines.length ? `<ul>${lines.map(line).join('')}</ul>` : ''}</section>`
  const overview = `<header class="opening"><h1>${words.h}</h1><nav class="all" aria-label="${words.overview}">${[...words.areas.map((area) => group(area, area.things)), ...words.lists.map((list) => group(list, list.items)), group({ id: 'speed', h: words.speed.h }, []), group({ id: 'gone', h: words.gone.h }, [])].join('\n')}</nav></header>`

  const areas = words.areas.map((area) => {
    const [first, second] = pictures(area)
    const how = `<p class="on"><b>${words.on}</b> ${say(area.on)}</p><p class="to">${words.guides}　${area.guides.map(guide).join('　')}</p>`
    return `<section class="area" id="${area.id}" aria-labelledby="${area.id}-h"><div class="said"><h2 id="${area.id}-h">${area.h}</h2><div>${paragraphs(area.p)}${second ? '' : how}</div></div>
${first}${second ? `<div class="said more"><div>${paragraphs(area.second)}${how}</div></div>\n${second}` : ''}</section>`
  })

  const small = words.lists.map(({ id, h, items }) => `<section id="${id}"><h3>${h}</h3><dl>${items.map(([place, name, , text, page]) => `<div id="${place}"><dt>${markup(name, code)}</dt><dd>${markup(text, code)}${page ? ` ${guide([page, words.guides])}` : ''}</dd></div>`).join('')}</dl></section>`)

  const { speed, gone } = words
  const amount = (value, { unit, before, now }) => `${value.toLocaleString(code, { minimumFractionDigits: Math.max(...[before, now].map((one) => String(one).split('.')[1]?.length ?? 0)) })} ${speed.units[unit]}`
  const date = new Date(measured.on).toLocaleDateString(code, { dateStyle: 'long', timeZone: 'UTC' })
  const slower = measured.rows.some(({ before, now }) => now > before) ? speed.slower : ''
  const table = `<section class="speed" id="speed" aria-labelledby="speed-h"><h2 id="speed-h">${speed.h}</h2><table><thead><tr><th scope="col">${speed.what}</th><th scope="col">2.2.7</th><th scope="col">3.0</th></tr></thead><tbody>${measured.rows.map((row) => `<tr><th scope="row">${speed.rows[row.what]}</th><td>${amount(row.before, row)}</td><td>${amount(row.now, row)}</td></tr>`).join('')}</tbody></table><p class="small">${speed.p.replace('{date}', date)}${slower}</p></section>`
  const changed = `<section class="gone" id="gone" aria-labelledby="gone-h"><h2 id="gone-h">${gone.h}</h2><ul>${gone.items.map((item) => `<li>${say(item)}</li>`).join('')}</ul><p>${say(gone.more).replace('{notes}', `<a href="${RELEASE}">${gone.notes}</a>`)}</p><p class="small">${words.note}</p></section>`

  const html = `<div class="site whats-new">${overview}
${areas.join('\n')}
<section class="others" aria-labelledby="others-h"><h2 id="others-h">${words.small}</h2>${small.join('\n')}</section>
${table}
${changed}
${foot(t, code, NEWS.page)}</div>`
  return { route: NEWS.page, title: words.title, description: plain(words.description), image: asset(`./assets/cards/whats-new-${code}.png`), html, script: './client/whats-new.js' }
}
