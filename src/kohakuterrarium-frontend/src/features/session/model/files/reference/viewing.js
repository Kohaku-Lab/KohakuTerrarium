/**
 * The file the user looks at beside the chat, and its marked lines. A message
 * says what it is (`said`); the server lets the creature read it when it is news
 * (`core/viewing.py`). Whoever shows a file reports it with `show(owner, file)`:
 * `{path, machine, lines, quote, unsaved}`, where `quote()` gives `{text, cut}` of
 * the lines; null when it shows none.
 */

import { computed, ref, shallowRef } from "vue"

import { creaturePlace, namedFor } from "@/features/session/model/files/reference/creaturePlace"
import { getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"

const PREF = "kt.workspace.tellOpenFile"
const chosen = ref(null)

/** Whether messages say which file is open; the switch in Settings. */
export const tellsOpenFile = computed({
  get: () => chosen.value ?? getHybridPrefSync(PREF, "1") !== "0",
  set(on) {
    chosen.value = on
    setHybridPref(PREF, on ? "1" : "0")
  },
})

/** Show in the switch what was set for every page of the user. */
export const readTellsOpenFile = () => (chosen.value = getHybridPrefSync(PREF, "1") !== "0")

const keyOf = ({ path, machine = "" }) => `${machine}\u0000${path}`

export function createViewing(ctx) {
  const shown = shallowRef(null)
  const leftOut = ref("")
  const file = computed(() => {
    const open = shown.value?.file
    return open && tellsOpenFile.value && keyOf(open) !== leftOut.value ? open : null
  })

  return {
    /** What messages say is open now. */
    file,
    show(owner, open) {
      if (!open) {
        if (shown.value?.owner === owner) shown.value = null
        return
      }
      if (keyOf(open) !== leftOut.value) leftOut.value = ""
      shown.value = { owner, file: open }
    },
    /** Keep the file out of the messages until another one is opened. */
    leaveOut() {
      if (file.value) leftOut.value = keyOf(file.value)
    },
    /** What a message to the conversation `tab` says; empty when nothing is open. */
    said(tab) {
      const open = file.value
      if (!open) return {}
      const quote = open.lines ? open.quote?.() : null
      return {
        ...namedFor(creaturePlace(ctx, tab), open),
        ...(open.lines ? { lines: open.lines } : {}),
        ...(quote?.text ? { text: quote.text } : {}),
        ...(open.unsaved ? { unsaved: true } : {}),
      }
    },
  }
}
