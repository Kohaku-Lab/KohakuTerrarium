/** The conversation somebody talks with now, by voice in both directions; one on this page. */

import { shallowRef } from "vue"

/** `{ chat, tab }`, the id of the store and the conversation in it, or null. */
export const talking = shallowRef(null)

export const talksWith = (chat, tab) =>
  !!talking.value && talking.value.chat === chat.$id && talking.value.tab === tab
