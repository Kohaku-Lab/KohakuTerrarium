import { nextTick, ref } from "vue"

/**
 * One model panel for a list of pills: `show(id)` opens it for that row, `of` names the row, ""
 * until the first one asks, so that a list costs no panel before.
 */
export function usePanelOfRows() {
  const of = ref("")
  const open = ref(false)

  async function show(id) {
    of.value = id
    // The panel opens once it is there and knows its row.
    await nextTick()
    open.value = true
  }

  return { of, open, show, isOpen: (id) => open.value && of.value === id }
}
