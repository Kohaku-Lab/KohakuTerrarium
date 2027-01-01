import coming from './coming.mjs'
import download from './download.mjs'
import examples from './examples.mjs'
import home from './home.mjs'
import { markup } from './markup.mjs'
import menu from './menu.mjs'
import missing from './missing.mjs'
import privacy from './privacy.mjs'
import screens from './screens.mjs'
import session from './session.mjs'

const AT = ['en', 'zh-TW', 'zh-CN']
const all = { ...coming, ...download, ...examples, ...home, ...menu, ...missing, ...privacy, ...screens, ...session }

/**
 * The words of one language: `t(key, values)` gives HTML. In the words,
 * `code`, **bold** and [text](address) are markup, `{name}` is a value, and an
 * address that starts with `/` gets the language in front.
 */
export function wordsFor(code) {
  const at = AT.indexOf(code)
  return (key, values = {}) => {
    if (!all[key]) throw new Error(`no words for "${key}"`)
    return markup(all[key][at], code).replace(/\{(\w+)\}/g, (_, name) => values[name])
  }
}

/** The same words without markup, for titles and attributes. */
export const plain = (html) => html.replace(/<[^>]+>/g, '')

/** The words whose keys start with one of `parts`, as plain text for a script of the page. */
export function wordList(code, parts) {
  const at = AT.indexOf(code)
  return Object.fromEntries(Object.entries(all).filter(([key]) => parts.includes(key.split('.')[0])).map(([key, words]) => [key, words[at]]))
}
