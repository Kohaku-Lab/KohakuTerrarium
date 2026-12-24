/** Asking about a file or lines of it: into the draft to a creature, or sent at once. */

import { nextTick } from "vue"

import { addReference, fileAttachment } from "@/features/canvas/pointing/fileReference"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { creaturePlace, namedFor } from "@/features/session/model/files/reference/creaturePlace"

/**
 * `ask(file, name)` puts the file into the draft, shows it and returns the column; `say(file, text,
 * name)` sends `text` about the file at once and leaves the draft alone. `file`
 * is as for `fileAttachment`; `name` is the creature to ask, by default the one
 * of the shown conversation.
 */
export function useAskAbout(ctx) {
  /** Show the conversation with `name`; returns its column and the label of `file` there. */
  function show(file, name) {
    const { chat } = ctx
    const twoShown = ctx.tab.value === "chat" && !ctx.phone.value && !!chat.secondTab
    const asked = name && tabKeyFor(name, chat._rootSourceName)
    const beside = twoShown && (asked ? chat.secondTab === asked : ctx.secondFocused.value)
    if (asked && !beside && chat.activeTab !== asked) chat.openTab(asked)
    if (ctx.phone.value) ctx.setTab("chat")
    const place = creaturePlace(ctx, beside ? chat.secondTab : chat.activeTab)
    return {
      column: beside ? ctx.secondColumn : ctx.column,
      added: fileAttachment({ ...file, machine: "", ...namedFor(place, file) }),
    }
  }

  async function ask(file, name = "") {
    const { column, added } = show(file, name)
    addReference(column.attachments, added)
    // The box of another chat is there first.
    await nextTick()
    column.actions.value?.focus()
    return column
  }

  async function say(file, text, name = "") {
    const { column, added } = show(file, name)
    await nextTick()
    await column.actions.value?.sendBeside(text, [added])
  }

  return { ask, say }
}
