/** Pictures of the real screens, in the colours of the page and the language of the reader. */
import { plain } from '../words/index.mjs'

/** One picture out of `src/assets/<folder>`, light and dark; `alt` is a word key. */
export const shotOf = ({ folder, asset, code, t }) => (name, [width, height], className, alt = `alt.${name}`) => `<div class="shot ${className}">${['light', 'dark'].map((theme) => `<img class="when-${theme}" src="${asset(`./assets/${folder}/${name}-${theme}-${code}.webp`)}" alt="${plain(t(alt))}" width="${width}" height="${height}" loading="lazy" decoding="async">`).join('')}</div>`
