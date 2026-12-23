/** Puts text into the message box of a creature's chat, or of the shown chat, and shows that chat. */

import { nextTick } from "vue"

import { tabKeyFor } from "@/components/session-v2/model/creatureKeys"

export function useWriteInChat(ctx) {
  return async (text, name = "") => {
    if (name) ctx.chat.openTab(tabKeyFor(name, ctx.chat._rootSourceName))
    ctx.setTab("chat")
    // The box shows another chat's draft first.
    await nextTick()
    ctx.column.actions.value?.insert(text)
  }
}
