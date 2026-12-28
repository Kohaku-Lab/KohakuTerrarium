/** What KT looks like, what is in it, and what it works with. */
import { readFileSync } from 'node:fs'
import { picture } from './pictures.mjs'

/** The places in KT, each with its pictures. Beside them stands what a picture cannot show: what one can do there. */
const PLACES = { window: ['window'], graph: ['graph', 'card'], workspace: ['workspace'], inspector: ['inspector'], terminal: ['terminal'], ktui: ['ktui'] }
const FACTS = [1, 2, 3]

/** Each area of KT, with its English heading in the page of the docs that lists everything. Its headings stand in the same order in every language. */
const AREAS = {
  chat: 'A conversation', workspace: 'The workspace', teams: 'Teams', asks: 'What waits for you', page: 'Inspector and saved sessions', studio: 'Studio',
  gems: 'Work that goes on by itself', creature: 'What a creature can do', screens: 'Where creatures work', models: 'Models', terminal: 'In the terminal',
  phone: 'Phone and tablet', machines: 'Where creatures work', agents: 'Other agents', sessions: 'Sessions', install: 'Install, update, move', people: 'Servers and people',
}
const PLACE = 'whats-in-kt'

/** What KT works with, and the guides about it. */
const WITH = { agents: ['connect-agents'], place: ['work-elsewhere', 'laboratory'], models: ['models-and-keys'] }

/** The headings of that page. */
function headings(code) {
  const text = readFileSync(new URL(`../../../../docs/${code}/${PLACE}.md`, import.meta.url), 'utf8')
  return [...text.matchAll(/^#{2,3} (.+?)\r?$/gm)].map(([, words]) => words)
}

/** The id of a heading, as the docs give it. */
const idOf = (heading) => heading.toLowerCase().replace(/[^\p{L}\p{M}\p{N}_\s-]/gu, '').replace(/\s/g, '-')

export function looks(page) {
  const { t } = page
  const rows = Object.entries(PLACES).map(([name, pictures]) => `<article class="${name}"><div><h3>${t(`looks.${name}`)}</h3><ul>${FACTS.map((n) => `<li>${t(`looks.${name}.${n}`)}</li>`).join('')}</ul></div><div class="shots">${pictures.map((one) => picture(one, page)).join('')}</div></article>`)
  return `<section class="looks" aria-labelledby="looks-h"><h2 id="looks-h">${t('looks.h')}</h2><div class="places">${rows.join('\n')}</div><p class="small">${t('looks.note')}</p></section>`
}

export function inside({ t, code }) {
  const [named, here] = [headings('en'), headings(code)]
  const all = `/${code}/docs/${PLACE}`
  const areas = Object.entries(AREAS).map(([name, heading]) => `<li><h3><a href="${all}#${idOf(here[named.indexOf(heading)])}">${t(`inside.${name}`)}</a></h3><p>${t(`inside.${name}.p`)}</p></li>`)
  return `<section class="inside" aria-labelledby="inside-h"><h2 id="inside-h">${t('inside.h')}</h2><p class="lead">${t('inside.p')}</p><ul>${areas.join('\n')}
<li><a class="button main" href="${all}">${t('inside.all')}</a></li></ul></section>`
}

export function connected(page) {
  const { t, code } = page
  const parts = Object.entries(WITH).map(([name, guides]) => `<li>${picture(name, page)}<h3>${t(`with.${name}`)}</h3><p>${t(`with.${name}.p`)}</p><p class="to">${guides.map((guide) => `<a href="/${code}/docs/guides/${guide}">${t(`with.to.${guide}`)}</a>`).join(' ')}</p></li>`)
  return `<section class="with" aria-labelledby="with-h"><h2 id="with-h">${t('with.h')}</h2><ul>${parts.join('\n')}</ul></section>`
}
