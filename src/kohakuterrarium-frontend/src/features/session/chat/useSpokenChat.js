import { onActivated, onBeforeUnmount, onDeactivated, watch } from "vue"

import { heardHere } from "@/features/attention/heard"
import { answerText } from "@/features/chat/message/answers"
import { plainText } from "@/features/chat/message/plainText"
import { isMine, readableOf } from "@/features/room/model/rows"
import { say } from "@/platform/announce/say"

/**
 * Tells a screen reader what goes on in the conversation on screen: once that a turn began,
 * and the answer as a whole when it is there. In a channel, each new message of someone else.
 * `scope`, `tabKey`, `name`, `rows` and `working` are functions, `t` the texts of the app.
 */
export function useSpokenChat({ scope, tabKey, name, rows, working, isChannel, t }) {
  let onScreen = true
  let leave = () => {}
  const tell = (who, text) => {
    const words = plainText(text)
    if (words) say(t("said.answer", { name: who, text: words }))
  }

  watch([working, tabKey], ([now, tab], [before, last]) => {
    if (!onScreen || isChannel() || tab !== last || now === before) return
    if (now) return say(t("said.working", { name: name() }))
    const all = rows()
    if (all.length) tell(name(), answerText(all, all.length - 1))
  })
  watch(
    () => rows().at(-1),
    (row, before) => {
      if (!onScreen || !isChannel() || !row || !before || !rows().includes(before)) return
      if (!isMine(row)) tell(row.sender || "", readableOf(row))
    },
  )

  watch([scope, tabKey], enter, { immediate: true })
  function enter() {
    leave()
    leave = onScreen ? heardHere(scope(), tabKey()) : () => {}
  }
  const show = (value) => () => {
    onScreen = value
    enter()
  }
  onActivated(show(true))
  onDeactivated(show(false))
  onBeforeUnmount(() => leave())
}
