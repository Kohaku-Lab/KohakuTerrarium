import { computed, onBeforeUnmount, ref, watch } from "vue"

import { cssZoom } from "@/platform/textSize/cssZoom"

/**
 * The place of a chart that is being read, by pointer, touch or arrow keys.
 *
 * `pick(x, y)` names the place under a point of the plot, as `{i, s}` (category and
 * series) or null. Returns `at`, and `events` for the element that listens. After a tap the
 * readout stays until the next tap elsewhere.
 */
export function useChartPointer({ pick, count, seriesCount }) {
  const at = ref(null)
  const root = ref(null)

  function point(event) {
    const box = event.currentTarget.getBoundingClientRect()
    const zoom = cssZoom(event.currentTarget)
    at.value = pick((event.clientX - box.left) / zoom, (event.clientY - box.top) / zoom)
  }
  const leave = (event) => {
    if (event.pointerType !== "touch") at.value = null
  }
  function key(event) {
    const last = count.value - 1
    if (last < 0) return
    const { i = 0, s = 0 } = at.value ?? {}
    const move = (step) => (at.value ? Math.min(last, Math.max(0, i + step)) : step < 0 ? last : 0)
    const turn = (step) => (s + step + seriesCount.value) % Math.max(1, seriesCount.value)
    const next = {
      ArrowRight: () => ({ i: move(1), s }),
      ArrowLeft: () => ({ i: move(-1), s }),
      ArrowDown: () => ({ i, s: turn(1) }),
      ArrowUp: () => ({ i, s: turn(-1) }),
      Home: () => ({ i: 0, s }),
      End: () => ({ i: last, s }),
      Escape: () => null,
    }[event.key]
    if (!next) return
    event.preventDefault()
    at.value = next()
  }
  const outside = (event) => {
    if (!root.value?.contains(event.target)) at.value = null
  }
  const listen = (on) =>
    globalThis.document?.[on ? "addEventListener" : "removeEventListener"]("pointerdown", outside)
  watch(
    () => at.value !== null,
    (open) => listen(open),
  )
  onBeforeUnmount(() => listen(false))
  watch(count, () => (at.value = null))

  return {
    at,
    root,
    active: computed(() => at.value !== null),
    events: {
      pointerdown: point,
      pointermove: point,
      pointerleave: leave,
      pointercancel: leave,
      keydown: key,
      blur: () => (at.value = null),
    },
  }
}
