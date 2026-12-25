/** One recorded moment on each device that has it, in the colours of the page and the language of the reader. */
import { KINDS } from '../../client/screens/kinds.mjs'
import { plain } from '../../words/index.mjs'

/** The size of KT's page on each device when it was recorded. */
export const SIZES = { computer: [1360, 850], tablet: [1180, 820], phone: [390, 844] }

const LARGE = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M9.5 2.5h4v4M13.5 2.5l-4.5 4.5M6.5 13.5h-4v-4M2.5 13.5l4.5-4.5"/></svg>'

/** The switch between devices, when a moment has more than one. */
export const chooser = (kinds, t) => (kinds.length > 1 ? `<div class="choose" role="group" aria-label="${plain(t('screens.which'))}">${kinds.map((kind) => `<button type="button" value="${kind}" aria-pressed="false">${t(`screens.${kind}`)}</button>`).join('')}</div>` : '')

/**
 * Builds scenes out of the pictures in `src/assets/<folder>`: `name` on a
 * computer, `name-tablet`, `name-phone`, each light and dark.
 */
export function scenesOf({ folder, asset, code, t }) {
  const file = (name, kind, theme) => asset(`./assets/${folder}/${name}${kind === 'computer' ? '' : `-${kind}`}-${theme}-${code}.webp`)
  const shot = (name, kind, [width, height], alt, more = '') => `<div class="shot"${more} style="--w:${width};--h:${height}">${['light', 'dark'].map((theme) => `<img class="when-${theme}" src="${file(name, kind, theme)}" alt="${plain(t(alt))}" width="${width}" height="${height}" loading="lazy" decoding="async">`).join('')}</div>`

  /**
   * `on` says which devices have the moment: `{ computer: { alt, size, at, says }, phone: { alt }, terminal: { html } }`.
   * `at` is the middle of what matters, as a part of the width, for a page that shows only a part. `first` is
   * the device a scene is about, when it is about one. `beside` is a device whose picture lies over the computer's.
   */
  return (name, on, { first = '', beside = '' } = {}) => {
    const kinds = KINDS.filter((kind) => on[kind])
    const size = (kind) => on[kind].size ?? SIZES[kind]
    const [width, height] = size('computer')
    const views = kinds.map((kind) => {
      if (kind === 'terminal') return `<div data-kind="terminal" class="shell">${on.terminal.html}</div>`
      const over = kind === 'computer' && beside ? shot(name, beside, size(beside), on[beside].alt, ' data-beside') : ''
      return `<div data-kind="${kind}" data-at="${on[kind].at ?? 0.5}">${shot(name, kind, size(kind), on[kind].alt)}${over}</div>`
    })
    const says = kinds.map((kind) => (on[kind].says ? `<figcaption data-kind="${kind}">${on[kind].says}</figcaption>` : ''))
    return `<figure class="scene" data-kinds="${kinds.join(' ')}"${first && ` data-first="${first}"`} style="--w:${width};--h:${height}">
<div class="bar" hidden>${chooser(kinds, t)}<button type="button" class="large" aria-label="${plain(t('screens.large'))}" title="${plain(t('screens.large'))}" data-close="${plain(t('screens.close'))}">${LARGE}</button></div>
<div class="frame">${views.join('')}</div>${says.join('')}</figure>`
  }
}
