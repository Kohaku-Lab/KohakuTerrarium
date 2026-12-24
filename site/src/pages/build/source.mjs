import fs from 'node:fs'
import { escape } from '../bits.mjs'

const folder = new URL('../../snippets/', import.meta.url)
export const read = (name) => fs.readFileSync(new URL(name, folder), 'utf8').replaceAll('\r\n', '\n')

/** The lines of a config under each `#: part` in it. */
export const marked = (name) =>
  Object.fromEntries(
    read(name)
      .split(/^#: /m)
      .slice(1)
      .map((block) => [block.slice(0, block.indexOf('\n')), block.slice(block.indexOf('\n') + 1).trimEnd()]),
  )

/* In each: text, comment, decorator, keyword. */
const TOKENS = {
  js: /('[^']*'|`[^`]*`)|(\/\/.*)|()\b(const|await|new|if|function|return|import|from)\b/g,
  python: /("""[\s\S]*?"""|f?"(?:[^"\\]|\\.)*")|(#.*)|(@[\w.]+)|\b(async|await|with|as|from|import|def|class|return|for|in|if|raise|match|case|break|yield|lambda|not)\b/g,
  yaml: /("[^"]*")|(#.*)|()(^[ -]*[\w]+(?=:))/gm,
}
const KINDS = ['', 'str', 'rem', 'dec', 'word']

function colour(text, language) {
  let out = ''
  let last = 0
  for (const match of text.matchAll(TOKENS[language])) {
    out += `${escape(text.slice(last, match.index))}<i class="${KINDS[[1, 2, 3, 4].find((i) => match[i])]}">${escape(match[0])}</i>`
    last = match.index + match[0].length
  }
  return out + escape(text.slice(last))
}

export const source = (text, language, label) => `<pre class="source" tabindex="0" aria-label="${label}"><code>${colour(text, language)}</code></pre>`

/** How long a piece is, without its empty lines. */
export function length(text, t) {
  const n = text.split('\n').filter((line) => line.trim()).length
  return n === 1 ? t('build.line') : t('build.lines', { n })
}
