/**
 * Whether the Chat tab offers and shows a second conversation beside the
 * active one, and opening and closing it. Offered from a 1100 px window on,
 * where two columns fit beside the conversation rail. Where a side view leaves
 * no room for both, the second one steps aside until it closes.
 *
 * `els`: refs of the tab (`root`), its rail component (`rail`), the element
 * that holds the columns (`columns`) and the side view component (`side`).
 */

import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue"

import { ownScreen } from "@/platform/device/pageZoom"
import { conversationOptions } from "@/state/sessions/members/creatures"

export const MIN_WINDOW_PX = 1100
export const MIN_COLUMN_PX = 320
// The member list of a channel, 15rem, and what it leaves the conversation beside a side view.
const MEMBERS_PX = 240
const MIN_BESIDE_LIST_PX = 560

const windowWidth = () => (typeof window === "undefined" ? 0 : ownScreen().width)

export function useSecondColumn(ctx, els, { phone = ref(false) } = {}) {
  const { chat } = ctx
  const sizes = ref({ window: windowWidth(), root: 0, rail: 0, columns: 0, side: 0 })
  const elements = () => ({
    root: els.root.value,
    rail: els.rail.value?.$el || null,
    columns: els.columns.value,
    side: els.side?.value?.$el || null,
  })

  function measure() {
    const { root, rail, columns, side } = elements()
    // A tab that is kept but not on the page has no size; its last one stays.
    if (!root?.offsetWidth) return
    sizes.value = {
      window: windowWidth(),
      root: root.offsetWidth,
      rail: rail?.offsetWidth || 0,
      columns: columns?.offsetWidth || 0,
      side: side?.offsetWidth || 0,
    }
  }

  let observer = null
  const stop = () => observer?.disconnect()
  watch(
    () => Object.values(elements()),
    (list) => {
      stop()
      measure()
      if (typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(measure)
      for (const el of list) if (el instanceof Element) observer.observe(el)
    },
    { flush: "post", immediate: true },
  )
  window.addEventListener("resize", measure)

  const free = computed(() => sizes.value.root - sizes.value.rail)
  const offered = computed(
    () => !phone.value && sizes.value.window >= MIN_WINDOW_PX && free.value >= 2 * MIN_COLUMN_PX,
  )
  const chosen = computed(() => {
    const key = chat.secondTab
    if (!offered.value || !key || key === chat.activeTab) return ""
    return conversationOptions(ctx.instance.value, chat._rootSourceName).some((o) => o.key === key)
      ? key
      : ""
  })
  const fitsBesideSide = () => sizes.value.columns >= 2 * MIN_COLUMN_PX
  /** The key of the conversation shown in the second column, or "". */
  const shown = computed(() => (ctx.side.value && !fitsBesideSide() ? "" : chosen.value))
  /** Whether a channel's member list fits beside the columns. */
  const roomForMembers = computed(() => {
    if (chosen.value) return !ctx.side.value && free.value >= 2 * MIN_COLUMN_PX + MEMBERS_PX
    return !ctx.side.value || free.value - sizes.value.side >= MIN_BESIDE_LIST_PX + MEMBERS_PX
  })

  watch(shown, (key) => chat.setSecondTabShown?.(!!key), { immediate: true })
  watch([shown, () => chat.activeTab], () => (ctx.secondFocused.value = false))
  // A side view opened from the second conversation keeps that one on screen.
  watch(
    ctx.side,
    (side, before) => {
      if (!side || (before && before.kind !== "widget") || !shown.value || !ctx.secondFocused.value)
        return
      measure()
      if (!fitsBesideSide()) chat.openTab(chosen.value)
    },
    { flush: "post" },
  )
  onBeforeUnmount(() => {
    stop()
    window.removeEventListener("resize", measure)
    chat.setSecondTabShown?.(false)
  })

  return {
    offered,
    shown,
    roomForMembers,
    async open(key) {
      if (!offered.value) return
      // Below a closed side view there may be a pinned window.
      for (let i = 0; i < 2 && ctx.side.value && !fitsBesideSide(); i += 1) {
        ctx.closeSide()
        await nextTick()
        measure()
      }
      chat.openSecondTab(key)
    },
    close: () => chat.closeSecondTab(),
  }
}
