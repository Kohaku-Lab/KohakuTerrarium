/**
 * Where the dock and its open window lie over the Chat tab, and how the column
 * under the window makes room without a change of its width: the text and the
 * composer move left into their free margin. Sizes are layout px of the tab; what
 * the column is told is in its own px, which its text size makes larger or smaller.
 *
 * `els`: refs of the tab without the side view (`area`), its first column
 * (`first`), all columns (`columns`) and the composer under the window
 * (`composer`). `open`: a window is open; `second`: two conversations are
 * shown; `empty`: the composer stands in the middle of the column; `floor`:
 * how far the composer lifts the dock, or 0; `size`: the text size of the column.
 */

import { computed, onBeforeUnmount, ref, watch } from "vue"

import { reachFromBottom } from "@/features/session/chat/useBottomFootprint"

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
// The dock's own bottom where no composer lifts it, and its height.
const DOCK_BOTTOM = 5.75 * REM
const DOCK = 34

export function useWindowPlace(els, { open, second, empty, floor, size }) {
  const sizes = ref({ area: 0, height: 0, column: 0, beside: 0, reach: 0, composer: 0 })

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
      reach: composer ? reachFromBottom(area, composer) : 0,
      composer: (composer?.offsetHeight || 0) * size.value,
    }
  }

  let observer = null
  const stop = () => observer?.disconnect()
  watch(
    () => [
      els.area.value,
      els.first.value,
      els.columns.value,
      els.composer.value,
      empty.value,
      size.value,
    ],
    ([area, first, columns, composer]) => {
      stop()
      measure()
      if (typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(measure)
      for (const el of [area, first, columns, composer]) if (el) observer.observe(el)
    },
    { flush: "post", immediate: true },
  )
  onBeforeUnmount(stop)

  // As wide as the room right of the text allows once the text stands at the very left.
  const width = computed(() => {
    const { column, beside } = sizes.value
    if (!column) return WIDE
    const textEnd = Math.min(column - 2 * AROUND * size.value, READ * size.value) - PAD * size.value
    return Math.round(Math.max(NARROW, Math.min(WIDE, column + beside - textEnd - 2 * GAP)))
  })
  /** How much of the column's right side lies under the window. */
  const over = computed(() =>
    open.value ? Math.max(0, width.value + GAP - sizes.value.beside) : 0,
  )
  /** How far the right end of the lines has to stay away from the column's paddings. */
  const covered = computed(() => Math.max(0, over.value + GAP - (PAD + AROUND) * size.value))

  const overComposer = computed(() => {
    const pad = PAD * size.value
    const room = sizes.value.column - 2 * pad
    const box = Math.min(room, READ * size.value)
    const middle = (room - box) / 2
    const left =
      empty.value || !covered.value
        ? middle
        : Math.max(0, Math.min(middle, room - (GAP / 2) * size.value - box - covered.value))
    return over.value > 0 && pad + left + box > sizes.value.column - over.value
  })
  /** The window stays over the composer; in an empty chat below it, where that leaves enough height. */
  const limits = computed(() => {
    const { height, reach, composer } = sizes.value
    if (!overComposer.value || !reach) return {}
    const foot = (floor.value || DOCK_BOTTOM) + DOCK + GAP
    const below = reach - composer - GAP - foot
    if (empty.value && below >= Math.min(LOW, height - reach - 2 * GAP))
      return { "--kt-v2-window-top": `${Math.round(height - reach + composer + GAP)}px` }
    return reach > foot ? { "--kt-v2-window-lift": `${Math.round(reach - foot)}px` } : {}
  })

  const column = computed(() =>
    over.value
      ? {
          "--kt-v2-over": `${over.value / size.value}px`,
          ...(covered.value ? { "--kt-v2-covered": `${covered.value / size.value}px` } : {}),
        }
      : null,
  )
  return {
    dock: computed(() => ({ "--kt-v2-window": `${width.value}px`, ...limits.value })),
    first: computed(() => (second.value ? null : column.value)),
    second: computed(() => (second.value ? column.value : null)),
  }
}
