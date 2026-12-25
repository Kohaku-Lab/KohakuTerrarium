/** Folding of a message that is much longer than a screen can use. */

import { computed, onBeforeUnmount, onMounted, ref } from "vue"

const MOST_PX = { desktop: 340, touch: 270 }
// A message only a little longer than that stays whole.
const SPARE_PX = 90

/** `bodyEl` holds the text; `enabled()` is false for a message that never folds. */
export function useFold(bodyEl, { touch, enabled }) {
  const height = ref(0)
  const lineHeight = ref(24)
  const open = ref(false)
  const most = computed(() => (touch() ? MOST_PX.touch : MOST_PX.desktop))
  const tall = computed(() => enabled() && height.value > most.value + SPARE_PX)
  const folded = computed(() => tall.value && !open.value)
  const linesHidden = computed(() => Math.round((height.value - most.value) / lineHeight.value))

  function measure() {
    const el = bodyEl.value
    if (!el?.offsetWidth) return
    height.value = el.scrollHeight
    lineHeight.value = Number.parseFloat(getComputedStyle(el).lineHeight) || 24
  }
  let observer = null
  onMounted(() => {
    measure()
    if (typeof ResizeObserver === "undefined") return
    observer = new ResizeObserver(measure)
    // The text itself: its box keeps its height while the fold cuts it.
    if (bodyEl.value?.firstElementChild) observer.observe(bodyEl.value.firstElementChild)
  })
  onBeforeUnmount(() => observer?.disconnect())

  return { tall, folded, open, linesHidden, most }
}
