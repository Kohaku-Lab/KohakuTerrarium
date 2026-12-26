import { onScopeDispose, watch } from "vue"

import { spokenPieces } from "@/features/session/chat/spokenPieces"
import { talking } from "@/features/voice/conversation/talking"
import { takeStopped } from "@/features/voice/reading/awaited"
import { endings, readOn } from "@/features/voice/reading/reader"

const LOOK_MS = 250
/** What is being written is among so many last rows. */
const NEWEST = 12

/** The words of `row`, a gap where a tool stood between them. */
function wordsOf(row) {
  if (!row.parts) return row.content || ""
  let text = ""
  let gap = false
  for (const part of row.parts) {
    if (part.type && part.type !== "text") gap = true
    else if (part.content) {
      text += (gap && text ? "\n\n" : "") + part.content
      gap = false
    }
  }
  return gap && text ? `${text}\n\n` : text
}

/**
 * Reads what the creature somebody talks with writes, sentence by sentence while it writes
 * them. What stood there before, and an answer whose reading was ended, stay unread.
 * `catchUp()` reads at once what stands there.
 * `rowsOf(tab)`, `working(tab)` and `nameOf(tab)` are of the session of `chat`.
 */
export function useReadWhileWritten(chat, { rowsOf, working, nameOf }) {
  const tab = () => (talking.value && talking.value.chat === chat.$id ? talking.value.tab : "")
  /** What was read of each row, `{ pieces, told }`; `over` ones are not read any more. */
  let known = new Map()
  let timer = null
  const answersOf = (of) =>
    rowsOf(of)
      .slice(-NEWEST)
      .filter((row) => row.role === "assistant")

  function passOver() {
    known = new Map(
      answersOf(tab()).map((row) => [row.id, { told: wordsOf(row).trim(), over: true }]),
    )
  }

  /** A row can get another name when the history is read anew. */
  function entryOf(row, text) {
    const former = [...known].find(([, one]) => one.told && text.startsWith(one.told))
    const here = new Set(answersOf(tab()).map((one) => one.id))
    if (!former || here.has(former[0])) return { pieces: spokenPieces(0), told: "" }
    known.delete(former[0])
    return former[1]
  }

  function look() {
    const of = tab()
    const rows = answersOf(of)
    rows.forEach((row, i) => {
      const text = wordsOf(row)
      if (!known.has(row.id)) known.set(row.id, entryOf(row, text))
      const one = known.get(row.id)
      if (one.over) return
      const piece = one.pieces.next(text, i < rows.length - 1 || !working(of))
      one.told = text.trim()
      if (piece) readOn({ key: `${chat.$id}/${row.id}`, who: nameOf(of), text: piece })
    })
  }

  watch(
    tab,
    (now) => {
      clearInterval(timer)
      if (!now) return
      passOver()
      timer = setInterval(look, LOOK_MS)
    },
    { immediate: true },
  )
  watch(endings, () => tab() && passOver(), { flush: "sync" })
  watch(
    () => tab() && working(tab()),
    (now, before) => {
      if (now || !before || !tab()) return
      if (takeStopped(chat, tab())) passOver()
      else look()
    },
    { flush: "post" },
  )
  onScopeDispose(() => clearInterval(timer))
  return { catchUp: () => tab() && look() }
}
