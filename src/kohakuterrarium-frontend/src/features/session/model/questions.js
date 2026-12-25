/** The questions of one session: where they stand, and all of one beside its chat. */

import { nextTick, onMounted, watch } from "vue"

import { withQuestionsBeside } from "@/features/chat/store/questions"
import { pearlKey } from "@/features/canvas/store/pearls"
import { allShown, isAsked, versionsOf } from "@/features/questions/model"
import { holdsTurn, isOpenPrompt } from "@/features/questions/open"
import { provideQuestionHost } from "@/features/questions/questionHost"
import { wantedQuestions as wanted } from "@/features/questions/wanted"

const tabsOf = (chat) =>
  new Set([...Object.keys(chat.messagesByTab), ...Object.keys(chat.questionsBesideByTab)])

/** The questions of `ask` in the session that wait and can be answered now, the oldest first. */
export const openQuestions = (chat) =>
  [...tabsOf(chat)]
    .filter((tab) => !chat.machineAwayAt(tab))
    .flatMap((tab) => withQuestionsBeside(chat, tab))
    .filter((one) => isAsked(one) && isOpenPrompt(one))

/** `{tab, message, versions}` of the question version `id`, or null. */
export function findQuestion(chat, id) {
  for (const tab of tabsOf(chat)) {
    const messages = withQuestionsBeside(chat, tab)
    const message = messages.find((one) => one.eventId === id && one.payload?.question_id)
    if (message)
      return { tab, message, versions: versionsOf(messages, message.payload.question_id) }
  }
  return null
}

/** Whether the conversation shows all of `message` where it ends: its creature stands still for it and no file belongs to it. */
export const isWholeInChat = (message) =>
  holdsTurn(message) && !allShown(message.payload).some((item) => item.kind === "file")

/**
 * Let the questions of `ctx` open in its side view, and their pearls on its `canvas`.
 * One chosen in a list or by a notification stays in the conversation when that shows all of it.
 */
export function provideSessionQuestions(ctx, canvas) {
  const open = (id, show = "") => ctx.openSide("question", { id, show })
  provideQuestionHost({
    open,
    openPearl: ({ creature, pearl_id, version_id }) =>
      canvas.show(pearlKey(creature, pearl_id), version_id),
  })
  const wantedHere = () => {
    const key = [ctx.sessionId.value, ctx.instanceId.value].find((one) => wanted[one])
    return key && findQuestion(ctx.chat, wanted[key].id) ? key : ""
  }
  function showWanted(key) {
    if (!key) return
    const { id, show } = wanted[key]
    delete wanted[key]
    if (isWholeInChat(findQuestion(ctx.chat, id).message)) showEnd()
    else open(id, show)
  }
  /** Bring the end of the conversation into view, once its column is there. */
  function showEnd() {
    const stop = watch(
      ctx.column.actions,
      (actions) => {
        if (!actions) return
        nextTick(actions.toEnd)
        queueMicrotask(() => stop())
      },
      { immediate: true, flush: "post" },
    )
  }
  // The way there shows the chat first, which on a phone leaves every page over it.
  watch(wantedHere, showWanted, { flush: "post" })
  onMounted(() => showWanted(wantedHere()))
}
