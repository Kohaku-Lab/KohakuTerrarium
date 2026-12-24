/** What stands in the box of the start page; it stays while other pages are open. */

import { ref } from "vue"

export const sentence = ref("")

/** Counts how often somebody asked for the box: it takes the focus then. */
export const asked = ref(0)

export function askForSentence() {
  asked.value += 1
}
