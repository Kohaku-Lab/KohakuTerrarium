/**
 * The time before 3.0 is out: the pages describe it, while a visitor can install the release in `release.json`.
 * `npm run release` ends it, once GitHub has a 3.x release.
 */
import release from './data/release.json' with { type: 'json' }
import { SOURCE } from './menu.mjs'
import { plain, wordsFor } from './words/index.mjs'

export const soon = Number(release.version.split('.')[0]) < 3

/** The line that every page begins with until then: its words, and a link to the docs of the release. */
export function line(code) {
  const t = wordsFor(code)
  return { text: plain(t('coming.line', { version: release.version })), link: { text: plain(t('coming.docs', { version: release.version })), href: `${SOURCE}/tree/v${release.version}/docs/${code}` } }
}

/** The same line on a page of our own. */
export function strip(code) {
  if (!soon) return ''
  const { text, link } = line(code)
  return `<p class="coming">${text} <a href="${link.href}">${link.text}</a></p>`
}

/** What stands beside a command that works from 3.0 on. */
export const mark = (t) => (soon ? ` <small class="soon">${t('coming.mark')}</small>` : '')
