/**
 * The files of another place where creatures work are asked for like those of a machine:
 * by a node of the form `at:<machine>/<place>`, the machine being the one whose KT
 * reaches the place.
 */

import { shallowReactive } from "vue"

const SIGN = "at:"

export const placeNode = (home, place) => `${SIGN}${home || "_host"}/${place}`

/** `{home, place}` of such a node; null for a machine. */
export function placeOf(node) {
  if (!node?.startsWith(SIGN)) return null
  const rest = node.slice(SIGN.length)
  const cut = rest.indexOf("/")
  return { home: rest.slice(0, cut), place: rest.slice(cut + 1) }
}

/** What a request about files says of `node`; nothing for the server itself. */
export function nodeParams(node) {
  const at = placeOf(node)
  if (at) return at.home === "_host" ? { place: at.place } : { node: at.home, place: at.place }
  return node && node !== "_host" ? { node } : {}
}

const labels = shallowReactive(new Map())

/** Have `place` shown as `label` wherever only its node is known. */
export const labelPlace = (place, label) => void labels.set(place, label)

/** The node of the files of a creature that works at a place, as the server tells it; its label is shown for a place that has none yet. */
export function nodeAtWork({ home_node: home, works_at: at }) {
  if (!labels.has(at.base)) labelPlace(at.base, at.label)
  return placeNode(home, at.base)
}

/** What people read for the place of `node`; "" for a machine. */
export function placeLabel(node) {
  const at = placeOf(node)
  return at ? labels.get(at.place) || at.place : ""
}
