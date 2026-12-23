/** Puts a file, or lines of it, into the draft to a creature and shows that draft. */

import { nextTick } from "vue"

import { fileAttachment } from "@/features/canvas/pointing/fileReference"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { creaturePlace, namedFor } from "@/features/session/model/files/reference/creaturePlace"

export function useAskAbout(ctx) {
  /** `file` as for `fileAttachment`; `name` is the creature to ask, by default the one of the shown conversation. */
  return async (file, name = "") => {
    const { chat } = ctx
    const twoShown = ctx.tab.value === "chat" && !ctx.phone.value && !!chat.secondTab
    const asked = name && tabKeyFor(name, chat._rootSourceName)
    const beside = twoShown && (asked ? chat.secondTab === asked : ctx.secondFocused.value)
    if (asked && !beside && chat.activeTab !== asked) chat.openTab(asked)
    if (ctx.phone.value) ctx.setTab("chat")
    const column = beside ? ctx.secondColumn : ctx.column
    const place = creaturePlace(ctx, beside ? chat.secondTab : chat.activeTab)
    const added = fileAttachment({ ...file, machine: "", ...namedFor(place, file) })
    const { content } = added.existingPart.file
    const kept = column.attachments.value
    if (!kept.some((one) => one.existingPart?.file?.content === content))
      column.attachments.value = [...kept, added]
    // The box of another chat is there first.
    await nextTick()
    column.actions.value?.focus()
  }
}
