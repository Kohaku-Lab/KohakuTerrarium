import { onActivated, onBeforeUnmount, onDeactivated, watch } from "vue"

import { heardHere } from "@/features/attention/heard"
import { answerRows, rowText } from "@/features/chat/message/answers"
import { plainText } from "@/features/chat/message/plainText"
import { isMine, readableOf } from "@/features/room/model/rows"
import { spokenPieces } from "@/features/session/chat/spokenPieces"
import { say } from "@/platform/announce/say"

/** How often a running answer is looked at. */
const LOOK_MS = 400
/** After how long without a word it is said that the work goes on, the first time and later. */
const QUIET_MS = 20000
const STILL_QUIET_MS = 60000

/**
 * Tells a screen reader what goes on in the conversation on screen: that a turn began, the
 * answer in whole paragraphs while it is written, that long work goes on, and the end. In a
 * channel, each new message of someone else. `scope`, `tabKey`, `name`, `rows`, `working` and
 * `waits`, whether the turn stands still for the user, and `away`, whether its machine is gone, are
 * functions, `t` the texts of the app.
 */
export function useSpokenChat({ scope, tabKey, name, rows, working, waits, away, isChannel, t }) {
  let onScreen = true
  let leave = () => {}
  let turn = null
  /** The last row of the turn before, so that a turn does not say it again. */
  let old = null
  const tell = (who, text) => {
    const words = plainText(text)
    if (words) say(t("said.answer", { name: who, text: words }))
  }

  /** The rows of this turn's answer; of the turn before only its last one, while it still grows. */
  function answered() {
    const all = answerRows(rows())
    const at = all.findIndex((row) => row.id === old)
    return at < 0 ? all : all.slice(Math.min(at + 1, all.length - 1))
  }

  /** The words of the answer so far, one paragraph after the other, and the tool that runs. */
  function answer() {
    const parts = answered().flatMap((row) => row.parts || [{ content: rowText(row) }])
    const isText = (part) => (!part.type || part.type === "text") && part.content
    const ended = parts.length > 0 && !isText(parts.at(-1))
    const text = parts.filter(isText).map((part) => part.content.trim())
    const tool = parts.findLast((part) => part.type === "tool" && part.status === "running")
    return { text: text.join("\n\n") + (ended && text.length ? "\n\n" : ""), tool: tool?.name }
  }

  function look(whole = false) {
    if (!onScreen) return
    const { text, tool } = answer()
    const words = plainText(turn.pieces.next(text, whole))
    if (words) {
      say(turn.named ? words : t("said.answer", { name: name(), text: words }))
      turn = { ...turn, named: true, quiet: QUIET_MS, since: Date.now() }
    } else if (waits()) {
      turn.since = Date.now()
    } else if (!whole && Date.now() - turn.since >= turn.quiet) {
      say(t(tool ? "said.stillAt" : "said.still", { name: name(), what: tool }))
      turn = { ...turn, quiet: STILL_QUIET_MS, since: Date.now() }
    }
  }

  /** Follow the turn that runs; what a turn `underWay` has written is not said again. */
  function begin(underWay = false) {
    clearInterval(turn?.timer)
    if (onScreen) say(t("said.working", { name: name() }))
    const timer = setInterval(look, LOOK_MS)
    turn = { pieces: spokenPieces(), named: false, quiet: QUIET_MS, since: Date.now(), timer }
    if (underWay || answered().at(-1)?.id === old) turn.pieces.next(answer().text, !underWay)
  }
  function end() {
    clearInterval(turn?.timer)
    turn = null
    old = rows().at(-1)?.id ?? null
  }

  watch([working, tabKey], ([now, tab], [before, last]) => {
    if (isChannel() || tab !== last) return end()
    if (now === before) return
    if (now) return begin()
    if (!turn) return
    look(true)
    if (onScreen && !turn.named && !away()) say(t("said.done", { name: name() }))
    end()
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
    if (onScreen && !turn && working() && !isChannel()) begin(true)
  }
  const show = (value) => () => {
    onScreen = value
    enter()
  }
  onActivated(show(true))
  onDeactivated(show(false))
  onBeforeUnmount(() => {
    leave()
    end()
  })
}
