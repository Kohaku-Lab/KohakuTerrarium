/** The guide a link asks for, until the manager's side has given it; empty for none. */

import { ref } from "vue"

export const wanted = ref("")

/** Show the guide `id`, which a manager made for a link. */
export function takeGuide(id) {
  wanted.value = id
}
