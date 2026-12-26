/** KT as a framework, on the site for developers. */
export const FRAMEWORK = 'https://karyo.kohaku-lab.org/{locale}/terrarium'
export const SOURCE = 'https://github.com/Kohaku-Lab/KohakuTerrarium'
/** The page about what is new, and the languages it is written in, the one for all others first. */
export const NEWS = { page: '/whats-new/3.0', codes: ['zh-TW'] }
/** The menu, in order: the key of the name, and the address, for a page of this site after the language. */
const MENU = [
  ['menu.new', NEWS.page],
  ['menu.examples', '/examples'],
  ['menu.framework', FRAMEWORK],
  ['menu.download', '/download'],
  ['menu.docs', '/docs'],
]
/** The page about what is new for a reader of `code`: whether it is in another language, and its address. */
export function news(code) {
  const own = NEWS.codes.includes(code)
  return { other: !own, href: `/${own ? code : NEWS.codes[0]}${NEWS.page}` }
}
/** The menu in one language: the key of each name, the address and the page of this site it leads to. */
export const menu = (code) => MENU.map(([name, page]) => {
  if (page === NEWS.page) return { page, name: news(code).other ? `${name}.other` : name, href: news(code).href }
  return page.startsWith('/') ? { page, name, href: `/${code}${page}` } : { name, href: page.replace('{locale}', code) }
})
