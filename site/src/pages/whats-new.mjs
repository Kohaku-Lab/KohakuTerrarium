import { readFileSync } from 'node:fs'
import { candidate, soon } from '../coming.mjs'
import { NEWS } from '../menu.mjs'
import { wordsFor } from '../words/index.mjs'
import { foot } from './bits.mjs'

const HEAD = /^<!--(.*?)\|(.*?)-->\n/
/** A sentence that is true only until 3.0 is out: about apt, dnf and Homebrew. */
const UNTIL = /<span class="until">.*?<\/span>/gs
/** What a candidate of 3.0 does not have yet. */
const FROM = /<!--from-->(.*?)<!--\/from-->/gs

/** The story of 3.0 and behind it, at `#all`, every change. `src/story/<language>.html` is made from its sources outside of this site; `{{name}}` is a picture, one with words in it in the folder of its language. */
export function whatsNew({ code, asset }) {
  const text = readFileSync(new URL(`../story/${code}.html`, import.meta.url), 'utf8')
  const [, title, description] = text.match(HEAD)
  const story = text.replace(HEAD, '').replace(UNTIL, (words) => (soon || candidate ? words : '')).replace(FROM, (_, entry) => (soon || candidate ? '' : entry)).replace(/\{\{([\w./-]+)\}\}/g, (_, name) => asset(`./assets/story/${name}`))
  const html = `<div class="story">${story}</div>\n<div class="site">${foot(wordsFor(code), code, NEWS.page)}</div>`
  return { route: NEWS.page, title, description, image: asset(`./assets/cards/whats-new-${code}.png`), html, script: './client/whats-new.js' }
}
