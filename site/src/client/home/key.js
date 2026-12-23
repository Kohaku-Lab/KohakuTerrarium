import { drawCreature } from '../../../../art/creatures/index.mjs'

const FISH = '<svg class="kc" width="24" height="18" viewBox="-13 -9 24 18" aria-hidden="true"><path class="kc-fin" d="M-4 0L-12 -5.5L-9.5 0L-12 5.5Z"/><path class="kc-skin" d="M-7 0Q0 -7.5 9 0Q0 7.5 -7 0Z"/></svg>'

/** Puts a small picture in front of each entry of the legend. */
export function key(list) {
  for (const entry of list.children) {
    const name = entry.dataset.key
    const picture = document.createElement('i')
    picture.className = `k-${name}`
    if (['idle', 'working', 'waiting'].includes(name)) picture.innerHTML = drawCreature({ tools: 5 }, { size: 32, state: name, still: true })
    if (name === 'fish') picture.innerHTML = FISH
    entry.prepend(picture)
  }
}
