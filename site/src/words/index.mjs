import download from './download.mjs'

const AT = ['en', 'zh-TW', 'zh-CN']
const all = { ...download }

const escape = (text) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;')

/**
 * The words of one language: `t(key, values)` gives HTML. In the words,
 * `code`, **bold** and [text](address) are markup, `{name}` is a value, and an
 * address that starts with `/` gets the language in front.
 */
export function wordsFor(code) {
  const at = AT.indexOf(code)
  return (key, values = {}) => {
    if (!all[key]) throw new Error(`no words for "${key}"`)
    return escape(all[key][at])
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, text, address) => `<a href="${address.startsWith('/') ? `/${code}${address}` : address}">${text}</a>`)
      .replace(/\{(\w+)\}/g, (_, name) => values[name])
  }
}

/** The same words without markup, for titles and attributes. */
export const plain = (html) => html.replace(/<[^>]+>/g, '')
