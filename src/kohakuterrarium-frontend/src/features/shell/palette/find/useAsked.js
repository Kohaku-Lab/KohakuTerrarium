/**
 * What a server answers to `text()` while the search is open: `ask(text)` is called once the
 * typing pauses. A reply that comes after a newer question is dropped.
 */

import { ref, watch } from "vue"

const PAUSE_MS = 200

/** `found` is `{ text, answer }`, with no answer while there is none; `again` asks once more. */
export function useAsked(isOpen, text, ask) {
  const found = ref({ text: "", answer: null })
  const looking = ref(false)
  const failed = ref(false)
  let asked = 0
  let timer = null

  async function search(wanted) {
    const mine = ++asked
    try {
      const answer = await ask(wanted)
      if (mine !== asked) return
      found.value = { text: wanted, answer }
      failed.value = false
    } catch {
      if (mine === asked) failed.value = true
    } finally {
      if (mine === asked) looking.value = false
    }
  }

  watch(
    () => (isOpen() ? text() : ""),
    (wanted) => {
      asked += 1
      clearTimeout(timer)
      failed.value = false
      looking.value = Boolean(wanted)
      if (wanted) timer = setTimeout(() => search(wanted), PAUSE_MS)
      else found.value = { text: "", answer: null }
    },
    { immediate: true },
  )

  async function again() {
    if (isOpen() && text() && found.value.text === text()) await search(text())
  }

  return { found, looking, failed, again }
}
