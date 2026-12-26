import { effectScope, onBeforeUnmount, watch } from "vue"

import { answerText, startsTurn } from "@/features/chat/message/answers"
import { isOpenPrompt } from "@/features/questions/open"
import { talksWith } from "@/features/voice/conversation/talking"
import { awaitedIn, takeStopped } from "@/features/voice/reading/awaited"
import { whatIsRead } from "@/features/voice/prefs"
import { readAloud, stopReading } from "@/features/voice/reading/reader"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { useReadWhileWritten } from "@/features/session/chat/useReadWhileWritten"
import { approvalOf } from "@/state/waiting/approval"
import { useI18n } from "@/platform/i18n/i18n"

const followed = new Map()
/** A question that waits is among so many last rows. */
const NEWEST = 20

/** What is said of a question that waits: the question and what one can choose; an approval is only pressed. */
export function questionSaid(message, t) {
  if (approvalOf(message)) return t("voice.say.allow")
  const { title, prompt, text, message: words, options = [] } = message.payload || {}
  const labels = options.map((one, i) => `${i + 1}. ${one.label || one.id}`)
  return [title, prompt || text || words, ...labels].filter(Boolean).join("\n")
}

/**
 * Reads the answers of the session of `chat` as the user chose: those to what they spoke, or
 * every one of the open conversation. Of a turn its last text is read, not what stood between
 * the tools; questions that hold it up are read too.
 */
function follow(chat, t) {
  const awaited = awaitedIn(chat)
  const wanted = (tab) =>
    !tab.startsWith("ch:") &&
    (whatIsRead.value === "always"
      ? awaited.has(tab) || tab === chat.activeTab
      : whatIsRead.value === "spoken" && awaited.has(tab))
  const nameOf = (tab) => creatureNameFor(tab, chat._rootSourceName)
  const rowsOf = (tab) => chat.messagesByTab?.[tab] || []
  const working = (tab) => !!chat.processingByTab?.[tab]
  const { catchUp } = useReadWhileWritten(chat, { rowsOf, working, nameOf })

  watch(
    () =>
      Object.keys(chat.processingByTab || {})
        .filter(working)
        .join("\n"),
    (now, before) => {
      const still = new Set(now.split("\n"))
      for (const tab of before.split("\n").filter((one) => one && !still.has(one))) {
        if (talksWith(chat, tab)) continue
        const isStopped = takeStopped(chat, tab)
        // What was said while it worked is still to be answered.
        const waits = !isStopped && awaited.has(tab) && chat.queuedMessagesByTab?.[tab]?.length
        const read = !waits && !isStopped && wanted(tab)
        if (!waits) awaited.delete(tab)
        const rows = rowsOf(tab)
        const last = rows.findLastIndex((row) => row.role === "assistant")
        // A turn that failed has no answer; the one before it is not said again.
        if (!read || last < 0 || last < rows.findLastIndex(startsTurn)) continue
        readAloud({
          key: `${chat.$id}/${rows[last].id}`,
          who: nameOf(tab),
          text: lastText(rows, last),
        })
      }
    },
    { flush: "post" },
  )
  const asked = () =>
    Object.keys(chat.messagesByTab || {})
      .filter((tab) => wanted(tab) || talksWith(chat, tab))
      .flatMap((tab) =>
        rowsOf(tab)
          .slice(-NEWEST)
          .filter(isOpenPrompt)
          .map((row) => ({ tab, row })),
      )
  const told = new Set(asked().map(({ row }) => row.id))
  watch(asked, (open) => {
    // What leads to a question comes before it.
    if (open.some(({ row }) => !told.has(row.id))) catchUp()
    for (const { tab, row } of open) {
      if (told.has(row.id)) continue
      told.add(row.id)
      readAloud({ key: `${chat.$id}/${row.id}`, who: nameOf(tab), text: questionSaid(row, t) })
    }
  })
}

/** What the answer says after its last tool, or all of it when it ends with one. */
function lastText(rows, index) {
  const parts = rows[index].parts || []
  const tool = parts.findLastIndex((part) => part.type && part.type !== "text")
  const after = parts.slice(tool + 1).map((part) => part.content || "")
  return after.join("").trim() || answerText(rows, index)
}

/** Follow the session of `chat` as long as one of its conversations is on screen. */
export function useReadAnswers(chat) {
  const { t } = useI18n()
  const one = followed.get(chat.$id) || { scope: effectScope(true), users: 0 }
  if (!one.users++) one.scope.run(() => follow(chat, t))
  followed.set(chat.$id, one)
  onBeforeUnmount(() => {
    if (--one.users) return
    one.scope.stop()
    stopReading()
    followed.delete(chat.$id)
  })
}
