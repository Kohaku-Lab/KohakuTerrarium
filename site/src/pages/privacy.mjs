import words from '../words/privacy.mjs'
import { plain, wordsFor } from '../words/index.mjs'
import { foot } from './bits.mjs'

/** How many entries `privacy.part.1`, `.2`, … there are. */
const count = (part) => new Set(Object.keys(words).filter((key) => key.startsWith(`privacy.${part}.`) && /\d/.test(key)).map((key) => key.split('.')[2])).size
const numbers = (part) => Array.from({ length: count(part) }, (_, index) => `privacy.${part}.${index + 1}`)

const list = (part, t, tag = 'ul') => `<${tag} class="points">${numbers(part).map((key) => `<li>${t(key)}</li>`).join('')}</${tag}>`

/** What is sent, one row for each occasion; on a narrow screen each cell carries the name of its column. */
function table(part, first, t) {
  const heads = [first, 'privacy.sent', 'privacy.whom']
  const row = (key) => `<tr><th scope="row">${t(`${key}.use`)}</th>${['sent', 'whom'].map((cell, index) => `<td data-head="${plain(t(heads[index + 1]))}">${t(`${key}.${cell}`)}</td>`).join('')}</tr>`
  return `<table aria-labelledby="${part}"><thead><tr>${heads.map((key) => `<th scope="col">${t(key)}</th>`).join('')}</tr></thead><tbody>${numbers(part).map(row).join('')}</tbody></table>`
}

/** What KT sends, to whom and when, and how to delete it, in one language. */
export function privacy({ code }) {
  const t = wordsFor(code)
  const html = `<div class="site privacy"><header class="opening"><h1>${t('privacy.h')}</h1><p class="lead">${t('privacy.p')}</p><p class="small">${t('privacy.scope')}</p></header>
<section id="stays"><h2>${t('privacy.stays.h')}</h2>${list('stays', t)}</section>
<section id="leaves"><h2>${t('privacy.leaves.h')}</h2><p>${t('privacy.leaves.p')}</p>
<h3 id="self">${t('privacy.self.h')}</h3>${table('self', 'privacy.when', t)}
<h3 id="use">${t('privacy.use.h')}</h3>${table('use', 'privacy.what', t)}</section>
<section id="we"><h2>${t('privacy.we.h')}</h2><p>${t('privacy.we.p')}</p>${list('we', t)}</section>
<section id="delete"><h2>${t('privacy.delete.h')}</h2>${list('delete', t)}</section>
<section id="ask"><h2>${t('privacy.ask.h')}</h2><p>${t('privacy.ask.p')}</p></section>
${foot(t, code, '/privacy')}</div>`
  return { route: '/privacy', title: plain(t('privacy.h')), description: plain(t('privacy.p')), html, script: './client/privacy.js' }
}
