/**
 * What stands beside a way to install that is not a whole release yet, told by `release.json`: a candidate (`3.1.0rc1`,
 * from `npm run release -- --candidate`), or a release whose files of a Mac come hours after the others: `later` in
 * `release.json` names the products that wait for them.
 */
import release from './data/release.json' with { type: 'json' }

export const candidate = /rc\d+$/.test(release.version)

/** What stands at a product, `app` or `terminal`, while its files for a Mac are still to come. */
export const later = (t, product, system) => (system === 'macos' && release.later?.includes(product) ? `<p class="small later">${t('coming.later')}</p>` : '')

/** Beside what installs a candidate: that it is one, and the way to the last release. */
export const trial = (t) => (candidate ? `<p class="small trial">${t('coming.trial', { version: release.version, stable: release.stable.version, notes: release.stable.notes })}</p>` : '')
