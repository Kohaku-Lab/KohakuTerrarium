/** The questions of one session: where they stand, and all of one beside its chat. */

import { watch } from "vue"

import { withQuestionsBeside } from "@/features/chat/store/questions"
import { pearlKey } from "@/features/canvas/store/pearls"
import { versionsOf } from "@/features/questions/model"
import { provideQuestionHost } from "@/features/questions/questionHost"
import { wantedQuestions as wanted } from "@/features/questions/wanted"

/** `{tab, message, versions}` of the question version `id`, or null. */
export function findQuestion(chat, id) {
  const tabs = new Set([
    ...Object.keys(chat.messagesByTab),
    ...Object.keys(chat.questionsBesideByTab),
  ])
  for (const tab of tabs) {
    const messages = withQuestionsBeside(chat, tab)
    const message = messages.find((one) => one.eventId === id && one.payload?.question_id)
    if (message)
      return { tab, message, versions: versionsOf(messages, message.payload.question_id) }
  }
  return null
}

/** Let the questions of `ctx` open in its side view, and their pearls on its `canvas`. */
export function provideSessionQuestions(ctx, canvas) {
  const open = (id, show = "") => ctx.openSide("question", { id, show })
  provideQuestionHost({
    open,
    openPearl: ({ creature, pearl_id, version_id }) =>
      canvas.show(pearlKey(creature, pearl_id), version_id),
  })
  watch(
    () => {
      const key = [ctx.sessionId.value, ctx.instanceId.value].find((one) => wanted[one])
      return key && findQuestion(ctx.chat, wanted[key].id) ? key : ""
    },
    (key) => {
      if (!key) return
      open(wanted[key].id, wanted[key].show)
      delete wanted[key]
    },
    { immediate: true },
  )
}
