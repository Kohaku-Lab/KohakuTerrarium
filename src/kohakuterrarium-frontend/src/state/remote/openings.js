/**
 * The addresses of one side of the switch: the devices' (the status itself), the agents' or
 * the machines'. Each is `{ way, state, address, reason, reason_detail }`, the one opened
 * last first.
 */

/** All with something to tell; a server of before knows one at a time. */
export function openingsOf(side) {
  if (!side) return []
  return side.openings ?? (side.way ? [side] : [])
}

export const openingOf = (side, way) => openingsOf(side).find((one) => one.way === way)

/** Those that are open, open now or come back by themselves. */
export const activeOf = (side) => openingsOf(side).filter((one) => one.state !== "closed")

export const openNow = (side) => openingsOf(side).filter((one) => one.state === "open")

/** The links of a shown code, one for each open address; a server of before gives one. */
export const linksOf = (code) => (code ? (code.links ?? [code]) : [])
