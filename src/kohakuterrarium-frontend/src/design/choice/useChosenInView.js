import { nextTick, onMounted, watch } from "vue"

// So much of the next button stays on the screen: the row goes on there.
const NEXT = 32

/** Keeps the pressed button of a row that scrolls sideways on the screen, and part of its neighbour. */
export function useChosenInView(row, chosen) {
  async function show() {
    await nextTick()
    const button = row.value?.querySelector('[aria-pressed="true"]')
    if (!button) return
    const box = row.value.getBoundingClientRect()
    const at = button.getBoundingClientRect()
    if (at.left - NEXT < box.left) row.value.scrollLeft += at.left - NEXT - box.left
    else if (at.right + NEXT > box.right) row.value.scrollLeft += at.right + NEXT - box.right
  }
  onMounted(show)
  watch(chosen, show)
}
