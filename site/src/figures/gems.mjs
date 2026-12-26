/**
 * The gems a creature wears, one for each part of its config: purple is its own,
 * grey came from its parent, and an empty setting is what it dropped. One more
 * tool on top of the inherited ones is a small gem beside theirs.
 */
export const PARTS = ['triggers', 'model', 'prompt', 'tools', 'subagents']

/** The cut of each gem around its middle: the outline and the facets in it. */
const CUTS = {
  prompt: ['M0 -9L7.8 -4.5V4.5L0 9L-7.8 4.5V-4.5Z', 'M0 -9V-4.4M7.8 -4.5L3.8 -2.2M7.8 4.5L3.8 2.2M0 9V4.4M-7.8 4.5L-3.8 2.2M-7.8 -4.5L-3.8 -2.2M0 -4.4L3.8 -2.2V2.2L0 4.4L-3.8 2.2V-2.2Z'],
  model: ['M-7.6 -5.6H7.6L0 8Z', 'M-7.6 -5.6L-2.8 -2.6H2.8L7.6 -5.6M-2.8 -2.6L0 2.6L2.8 -2.6M0 2.6V8'],
  tools: ['M-4.6 -7.4H4.6L6.6 -5V5L4.6 7.4H-4.6L-6.6 5V-5Z', 'M-6.6 -5L-3.2 -3.6H3.2L6.6 -5M-6.6 5L-3.2 3.6H3.2L6.6 5M-3.2 -3.6V3.6M3.2 -3.6V3.6'],
  triggers: ['M0 -8.4L4.8 0L0 8.4L-4.8 0Z', 'M-4.8 0H4.8M0 -8.4L-1.8 0L0 8.4L1.8 0Z'],
  subagents: ['M0 -8.4L5.4 1.4A5.7 5.7 0 1 1 -5.4 1.4Z', 'M0 -8.4L-2.6 2L0 7L2.6 2ZM-5.4 1.4H5.4'],
}

const cut = (part, kind, x, y, scale = 1) => `<g class="gem ${kind}" transform="translate(${x} ${y}) scale(${scale})"><path class="cut" d="${CUTS[part][0]}"/><path class="facet" d="${CUTS[part][1]}"/></g>`

/** Whose a part is: `own`, `both` (its own on top of the inherited), `kept` or `gone`. */
export function originOf(part, { parts, own = {} }) {
  if (parts[part] === 0) return 'gone'
  if (own[part] === undefined) return 'kept'
  return own[part] === true || own[part] === parts[part] ? 'own' : 'both'
}

/** One gem as a picture, for a line of text. */
export const gem = (part, origin) => `<svg class="gems" viewBox="-10 -10 ${origin === 'both' ? 26 : 20} 20" width="${origin === 'both' ? 26 : 20}" height="20" aria-hidden="true">${cut(part, origin === 'both' ? 'kept' : origin, 0, 0)}${origin === 'both' ? cut(part, 'own', 11, 4, 0.6) : ''}</svg>`

/** All of them on a string. */
export function gems(creature, width = 120) {
  const at = [[-46, -4], [-24, 5], [0, 9], [24, 5], [46, -4]]
  const stones = PARTS.map((part, i) => {
    const origin = originOf(part, creature)
    const [x, y] = at[i]
    return cut(part, origin === 'both' ? 'kept' : origin, x, y, part === 'prompt' ? 1.15 : 1) + (origin === 'both' ? cut(part, 'own', x + 10, y + 9, 0.72) : '')
  })
  return `<svg class="gems" viewBox="-60 -16 120 38" width="${width}" height="${Math.round((width * 38) / 120)}" aria-hidden="true"><path class="string" d="M-59 -15Q-34 9 0 9T59 -15"/>${stones.join('')}</svg>`
}
