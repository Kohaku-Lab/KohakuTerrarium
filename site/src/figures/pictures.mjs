/** Figures as HTML, and where their pictures are. `asset` is the one a page gets from the generator. */
import known from '../data/looks.json' with { type: 'json' }
import { CAST } from './cast.mjs'

const file = (asset, name) => asset(`./assets/looks/${name}.webp`)

/** What `figure.js` and `animal.js` need of these looks, for the data of a page. */
export function looksOf(asset, ids) {
  const girl = (id) => {
    const { color, loops } = known.girls[id]
    return { color, still: file(asset, id), face: file(asset, `${id}-face`), loops: Object.fromEntries(Object.entries(loops).map(([name, loop]) => [name, { ...loop, src: file(asset, `${id}-${name}`) }])) }
  }
  return {
    girls: Object.fromEntries([...new Set(ids)].map((id) => [id, girl(id)])),
    animals: Object.fromEntries(Object.entries(known.animals).map(([kind, animal]) => [kind, { ...animal, src: file(asset, `${kind}-swims`) }])),
  }
}

export const EVERY = Object.keys(known.girls)
export const stillOf = (asset, name) => file(asset, CAST[name])
export const faceOf = (asset, name) => file(asset, `${CAST[name]}-face`)

/** A figure that stands still until `enliven` finds it. `state` is `idle`, `working` or `waiting`; `first` loads its picture with the page. */
export const figure = (asset, name, { size = 92, state = 'idle', first = false } = {}) =>
  `<span class="figure" data-look="${CAST[name]}" data-state="${state}" style="--size:${size}px" aria-hidden="true"><img src="${stillOf(asset, name)}" alt="" width="${size}" height="${size}" ${first ? 'fetchpriority="high"' : 'loading="lazy"'} decoding="async"></span>`

/** An axolotl (a sub-agent) or a fish (a command in the background) that does not move. */
export function animal(asset, kind, height = 26) {
  const { width, height: high } = known.animals[kind]
  return `<img class="animal" src="${file(asset, kind)}" alt="" width="${Math.round((width / high) * height)}" height="${height}" loading="lazy" decoding="async">`
}
