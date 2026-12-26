/** The devices a moment can be shown on, in the order of the switch. */
export const KINDS = ['computer', 'tablet', 'phone', 'terminal']

/** What to show instead when a moment does not have a device: the nearest one first. */
const NEAR = {
  computer: ['tablet', 'phone'],
  tablet: ['computer', 'phone'],
  phone: ['tablet', 'computer'],
}

/** The device to show out of `kinds`: the one `chosen` last that it has, else the one the scene is about, else the visitor's own or the nearest to it. */
export function kindFor(kinds, { chosen = [], first, own }) {
  return [...chosen, first, own, ...NEAR[own], ...kinds].find((kind) => kinds.includes(kind))
}
