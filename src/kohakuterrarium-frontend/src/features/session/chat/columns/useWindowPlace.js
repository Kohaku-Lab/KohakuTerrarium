/**
 * Where the dock and its open window lie over the Chat tab. The dock stays left of the
 * list of members; the window covers that list first. Where the text can stand clear of it by moving left into its
 * free margin, text and composer do so with their width unchanged; else they stay, and
 * the transcript gets room under its end, so that the last lines can be scrolled out
 * from under the window. Sizes are layout px of the tab; what the column is told is in its
 * own px, which its text size makes larger or smaller.
 *
 * `els`: refs of the tab without the side view (`area`), its first column (`first`),
 * all columns (`columns`), that column's composer (`composer`) and the window
 * (`window`). `open`: a window is open; `second`: two conversations are shown, and
 * the window stays over the first, which it tells of; `empty`: the composer stands in
 * the middle of the column; `floor`: how far the composer lifts the dock, or 0; `row`: the
 * column keeps a row for it; `size`: the text size of the column.
 */

import { computed, onBeforeUnmount, ref, watch } from "vue"

import { reachFromBottom } from "@/features/session/chat/columns/useDockRest"

const REM = 16
// At the usual text size: the reading column, its inner padding and the one of the transcript around it (`transcriptColumn.css`).
const READ = 58 * REM
const PAD = REM
const AROUND = 1.25 * REM
// The window: its gap to the edge and to the text, its usual and its smallest width.
const GAP = 8
const WIDE = 22 * REM
const NARROW = 17 * REM
// The least height worth a place below the composer.
const LOW = 12 * REM
// Up to this far from the edge the composer's right end is where the dock ends too.
const NEAR = 6 * REM
// The dock's own bottom where no composer lifts it, its height, and what the column adds above its composer.
const DOCK_BOTTOM = 5.75 * REM
const DOCK = 38
const ROW = 2.75 * REM

export function useWindowPlace(els, { open, second, empty, floor, row, size }) {
  const sizes = ref({
    area: 0,
    height: 0,
    column: 0,
    beside: 0,
    rest: 0,
    reach: 0,
    composer: 0,
    window: 0,
  })

  function measure() {
    const [area, first, columns] = [els.area.value, els.first.value, els.columns.value]
    // A tab that is kept but not on the page has no size; its last one stays.
    if (!area?.offsetWidth || !first || !columns) return
    const composer = els.composer.value
    sizes.value = {
      area: area.offsetWidth,
      height: area.offsetHeight,
      column: first.offsetWidth,
      // What stands right of the columns: the list of members.
      beside: area.offsetWidth - columns.offsetLeft - columns.offsetWidth,
      // What stands right of the first column.
      rest: area.offsetWidth - first.offsetLeft - first.offsetWidth,
      reach: composer ? reachFromBottom(area, composer) : 0,
      composer: (composer?.offsetHeight || 0) * size.value,
      window: els.window.value?.offsetHeight || 0,
    }
  }

  let observer = null
  const stop = () => observer?.disconnect()
  watch(
    () => [...Object.values(els).map((el) => el.value), empty.value, second.value, size.value],
    () => {
      stop()
      measure()
      if (typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(measure)
      for (const el of Object.values(els)) if (el.value) observer.observe(el.value)
    },
    { flush: "post", immediate: true },
  )
  onBeforeUnmount(stop)

  // The members the window may cover; none beside a second conversation.
  const spare = computed(() => (second.value ? 0 : sizes.value.beside))
  // Where the lines end once the text stands at the very left.
  const textEnd = computed(
    () =>
      Math.min(sizes.value.column - 2 * AROUND * size.value, READ * size.value) - PAD * size.value,
  )
  // As wide as the room right of the text then allows.
  const width = computed(() => {
    if (!sizes.value.column) return WIDE
    const free = sizes.value.column + spare.value - textEnd.value - 2 * GAP
    return Math.round(Math.max(NARROW, Math.min(WIDE, free)))
  })
  /** How far something stands from an edge `beyond` px right of the column: with the composer's right end, where that is near. */
  function standsOff(beyond) {
    const pad = PAD * size.value
    const room = sizes.value.column - 2 * pad
    const free = pad + (room - Math.min(room, READ * size.value)) / 2
    const away = Math.round(free + beyond)
    return empty.value || !sizes.value.composer || away > NEAR ? GAP : Math.max(GAP, away)
  }
  /** The window's distance from the edge: of the tab, or of the first column beside a second conversation. */
  const edge = computed(() => standsOff(second.value ? 0 : sizes.value.rest))
  /** The dock's distance from the right edge of the tab. */
  const dockEdge = computed(() => standsOff(0) + sizes.value.rest)
  /** How much of the column's right side lies under the window. */
  const over = computed(() =>
    open.value ? Math.max(0, width.value + edge.value - spare.value) : 0,
  )
  const frees = computed(() => textEnd.value + GAP <= sizes.value.column - over.value)
  /** How far the right end of the lines has to stay away from the column's paddings. */
  const covered = computed(() =>
    frees.value && !empty.value ? Math.max(0, over.value + GAP - (PAD + AROUND) * size.value) : 0,
  )

  const overComposer = computed(() => {
    const pad = PAD * size.value
    const room = sizes.value.column - 2 * pad
    const box = Math.min(room, READ * size.value)
    const middle = (room - box) / 2
    const left = covered.value
      ? Math.max(0, Math.min(middle, room - (GAP / 2) * size.value - box - covered.value))
      : middle
    return over.value > 0 && pad + left + box > sizes.value.column - over.value
  })
  // How far the window's lower edge stands above the bottom where nothing lifts it.
  const foot = computed(() => (floor.value || DOCK_BOTTOM) + DOCK + GAP)
  const below = computed(() => {
    const { height, reach, composer } = sizes.value
    const room = reach - composer - GAP - foot.value
    return empty.value && room >= Math.min(LOW, height - reach - 2 * GAP)
  })
  /** The window stays over the composer; in an empty chat below it, where that leaves enough height. */
  const limits = computed(() => {
    const { height, reach, composer } = sizes.value
    if (!overComposer.value || !reach) return {}
    if (below.value)
      return { "--kt-v2-window-top": `${Math.round(height - reach + composer + GAP)}px` }
    return reach > foot.value
      ? { "--kt-v2-window-lift": `${Math.round(reach - foot.value)}px` }
      : {}
  })

  /** The room under the end of the transcript, with which the last line reaches above the window. */
  const under = computed(() => {
    const { reach, window: tall } = sizes.value
    if (!over.value || frees.value || empty.value || !reach || !tall) return 0
    const top = Math.max(foot.value, overComposer.value ? reach : 0) + tall
    return Math.max(0, Math.round((top - reach) / size.value - (row.value ? ROW : GAP)))
  })

  return {
    under,
    dock: computed(() => ({
      "--kt-v2-window": `${width.value}px`,
      "--kt-v2-window-right": `${edge.value + (second.value ? sizes.value.rest : 0) - dockEdge.value}px`,
      right: `${dockEdge.value}px`,
      ...limits.value,
    })),
    column: computed(() =>
      over.value
        ? {
            "--kt-v2-over": `${over.value / size.value}px`,
            ...(covered.value ? { "--kt-v2-covered": `${covered.value / size.value}px` } : {}),
          }
        : null,
    ),
  }
}
