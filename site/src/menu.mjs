/** KT as a framework, on the site for developers. */
export const FRAMEWORK = 'https://karyo.kohaku-lab.org/{locale}/terrarium'
/** The menu, in order: the key of the name, and the address, for a page of this site after the language. */
export const MENU = [
  ['menu.examples', '/examples'],
  ['menu.framework', FRAMEWORK],
  ['menu.download', '/download'],
  ['menu.docs', '/docs'],
]
/** The address of an entry, with `{locale}` for the language. */
export const addressOf = (page) => (page.startsWith('/') ? `/{locale}${page}` : page)
export const SOURCE = 'https://github.com/Kohaku-Lab/KohakuTerrarium'
/** The page about what is new, and the languages it is written in. */
export const NEWS = { page: '/whats-new/3.0', codes: ['zh-TW'] }
/** The release notes of the same version. */
export const RELEASE = `${SOURCE}/releases/tag/v3.0.0`
