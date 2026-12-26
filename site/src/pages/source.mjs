import fs from 'node:fs'
import { escape } from './bits.mjs'

const folder = new URL('../snippets/', import.meta.url)
export const read = (name) => fs.readFileSync(new URL(name, folder), 'utf8').replaceAll('\r\n', '\n')

/* In Python: text, comment, decorator, keyword. */
const TOKENS = /("""[\s\S]*?"""|f?"(?:[^"\\]|\\.)*")|(#.*)|(@[\w.]+)|\b(async|await|with|as|from|import|def|class|return|for|in|if|raise|match|case|break|yield|lambda|not)\b/g
const KINDS = ['', 'str', 'rem', 'dec', 'word']

function colour(text) {
  let out = ''
  let last = 0
  for (const match of text.matchAll(TOKENS)) {
    out += `${escape(text.slice(last, match.index))}<i class="${KINDS[[1, 2, 3, 4].find((i) => match[i])]}">${escape(match[0])}</i>`
    last = match.index + match[0].length
  }
  return out + escape(text.slice(last))
}

/** A piece of Python with colours. */
export const source = (text, label) => `<pre class="source" tabindex="0" aria-label="${label}"><code>${colour(text)}</code></pre>`
