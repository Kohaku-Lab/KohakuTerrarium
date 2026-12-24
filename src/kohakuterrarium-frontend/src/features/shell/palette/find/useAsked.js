/**
 * What a server answers to `text()` while the search is open: `ask(text)` is called once the
 * typing pauses. A reply that comes after a newer question is dropped. An answer of which
 * `unreadOf` says how much the server has not looked through yet is asked for again, with a
 * true second argument, as long as that gets less.
 */

import { ref, watch } from "vue"

const PAUSE_MS = 200

/**
 * `found` is `{ text, answer }`, with no answer while there is none; `reading` while more may
 * be found than that answer has; `again` asks once more.
 */
export function useAsked(isOpen, text, ask, unreadOf = () => 0) {
  const found = ref({ text: "", answer: null })
  const looking = ref(false)
  const reading = ref(false)
  const failed = ref(false)
  let asked = 0
  let timer = null

  async function search(wanted) {
    const mine = ++asked
    try {
      let unread = Infinity
      for (let read = false; ; read = true) {
        const answer = await ask(wanted, read)
        if (mine !== asked) return
        found.value = { text: wanted, answer }
        failed.value = false
        looking.value = false
        const left = unreadOf(answer) || 0
        reading.value = left > 0 && left < unread
        if (!reading.value) return
        unread = left
      }
    } catch {
      if (mine === asked) failed.value = true
    } finally {
      if (mine === asked) looking.value = reading.value = false
    }
  }

  watch(
    () => (isOpen() ? text() : ""),
    (wanted) => {
      asked += 1
      clearTimeout(timer)
      failed.value = reading.value = false
      looking.value = Boolean(wanted)
      if (wanted) timer = setTimeout(() => search(wanted), PAUSE_MS)
      else found.value = { text: "", answer: null }
    },
    { immediate: true },
  )

  async function again() {
    if (isOpen() && text() && found.value.text === text()) await search(text())
  }

  return { found, looking, reading, failed, again }
}
