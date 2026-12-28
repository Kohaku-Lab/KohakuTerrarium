/** Pictures of KT itself on the front page: those of the docs, the README and the story of 3.0, in the language of the page. */
import { readFileSync } from 'node:fs'
import { plain } from '../../words/index.mjs'

/** Where the pictures of one place in KT are, from `src/`. */
const DOCS = (name) => (theme, code) => `../../docs/${code}/pictures/${name}-${theme}.webp`
const README = (name, form) => (theme, code) => `../../images/readme/page/${name}-${form}-${theme}-${code === 'zh-TW' ? 'zh' : code}.webp`
const STORY = (name) => (theme, code) => `./assets/story/${code === 'zh-TW' ? '' : `${code}/`}${name}-${theme}.webp`
const FRONT = (name) => (theme, code) => `./assets/front/${name}-${theme}-${code}.webp`

/** Each picture, and for a phone a closer one. */
const PICTURES = {
  window: [DOCS('chat-window'), FRONT('window-tall')],
  card: [DOCS('graph-chat')],
  ...Object.fromEntries(['graph', 'workspace', 'inspector', 'terminal', 'ktui'].map((name) => [name, [README(name, 'wide'), README(name, 'tall')]])),
  agents: [STORY('symbionts-work')],
  place: [DOCS('works-where')],
  models: [STORY('start-companies')],
}

/** Width and height in the head of a WebP file. */
function sizeOf(file) {
  const head = readFileSync(new URL(`../../${file}`, import.meta.url)).subarray(0, 30)
  const kind = head.toString('latin1', 12, 16)
  if (kind === 'VP8X') return [head.readUIntLE(24, 3) + 1, head.readUIntLE(27, 3) + 1]
  if (kind === 'VP8 ') return [head.readUInt16LE(26) & 0x3fff, head.readUInt16LE(28) & 0x3fff]
  const bits = head.readUInt32LE(21)
  return [(bits & 0x3fff) + 1, ((bits >> 14) & 0x3fff) + 1]
}

/** One picture, light and dark. Only the one that shows is fetched, when it comes near. */
export function picture(name, { asset, code, t }) {
  const [whole, near] = PICTURES[name]
  const size = (file) => { const [width, height] = sizeOf(file); return `width="${width}" height="${height}"` }
  const one = (theme) => {
    const file = whole(theme, code)
    const closer = near && `<source media="(max-width: 639px)" srcset="${asset(near(theme, code))}" ${size(near(theme, code))}>`
    return `<picture class="when-${theme}">${closer ?? ''}<img src="${asset(file)}" ${size(file)} alt="${plain(t(`shot.${name}`))}" loading="lazy" decoding="async"></picture>`
  }
  return `<div class="shot" data-shot="${name}">${one('light')}${one('dark')}</div>`
}
