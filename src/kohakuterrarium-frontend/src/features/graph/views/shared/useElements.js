/**
 * The nodes and lines of a view as they are handed to Vue Flow. What did not
 * change stays the same object. Vue Flow draws every line anew when it is given
 * a list of nodes or of lines, so a list is given only when some come, go or
 * change their kind or ends; all else is written to the elements it has.
 */

import { computed, shallowRef, watch } from "vue"

import { sameElements } from "@/features/graph/views/shared/same"

const sameOne = (a, b) =>
  a?.id === b.id && a.type === b.type && a.source === b.source && a.target === b.target

/** Whether Vue Flow itself moved or selected what it has, as in a drag, so that it differs from the element `e`. */
const strayed = (there, e) =>
  !!there.selected !== !!e.selected ||
  (!!e.position && (there.position.x !== e.position.x || there.position.y !== e.position.y))

/** The list to give for `elements()`; `find` (id → the element of Vue Flow). */
function handed(elements, find) {
  const current = computed((before = []) => sameElements(before, elements()))
  const given = shallowRef(current.value)
  watch(current, (now, before) => {
    const there = now.map((e) => find(e.id))
    const stay = now.length === before.length && now.every((e, i) => sameOne(before[i], e))
    if (!stay || there.includes(undefined)) return (given.value = now)
    now.forEach((e, i) => {
      if (e !== before[i] || strayed(there[i], e)) Object.assign(there[i], e)
    })
  })
  return given
}

/** `nodes` and `edges`: getters of the elements of the view; `findNode` and `findEdge` of its Vue Flow. */
export const useElements = ({ nodes, edges, findNode, findEdge }) => ({
  shownNodes: handed(nodes, findNode),
  shownEdges: handed(edges, findEdge),
})
