/**
 * The time until 3.0 is out, told by what a visitor can install, the release in `release.json`. Before 3.0 every
 * page says that it is still to come. A candidate of 3.0 has all that the pages describe but the package managers.
 * `npm run release` ends both, `npm run release -- --candidate` the first.
 * The files of a Mac can come hours after the others: `later` in `release.json` names the products that wait for them.
 */
import release from './data/release.json' with { type: 'json' }
import { SOURCE } from './menu.mjs'
import { plain, wordsFor } from './words/index.mjs'

export const soon = Number(release.version.split('.')[0]) < 3
export const candidate = /rc\d+$/.test(release.version)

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

const said = (t) => ` <small class="soon">${t('coming.mark')}</small>`
/** What stands beside a command that works from 3.0 on. */
export const mark = (t) => (soon ? said(t) : '')
/** What stands beside a package manager: these get releases only. */
export const packaged = (t) => (soon || candidate ? said(t) : '')

/** What stands at a product, `app` or `terminal`, while its files for a Mac are still to come. */
export const later = (t, product, system) => (system === 'macos' && release.later?.includes(product) ? `<p class="small later">${t('coming.later')}</p>` : '')

/** Beside what installs a candidate: that it is one, and the way to the last release. */
export const trial = (t) => (candidate ? `<p class="small trial">${t('coming.trial', { version: release.version, stable: release.stable.version, notes: release.stable.notes })}</p>` : '')
