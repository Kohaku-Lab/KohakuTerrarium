/**
 * What a phone session shows over its chat, bottom to top: pages (a session
 * tab or a side view on the whole screen) and runs of sheets. A sheet opened
 * from a sheet joins its run and shows in its place; a page opened from a
 * sheet lies over it, so going back shows the sheet again.
 *
 * A page is `{ id, page: "tab" | "side", kind, payload }`, a run of sheets
 * `{ id, trail: [{ kind, payload }] }` with the shown one last; a widget is a
 * sheet of the kind "widget".
 */

import { computed, shallowRef } from "vue"

export function createLayers() {
  const layers = shallowRef([])
  let nextId = 1

  const top = () => layers.value[layers.value.length - 1]
  const below = () => layers.value[layers.value.length - 2]
  const add = (layer) => (layers.value = [...layers.value, { id: nextId++, ...layer }])
  const swapTop = (changes) =>
    (layers.value = [...layers.value.slice(0, -1), { ...top(), ...changes }])
  const pop = () => (layers.value = layers.value.slice(0, -1))
  const shownSheet = computed(() => {
    const trail = layers.value[layers.value.length - 1]?.trail
    return trail ? trail[trail.length - 1] : null
  })
  const lastPage = (page) => [...layers.value].reverse().find((layer) => layer.page === page)

  return {
    layers,
    tab: computed(() => lastPage("tab")?.kind || "chat"),
    side: computed(() => {
      const layer = lastPage("side")
      return layer ? { kind: layer.kind, payload: layer.payload } : null
    }),
    sheet: computed(() => (shownSheet.value?.kind === "widget" ? null : shownSheet.value)),
    widget: computed(() =>
      shownSheet.value?.kind === "widget" ? shownSheet.value.payload.id : null,
    ),
    depth: computed(() => layers.value[layers.value.length - 1]?.trail?.length || 1),

    openSheet(kind, payload = {}) {
      const trail = top()?.trail
      if (!trail) return add({ trail: [{ kind, payload }] })
      const at = trail.findIndex((sheet) => sheet.kind === kind)
      return swapTop({ trail: [...(at < 0 ? trail : trail.slice(0, at)), { kind, payload }] })
    },
    /** Leave the shown sheet for the one it was opened from, or its whole run with `all`. */
    leaveSheet({ all = false } = {}) {
      const trail = top()?.trail
      if (!trail) return
      if (all || trail.length < 2) pop()
      else swapTop({ trail: trail.slice(0, -1) })
    },
    openTab(id) {
      const at = layers.value.findIndex((layer) => layer.page === "tab" && layer.kind === id)
      if (at >= 0) layers.value = layers.value.slice(0, at + 1)
      else add({ page: "tab", kind: id, payload: {} })
    },
    openSide(kind, payload = {}) {
      const under = below()
      if (top()?.page === "side" && top().kind === kind && !payload.back) swapTop({ payload })
      else if (top()?.page === "side" && under?.kind === kind && under.payload === payload) pop()
      else add({ page: "side", kind, payload })
    },
    /** Let the last side view show something else in place. */
    retargetSide(payload) {
      const layer = lastPage("side")
      if (layer) layers.value = layers.value.map((l) => (l === layer ? { ...l, payload } : l))
    },
    leavePage() {
      if (top()?.page) pop()
    },
    clear() {
      if (layers.value.length) layers.value = []
    },
  }
}
