/** The place in KT where something happens, cut out of a recorded screen and shown at its own size. */
import sizes from '../../data/spots.json' with { type: 'json' }
import { KINDS } from '../../client/screens/kinds.mjs'
import { plain } from '../../words/index.mjs'

/** The switch between devices, when a moment has more than one. */
const chooser = (kinds, t) => (kinds.length > 1 ? `<div class="choose" role="group" aria-label="${plain(t('screens.which'))}">${kinds.map((kind) => `<button type="button" value="${kind}" aria-pressed="false">${t(`screens.${kind}`)}</button>`).join('')}</div>` : '')

/** Builds spots out of the pictures in `src/assets/spots`: `NAME-THEME-LANGUAGE`, each at twice the size it is shown in. */
export function spotsOf({ asset, code, t }) {
  /** One cut-out, light and dark. */
  const cut = (name, alt) => {
    const [width, height] = sizes[name][code]
    return `<div class="cut" style="--w:${width}">${['light', 'dark'].map((theme) => `<img class="when-${theme}" src="${asset(`./assets/spots/${name}-${theme}-${code}.webp`)}" alt="${plain(t(alt))}" width="${width}" height="${height}" loading="lazy" decoding="async">`).join('')}</div>`
  }
  /** Cut-outs of one moment, one below the other: `[name, alt]`. `on` is `wide` or `narrow`, or `roomy` or `tight`, when only such a page has them. */
  const spot = (cuts, { says = '', on = '' } = {}) => `<figure class="spot"${on && ` data-on="${on}"`}>${cuts.map((one) => cut(...one)).join('')}${says && `<figcaption>${says}</figcaption>`}</figure>`
  /** One moment on several devices, a cut-out of each: `on` holds `{ html, says }` for a device, `first` is the one it is about. */
  const devices = (on, first) => {
    const kinds = KINDS.filter((kind) => on[kind])
    return `<figure class="scene" data-kinds="${kinds.join(' ')}" data-first="${first}"><div class="bar" hidden>${chooser(kinds, t)}</div>
<div class="frame">${kinds.map((kind) => `<div data-kind="${kind}">${on[kind].html}</div>`).join('')}</div>${kinds.map((kind) => `<figcaption data-kind="${kind}">${on[kind].says}</figcaption>`).join('')}</figure>`
  }
  return { cut, spot, devices }
}
